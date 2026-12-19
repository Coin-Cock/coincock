import { tGlobal } from '@/i18n'

export const POSITION_SCENE_KEYS = Object.freeze({
  TOOLS_BULK_PARAMETERS: 'TOOLS_BULK_PARAMETERS',
  TRADING_PANEL_MANUAL_REFRESH: 'TRADING_PANEL_MANUAL_REFRESH',
  MANUAL_REFRESH: 'MANUAL_REFRESH',
  MANUAL_RECONNECT: 'MANUAL_RECONNECT',
  MANUAL_DISCONNECT: 'MANUAL_DISCONNECT',
  STARTUP_INITIALIZATION: 'STARTUP_INITIALIZATION',
  SCHEDULED_REFRESH: 'SCHEDULED_REFRESH',
  TASK_END_REFRESH: 'TASK_END_REFRESH',
  CPM_TASK_QUERY: 'CPM_TASK_QUERY',
  ALERT_POSITION_QUANTITY: 'ALERT_POSITION_QUANTITY',
  POSITION_STATS_MANUAL_REFRESH: 'POSITION_STATS_MANUAL_REFRESH',
  POSITION_STATS_AUTO_QUERY: 'POSITION_STATS_AUTO_QUERY',
  EARN_REDEEM_REFRESH: 'EARN_REDEEM_REFRESH',
  TAB_COMPLETE: 'TAB_COMPLETE',
  ACCOUNT_SWITCH: 'ACCOUNT_SWITCH',
  HL_CONFIRM_SUBNET: 'HL_CONFIRM_SUBNET',
  MARKET_TYPE_SWITCH: 'MARKET_TYPE_SWITCH',
})

const RUNTIME_SCENE_LABEL_KEYS = Object.freeze({
  [POSITION_SCENE_KEYS.TOOLS_BULK_PARAMETERS]: 'ui.app.text.utility_bulk_scene',
  [POSITION_SCENE_KEYS.TRADING_PANEL_MANUAL_REFRESH]:
    'ui.app.text.position_scene_trading_panel_manual_refresh',
  [POSITION_SCENE_KEYS.MANUAL_REFRESH]: 'ui.app.text.position_scene_manual_refresh',
  [POSITION_SCENE_KEYS.MANUAL_RECONNECT]: 'ui.app.text.position_scene_manual_reconnect',
  [POSITION_SCENE_KEYS.MANUAL_DISCONNECT]: 'ui.app.text.position_scene_manual_disconnect',
  [POSITION_SCENE_KEYS.STARTUP_INITIALIZATION]: 'ui.app.text.position_scene_startup_initialization',
  [POSITION_SCENE_KEYS.SCHEDULED_REFRESH]: 'ui.app.text.position_scene_scheduled_refresh',
  [POSITION_SCENE_KEYS.TASK_END_REFRESH]: 'ui.app.text.position_scene_task_end_refresh',
  [POSITION_SCENE_KEYS.CPM_TASK_QUERY]: 'ui.app.text.position_scene_cpm_task_query',
  [POSITION_SCENE_KEYS.ALERT_POSITION_QUANTITY]: 'strategy.strategy_alert.position_quantity.scene',
  [POSITION_SCENE_KEYS.POSITION_STATS_MANUAL_REFRESH]:
    'ui.app.text.position_scene_position_stats_manual_refresh',
  [POSITION_SCENE_KEYS.POSITION_STATS_AUTO_QUERY]:
    'ui.app.text.position_scene_position_stats_auto_query',
  [POSITION_SCENE_KEYS.EARN_REDEEM_REFRESH]: 'ui.app.text.position_scene_earn_redeem_refresh',
  [POSITION_SCENE_KEYS.TAB_COMPLETE]: 'ui.app.text.position_scene_tab_complete',
  [POSITION_SCENE_KEYS.ACCOUNT_SWITCH]: 'ui.app.text.position_scene_account_switch',
  [POSITION_SCENE_KEYS.HL_CONFIRM_SUBNET]: 'ui.app.text.position_scene_hl_confirm_subnet',
  [POSITION_SCENE_KEYS.MARKET_TYPE_SWITCH]: 'ui.app.text.position_scene_market_type_switch',
})

export const normalizeRuntimeSceneKey = (scene) => String(scene || '').trim()

export const resolveRuntimeSceneLabel = (scene) => {
  const sceneKey = normalizeRuntimeSceneKey(scene)
  if (!sceneKey) return ''
  const labelKey = RUNTIME_SCENE_LABEL_KEYS[sceneKey]
  if (!labelKey) return sceneKey
  const label = tGlobal(labelKey)
  return label && label !== labelKey ? label : sceneKey
}
