export const FUND_TRANSFER_PANEL_STORAGE_KEY = 'trade_active_fund_transfer_panel'
export const FUND_TRANSFER_SELECTED_ACCOUNT_STORAGE_KEY = 'trade_fund_transfer_selected_account'

export const FUND_TRANSFER_ACTION_TRANSFER = 'TRANSFER'
export const FUND_TRANSFER_ACTION_REDEEM = 'REDEEM'

export const FUND_TRANSFER_SUPPORTED_QUOTE_CURRENCIES = Object.freeze([
  'USDT',
  'USDC',
  'DAI',
  'USDS',
  'USD1',
  'USDE',
  'PYUSD',
  'USDG',
  'RLUSD',
  'USDD',
  'U',
  'TUSD',
  'FDUSD',
  'USDY',
  'USDF',
  'GHO',
  'USD0',
  'USDAI',
  'USDGO',
  'FRAX',
  'USAT',
  'GUSD',
  'AUSD',
  'DUSD',
  'USDH',
  'YUSD',
  'XUSD',
  'USDQ',
  'USDR',
  // HIP-3 testnet quote.
  'USDEEE',
  'TGUSD',
])

export const FUND_TRANSFER_EXCHANGE_LAYOUTS = Object.freeze({
  binance: {
    exchangeLabelKey: 'ui.app.text.fund_transfer_exchange_binance',
    rows: [
      {
        id: 'spot',
        labelKey: 'ui.app.text.fund_transfer_option_binance_spot',
        backend: { accountType: 'MAIN' },
      },
      {
        id: 'funding',
        labelKey: 'ui.app.text.fund_transfer_option_binance_funding',
        backend: { accountType: 'FUNDING' },
      },
      {
        id: 'crossed_margin',
        labelKey: 'ui.app.text.fund_transfer_option_binance_crossed_margin',
        backend: { accountType: 'MARGIN' },
      },
      {
        id: 'isolated_margin',
        labelKey: 'ui.app.text.fund_transfer_option_binance_isolated_margin',
        backend: { accountType: 'ISOLATEDMARGIN', requiresPair: true },
      },
      {
        id: 'usdt_futures',
        labelKey: 'ui.app.text.fund_transfer_option_binance_usdt_futures',
        backend: { accountType: 'UMFUTURE' },
      },
      {
        id: 'coin_futures',
        labelKey: 'ui.app.text.fund_transfer_option_binance_coin_futures',
        backend: { accountType: 'CMFUTURE' },
      },
      {
        id: 'portfolio_margin',
        labelKey: 'ui.app.text.fund_transfer_option_binance_portfolio_margin',
        noteKey: 'ui.app.text.fund_transfer_option_binance_portfolio_margin_note',
        backend: { accountType: 'PORTFOLIO_MARGIN' },
      },
      {
        id: 'option',
        labelKey: 'ui.app.text.fund_transfer_option_binance_option',
        backend: { accountType: 'OPTION' },
      },
    ],
    earnRow: {
      id: 'earn',
      labelKey: 'ui.app.text.fund_transfer_option_earn',
    },
    naturalRedeemAccountType: 'MAIN',
    secondaryTransferSourceAccountType: 'MAIN',
  },
  okx: {
    exchangeLabelKey: 'ui.app.text.fund_transfer_exchange_okx',
    rows: [
      {
        id: 'funding',
        labelKey: 'ui.app.text.fund_transfer_option_okx_funding',
        backend: { accountType: '6' },
      },
      {
        id: 'trading',
        labelKey: 'ui.app.text.fund_transfer_option_okx_trading',
        backend: { accountType: '18' },
      },
    ],
    earnRow: {
      id: 'earn',
      labelKey: 'ui.app.text.fund_transfer_option_earn',
    },
    naturalRedeemAccountType: '6',
    secondaryTransferSourceAccountType: '6',
  },
  bybit: {
    exchangeLabelKey: 'ui.app.text.fund_transfer_exchange_bybit',
    rows: [
      {
        id: 'funding',
        labelKey: 'ui.app.text.fund_transfer_option_bybit_funding',
        backend: { accountType: 'FUND' },
      },
      {
        id: 'unified',
        labelKey: 'ui.app.text.fund_transfer_option_bybit_unified',
        backend: { accountType: 'UNIFIED' },
      },
    ],
    earnRow: {
      id: 'earn',
      labelKey: 'ui.app.text.fund_transfer_option_earn',
    },
    naturalRedeemAccountType: 'FUND',
    secondaryTransferSourceAccountType: 'FUND',
  },
  bitget: {
    exchangeLabelKey: 'ui.app.text.fund_transfer_exchange_bitget',
    rows: [
      {
        id: 'spot',
        labelKey: 'ui.app.text.fund_transfer_option_bitget_spot',
        backend: { accountType: 'spot' },
      },
      {
        id: 'otc',
        labelKey: 'ui.app.text.fund_transfer_option_bitget_otc',
        backend: { accountType: 'p2p' },
      },
      {
        id: 'crossed_margin',
        labelKey: 'ui.app.text.fund_transfer_option_bitget_crossed_margin',
        backend: { accountType: 'crossed_margin' },
      },
      {
        id: 'isolated_margin',
        labelKey: 'ui.app.text.fund_transfer_option_bitget_isolated_margin',
        backend: { accountType: 'isolated_margin', requiresPair: true },
      },
      {
        id: 'usdt_futures',
        labelKey: 'ui.app.text.fund_transfer_option_bitget_usdt_futures',
        backend: { accountType: 'usdt_futures' },
      },
      {
        id: 'coin_futures',
        labelKey: 'ui.app.text.fund_transfer_option_bitget_coin_futures',
        backend: { accountType: 'coin_futures' },
      },
      {
        id: 'usdc_futures',
        labelKey: 'ui.app.text.fund_transfer_option_bitget_usdc_futures',
        backend: { accountType: 'usdc_futures' },
      },
      {
        id: 'uta',
        labelKey: 'ui.app.text.fund_transfer_option_bitget_uta',
        backend: { accountType: 'uta' },
      },
    ],
    earnRow: {
      id: 'earn',
      labelKey: 'ui.app.text.fund_transfer_option_earn',
    },
    naturalRedeemAccountType: 'spot',
    secondaryTransferSourceAccountType: 'spot',
  },
  gateio: {
    exchangeLabelKey: 'ui.app.text.fund_transfer_exchange_gateio',
    rows: [
      {
        id: 'spot',
        labelKey: 'ui.app.text.fund_transfer_option_gateio_spot',
        backend: { accountType: 'spot' },
      },
      {
        id: 'margin',
        labelKey: 'ui.app.text.fund_transfer_option_gateio_margin',
        backend: { accountType: 'margin', requiresPair: true },
      },
      {
        id: 'delivery',
        labelKey: 'ui.app.text.fund_transfer_option_gateio_delivery',
        backend: { accountType: 'delivery' },
      },
      {
        id: 'btc_perp',
        labelKey: 'ui.app.text.fund_transfer_option_gateio_btc_perp',
        backend: { accountType: 'futures', settle: 'btc' },
      },
      {
        id: 'usdt_perp',
        labelKey: 'ui.app.text.fund_transfer_option_gateio_usdt_perp',
        backend: { accountType: 'futures', settle: 'usdt' },
      },
    ],
    earnRow: {
      id: 'earn',
      labelKey: 'ui.app.text.fund_transfer_option_earn',
    },
    naturalRedeemAccountType: 'spot',
    secondaryTransferSourceAccountType: 'spot',
  },
  hyperliquid: {
    exchangeLabelKey: 'ui.app.text.fund_transfer_exchange_hyperliquid',
    rows: [
      {
        id: 'unified',
        labelKey: 'ui.app.text.fund_transfer_option_hyperliquid_unified',
        backend: { accountType: 'UNIFIED' },
      },
    ],
    earnRow: {
      id: 'earn',
      labelKey: 'ui.app.text.fund_transfer_option_earn',
    },
    naturalRedeemAccountType: 'UNIFIED',
  },
})

