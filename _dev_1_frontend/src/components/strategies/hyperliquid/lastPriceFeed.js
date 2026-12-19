const upper = (value) => String(value || '').trim().toUpperCase()

export const requiresHyperliquidLastFeed = (task = {}) => {
  const params = task.params || {}
  if (String(params.exchange || '').trim().toLowerCase() !== 'hyperliquid') return false
  if (task.feed_requires_ws_last) return true
  const strategy = String(task.strategy_name || params.strategy_name || '').toLowerCase()
  if (strategy === 'ladder') return true
  if (strategy === 'btd') return true
  if (strategy === 'trail') return upper(params.executionVenue || 'LOCAL') !== 'EXCHANGE'
  if (strategy === 'chase') return Number(params.triggerPrice) > 0 && !!params.triggerCondition
  if (strategy === 'cond') return upper(params.marketType || params.market_type) === 'SPOT'
  if (strategy === 'break_even') {
    return ['MARKET_EXCHANGE', 'LIMIT_EXCHANGE_PO'].includes(upper(params.executionType))
  }
  if (strategy === 'alert') {
    return ['SINGLE', 'AVERAGE', 'VOLATILITY_SINGLE', 'VOLATILITY_FORMULA', 'RELATIVE_STRENGTH']
      .includes(upper(params.alertMode || params.alert_mode || 'SINGLE')) &&
      upper(params.priceType || params.price_type || 'LAST') === 'LAST'
  }
  return false
}
