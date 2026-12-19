const alertStrategies = new Set(['alert', 'pm_alert', 'sm_alert'])

const alertNoticeKeys = new Set([
  'ui.backend.text.alert_value_triggered',
  'ui.backend.text.scheduled_time_triggered',
  'ui.backend.text.logic_formula_triggered',
  'ui.backend.text.pm_alert_price_triggered',
  'ui.backend.text.pm_alert_volatility_triggered',
  'ui.backend.text.social_media_alert_telegram_triggered',
  'ui.backend.text.social_media_alert_telegram_triggered_id_only',
  'ui.backend.text.social_media_alert_monitor_triggered',
  'ui.backend.text.social_media_alert_monitor_triggered_id_only',
  'strategy.strategy_alert.position_quantity.triggered',
  'strategy.strategy_alert.process_state.triggered',
  'strategy.strategy_alert.relative_strength.triggered_continuous',
  'strategy.strategy_alert.relative_strength.triggered_cumulative',
  'ui.backend.text.alert_expired',
  'ui.backend.text.manual_stop',
])

export const getAlertTaskBannerClass = (task, messageKey) => {
  if (!alertStrategies.has(task.strategy_name)) return null
  return task.status !== 'FAILED' && alertNoticeKeys.has(messageKey)
    ? 'warning-message'
    : 'error-message'
}