export const FUND_TRANSFER_EXCHANGE_ORDER = Object.freeze([
  'binance',
  'okx',
  'bybit',
  'bitget',
  'gateio',
  'hyperliquid',
])

export const FUND_TRANSFER_PRIORITY_ROW_IDS = Object.freeze({
  binance: 'spot',
  okx: 'funding',
  bybit: 'funding',
  bitget: 'spot',
  gateio: 'spot',
  hyperliquid: 'unified',
})

export const FUND_TRANSFER_EARN_CATEGORY_SORT_ORDER = Object.freeze({
  SUPPLY: 1,
  FLEXIBLE: 1,
  FlexibleSaving: 1,
  flexible: 1,
  UNI: 1,
  LOCKED: 2,
  OnChain: 2,
  fixed: 2,
  FIXED_TERM: 2,
})

export const normalizeFundTransferAssetInput = (value) =>
  String(value || '')
    .trim()
    .toUpperCase()
    .replace(/\s+/g, '')

export const extractFundTransferAssetBase = (value) => {
  const normalized = normalizeFundTransferAssetInput(value)
  if (!normalized) return ''
  const base = normalized.split(/[/_:-]/)[0]
  return base || ''
}

export const extractFundTransferPairToken = (value) => {
  const normalized = normalizeFundTransferAssetInput(value)
  if (!normalized) return ''
  if (normalized.includes('/')) return normalized
  if (normalized.includes('_')) return normalized.replace('_', '/')
  if (normalized.includes(':')) return normalized.replace(':', '/')
  return ''
}

export const sortFundTransferPositions = (items = []) => {
  const priority = (item) => {
    const category = String(item?.category || '').trim()
    return FUND_TRANSFER_EARN_CATEGORY_SORT_ORDER[category] || 99
  }

  return [...items].sort((left, right) => {
    const leftPriority = priority(left)
    const rightPriority = priority(right)
    if (leftPriority !== rightPriority) return leftPriority - rightPriority

    const leftAmount = Number(left?.amount || 0)
    const rightAmount = Number(right?.amount || 0)
    if (Number.isFinite(leftAmount) && Number.isFinite(rightAmount) && leftAmount !== rightAmount) {
      return rightAmount - leftAmount
    }

    return String(left?.productId || left?.positionId || left?.asset || '').localeCompare(
      String(right?.productId || right?.positionId || right?.asset || ''),
    )
  })
}

export const getFundTransferExchangeLayout = (exchangeId) => {
  const normalized = String(exchangeId || '').trim().toLowerCase()
  return FUND_TRANSFER_EXCHANGE_LAYOUTS[normalized] || null
}
