const samples = {
  trade: [
    ['SYS', 'Trading service initialized. Loaded 2 configured exchange accounts.', '交易服务已初始化，已加载 2 个交易所账号。'],
    ['AUTH', 'OK | Demo desktop session authorized.', 'OK | 演示客户端会话已授权。'],
    ['SETTINGS', 'Applied local trading panel preferences.', '已应用交易面板的本地偏好设置。'],
    ['FEED', 'Subscribed to Binance BTC/USDT perpetual ticker.', '已订阅 Binance BTC/USDT 永续合约行情。'],
    ['FEED-OKX', 'ETH/USDT spot feed connected.', 'ETH/USDT 现货行情已连接。'],
    ['POSITION', 'Binance BTC/USDT long: 0.150 BTC at 65,800.00 USDT.', 'Binance BTC/USDT 多仓：0.150 BTC，开仓均价 65,800.00 USDT。'],
    ['ORDERS', 'Reconciled 2 open limit orders for the OKX demo account.', '已同步 OKX 演示账号的 2 笔未成交限价单。'],
    ['HOTKEY', 'Loaded the trading panel hotkey profile.', '已加载交易面板的快捷键配置。'],
    ['MKT_RULE', 'BTC/USDT market rules loaded. Tick size: 0.10 USDT.', '已加载 BTC/USDT 交易规则，最小价格变动为 0.10 USDT。'],
    ['TWAP', 'Slice 1 of 3 filled: 0.050 BTC at 65,798.00 USDT.', '第 1 / 3 笔子单已成交：0.050 BTC，成交价 65,798.00 USDT。'],
    ['TWAP', 'Slice 2 of 3 filled: 0.050 BTC at 65,800.00 USDT.', '第 2 / 3 笔子单已成交：0.050 BTC，成交价 65,800.00 USDT。'],
    ['TWAP', 'Slice 3 of 3 filled: 0.050 BTC at 65,802.00 USDT.', '第 3 / 3 笔子单已成交：0.050 BTC，成交价 65,802.00 USDT。'],
    ['ALERT', 'BTC/USDT price crossed 67,000.00 USDT.', 'BTC/USDT 价格突破 67,000.00 USDT。'],
    ['RECORD', 'Archived completed TWAP task with 3 fills.', '已归档完成的 TWAP 任务，共 3 笔成交。'],
    ['HISTORY', 'Trade history refreshed. 2 records available.', '交易历史已刷新，现有 2 条记录。'],
    ['FEED-OKX', 'Heartbeat delayed. Reconnecting to the spot ticker.', '心跳响应超时，正在重新连接现货行情。'],
    ['FEED-OKX', 'Spot ticker reconnected. Latest snapshot received.', '现货行情已重新连接，已收到最新快照。'],
  ],
  lifecycle: [
    ['SYS', 'CoinCock service startup requested.', '已收到启动 CoinCock 服务的请求。'],
    ['SYS', 'Configuration loaded. Starting background services.', '配置已加载，正在启动后台服务。'],
    ['SYS', 'Trading service ready.', '交易服务已就绪。'],
  ],
  telegram: [
    ['TG-SYS', 'Telegram monitoring service initialized.', 'Telegram 监控服务已初始化。'],
    ['TG-CARD', 'Loaded Market Updates from the demo account.', '已从演示账号加载「市场快讯」频道。'],
    ['TG-TASK', 'Monitoring task matched keyword BTC.', '监控任务匹配到关键词 BTC。'],
    ['TG-TASK', 'Forwarded a matched message to the signal monitor.', '已将匹配的消息转交给信号监控。'],
  ],
}

const clearedSources = new Set()

export const wereDemoLogsCleared = (sourceId) => clearedSources.has(sourceId)
export const clearDemoLogs = (sourceId) => clearedSources.add(sourceId)

export function demoLogs(sourceId, language) {
  if (wereDemoLogsCleared(sourceId)) return []
  return (samples[sourceId] || []).map(([tag, english, chinese], index) => ({
    seq: index + 1,
    time_iso: `2026-01-15T12:30:${String(index * 3).padStart(2, '0')}Z`,
    tag,
    msg: language === 'zh' ? chinese : english,
  }))
}
