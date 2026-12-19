import { tGlobal } from '@/i18n'
import { getFundTransferExchangeLayout } from '@/constants/account/fundTransferPanel'

const exchanges = [
  { id: 'binance', name: 'Binance' },
  { id: 'okx', name: 'OKX' },
]

export const demoTimestamp = '2026-01-15T12:30:00Z'
const accountName = (exchange) => tGlobal('ui.website_demo.account_name', { exchange: exchange.name })
const accountId = (exchange) => `${exchange.id}/demo`

export function demoAccounts() {
  return exchanges.map((exchange) => ({
    id: accountId(exchange),
    name: accountName(exchange),
    local_account_is_demo: true,
  }))
}

export function demoManagedAccounts() {
  const accounts = exchanges.map((exchange) => ({
    id: accountId(exchange),
    selectorId: accountId(exchange),
    accountId: 'demo',
    nickname: accountName(exchange),
    exchangeId: exchange.id,
    network: 'DEMO',
    tradingPanelVisible: true,
    source: 'managed',
    params: {},
  }))
  return { accounts, rows: [{ id: 'demo-trading', items: accounts.map(({ id }) => id) }] }
}

const positions = [
  { symbol: 'BTC', quote: 'USDT', quantity: 0.15, price: 67000, entry: 65800, market: 'FUTURES' },
  { symbol: 'ETH', quote: 'USDT', quantity: 1.2, price: 2600, entry: 2480, market: 'SPOT' },
]

export function demoMarketRuntime(kind) {
  return {
    items: exchanges.map((exchange, index) => {
      const id = accountId(exchange)
      const account = {
        exchange: exchange.id, account: 'demo', account_id: id,
        account_desc: accountName(exchange), local_account_is_demo: true,
      }
      const markets = Object.fromEntries(positions.map((position) => {
        const { symbol, quote, market, entry, quantity, price } = position
        const size = quantity / (index + 1)
        const bucket = {
          ...account, bucket_key: `${id}/${market}`, market_type: market,
          activation_enabled: true, client_status: 'CONNECTED', client_connected: true,
          refresh_status: 'IDLE', last_refresh_finished_at: demoTimestamp,
        }
        if (kind === 'positions') {
          bucket.positions = [{
            position_key: `${exchange.id}:${market}:${symbol}:${quote}`,
            market_type: market, symbol, quote_currency: quote, display_symbol: `${symbol}/${quote}`,
            long: size, short: 0, long_entry: entry, current_price: price, updated_at: demoTimestamp,
          }]
        } else {
          const order = {
            order_id: `demo-${market}-${index}`, symbol, quote_currency: quote, market_type: market,
            side: 'buy', type: 'limit', status: 'open', quantity: size, price: entry,
            value: size * entry, timestamp: demoTimestamp,
          }
          bucket.orders = [order]
          bucket.order_groups = [{
            group_key: `${symbol}/${quote}`, symbol, quote_currency: quote, orders: [order],
            order_count: 1, total_quantity: size, total_value: order.value, updated_at: demoTimestamp,
          }]
          bucket.last_order_count = 1
        }
        return [market, bucket]
      }))
      return { ...account, markets }
    }),
  }
}

export function demoPositionStats() {
  const items = positions.map(({ symbol, quote, quantity, price, entry, market }) => {
    const metrics = { exposure: quantity * price, quantity, pnl: (price - entry) * quantity }
    return {
      id: `runtime:demo-${symbol}`, kind: 'runtime', checked: true, displayName: `${symbol}/${quote}`,
      marketTag: market === 'FUTURES' ? 'PERP' : 'SPOT', direction: 'LONG', assetClass: 'CRYPTO',
      baseSymbol: symbol, pairSymbol: `${symbol}/${quote}`, tags: ['CRYPTO', market, 'LONG', symbol],
      updatedAt: demoTimestamp, metrics, stripeClass: 'is-long',
      metricItems: Object.entries(metrics).map(([key, value]) => ({
        key, value: String(value), labelKey: `ui.app.text.position_stats_metric_${key}`,
      })),
    }
  })
  return {
    sections: [{
      id: 'demo-positions', title: tGlobal('ui.website_demo.asset_group'),
      itemIds: items.map(({ id }) => id), items,
    }],
    items,
    account_options: demoAccounts().map((account) => ({ ...account, enabled: true })),
    visual_panel_visible: true,
    include_stablecoin_value_in_chart: true,
  }
}

export function demoOrderHistory() {
  const records = positions.map(({ symbol, quote, market, quantity, entry }, index) => ({
    id: `demo-history-${index + 1}`,
    source_task_id: `demo-twap-${index + 1}`,
    exchange: exchanges[index].id,
    account: accountName(exchanges[index]),
    category: market === 'FUTURES' ? 'PERP' : 'SPOT',
    status: 'COMPLETED',
    task_type: 'TWAP',
    instrument: `${symbol}/${quote}`,
    direction: 'BUY',
    record_time: demoTimestamp,
    fills: [{ sequence: 1, direction: 'BUY', qty: quantity, avg_price: entry }],
  }))
  return { records, pagination: { page: 1, total_pages: 1, total: records.length } }
}

export function demoFundTransfer({ params }) {
  const { exchange, asset = 'USDT' } = params ?? {}
  const rows = getFundTransferExchangeLayout(exchange)?.rows ?? []
  const balances = rows.map(({ id }, index) => ({
    rowId: id, amount: index === 0 || asset === 'USDT' ? String(1200 / (index + 1)) : '0',
  }))
  return { snapshot: { asset, balances } }
}

export function demoProfitLoss() {
  const id = 'demo-ledger'
  const records = [
    { id: 'demo-pnl-btc', alias: 'BTC/USDT', realized_pnl_text: '180', created_at: demoTimestamp, label_ids: [] },
    { id: 'demo-pnl-eth', alias: 'ETH/USDT', realized_pnl_text: '144', created_at: demoTimestamp, label_ids: [] },
  ]
  return {
    items: [{
      id, alias: tGlobal('ui.website_demo.ledger'), labels: [], records,
      initial_capital_text: '5000', include_in_all_stats: true,
    }],
    active_ledger_id: id,
    record_page: { page: 1, total_pages: 1, total_records: records.length, unfiltered_total_records: records.length, records },
  }
}

export function demoTasks() {
  return {
    'demo-twap-1': {
      task_id: 'demo-twap-1', strategy_name: 'twap', status: 'COMPLETED',
      created_at: demoTimestamp,
      params: {
        account: 'binance/demo', exchange: 'binance', marketType: 'FUTURES',
        symbol: 'BTC', quoteCurrency: 'USDT', side: 'BUY', amount: 0.15,
      },
      realtime_stats: { filled_qty: 0.15, avg_price: 65800 },
    },
  }
}
