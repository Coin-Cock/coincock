import { CanceledError } from 'axios'
import { tGlobal } from '@/i18n'
import {
  demoAccounts, demoFundTransfer, demoMarketRuntime, demoOrderHistory, demoPositionStats, demoProfitLoss, demoTasks,
} from './tradingData'
import { telegramDemoResponses } from './telegramData'

const offlineMonitor = () => ({ running: false, service_state: { runtime_enabled: false } })

const readOnlyData = new Map([
  ['/accounts', demoAccounts],
  ['/account/fund-transfer/snapshot', demoFundTransfer],
  ['/account/profit-loss-ledgers', demoProfitLoss],
  ['/bayes-statistics', () => ({ models: [], samples: [] })],
  ['/discord-monitor/runtime', offlineMonitor],
  ['/history-processes', demoOrderHistory],
  ['/history-processes/deletion-options', () => ({})],
  ['/orders/runtime', () => demoMarketRuntime('orders')],
  ['/position-stats/runtime', demoPositionStats],
  ['/positions/runtime', () => demoMarketRuntime('positions')],
  ['/pm/positions/runtime', () => ({ items: [] })],
  ['/pm/subscriptions/runtime', () => ({ items: [] })],
  ['/settings/binance-usdc-pairs', () => ({ symbols: [], count: 0, default_count: 0 })],
  ['/settings/color-style', () => ({})],
  ['/settings/fee-rate-settings', () => ({})],
  ['/settings/save-templates', () => ({ items: [] })],
  ['/subscriptions/runtime', () => ({ items: [] })],
  ['/tasks', ({ params }) => params?.active_only ? {} : demoTasks()],
  ['/twitter-monitor/runtime', offlineMonitor],
  ...telegramDemoResponses,
])

export async function getDemoResponse(config) {
  const read = config.method === 'get' && readOnlyData.get(config.url)
  if (!read) throw new CanceledError(tGlobal('ui.website_demo.operation_unavailable'), config)
  return { data: read(config), status: 200, statusText: 'OK', headers: {}, config }
}
