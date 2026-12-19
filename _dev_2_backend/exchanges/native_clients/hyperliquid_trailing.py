from decimal import Decimal, InvalidOperation


class HyperliquidNativeTrailingMixin:
    @staticmethod
    def _trailing_positive_text(value):
        try:
            number = Decimal(str(value))
        except (InvalidOperation, ValueError, TypeError):
            raise ValueError('INVALID_TRAILING_VALUE') from None
        if not number.is_finite() or number <= 0:
            raise ValueError('INVALID_TRAILING_VALUE')
        text = format(number, 'f')
        return text.rstrip('0').rstrip('.') if '.' in text else text

    async def place_native_trailing_order(
        self, symbol, side, amount, activation_price=None, *,
        callback_rate=None, callback_distance=None, callback_mode='PCT', reduce_only=False,
    ):
        if self.market_type != 'swap':
            raise ValueError('TRAILING_PERPS_ONLY')
        side_lower = str(side or '').strip().lower()
        if side_lower not in {'buy', 'sell'}:
            raise ValueError('INVALID_ORDER_SIDE')
        mode = str(callback_mode or '').upper()
        if mode not in {'PCT', 'DIST'}:
            raise ValueError('INVALID_TRAILING_MODE')
        retracement = (
            {'pct': self._trailing_positive_text(callback_rate) + '%'}
            if mode == 'PCT' else {'px': self._trailing_positive_text(callback_distance)}
        )
        activation = None if activation_price is None else self._trailing_positive_text(activation_price)
        await self.load_markets()
        size = self._trailing_positive_text(self._round_amount(symbol, amount))
        exchange = await self._ensure_exchange_async()
        # 共享市场目录可直接命中，但冷启动 SDK 的默认永续资产映射仍为空。
        # 原生 trailingStop 自行签名，须在构造资产编号前用当前官方目录完成初始化。
        meta = await self._call_with_rate_limit_retry(exchange.info.meta, label='trailingMeta')
        self._sync_swap_info_mappings(meta)
        signing = self._signing_sdk()
        timestamp = signing.get_timestamp_ms()
        expires_after = timestamp + self.SIGNED_ACTION_EXPIRES_AFTER_MS
        action = {
            'type': 'trailingStop',
            'asset': exchange.info.name_to_asset(self._native_symbol(symbol)),
            'isBuy': side_lower == 'buy',
            'sz': size,
            'reduceOnly': bool(reduce_only),
            'retracement': retracement,
            'activationPx': activation,
        }
        vault_address = exchange.vault_address
        signature = signing.sign_l1_action(
            exchange.wallet, action, vault_address, timestamp, expires_after,
            exchange.base_url == self._sdk()[3].MAINNET_API_URL,
        )
        response = await self._call(exchange.post, '/exchange', {
            'action': action,
            'nonce': timestamp,
            'signature': signature,
            'vaultAddress': vault_address,
            'expiresAfter': expires_after,
        })
        result = response.get('response')
        from strategies.order_submission import record_order_response
        record_order_response(response)
        if response.get('status') != 'ok' or not isinstance(result, dict):
            raise ValueError(f'TRAILING_ORDER_REJECTED: {response}')
        data = result.get('data')
        if result.get('type') != 'trailingStop' or not isinstance(data, dict) or not data.get('oid'):
            raise ValueError(f'INVALID_TRAILING_RESPONSE: {response}')
        return str(data['oid'])
