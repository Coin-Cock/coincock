import {
  applyGridPrecisionFeedModeLocks,
  isGridPrecisionFeedModePlan,
  resolveGridPrecisionFeedMode,
} from '@/components/plans/cards/gridPrecisionFeedMode'
import { isLadderTask, lockLadderFeedMap } from '@/components/strategies/ladder/ladderConfig'
import { lockPositionQuantityFeedMap, resolvePositionQuantityFeedMode, positionQuantityFeedReason } from '@/components/strategies/alert/objects/positionQuantity/positionQuantityFeed'
export { positionQuantityFeedReason as getTaskSaverFeedReasonKey }

export const FEED_MODE_THRIFTY = 'THRIFTY'
export const FEED_MODE_SAVER = 'SAVER'
export const FEED_MODE_PRECISION = 'PRECISION'
export const FEED_MODE_NONE = 'NONE'

const TASK_DEFAULT_FEED_MODE_STORAGE_KEY = 'trade_task_feed_mode_defaults'
const PLAN_DEFAULT_FEED_MODE_STORAGE_KEY = 'trade_plan_feed_mode_defaults'

export const DEFAULT_TASK_FEED_MODE = FEED_MODE_SAVER
export const DEFAULT_PLAN_FEED_MODE = FEED_MODE_PRECISION

const PLAN_FEED_MODE_DEFAULT_OVERRIDES = Object.freeze({
  GC: FEED_MODE_SAVER,
})

export const ALERT_TASK_FEED_MODE_KEYS = Object.freeze([
  'alert_price',
  'alert_funding',
  'alert_rsi',
  'alert_volume',
  'alert_volume_volatility_single',
  'alert_volatility_single',
  'alert_volatility_formula',
  'alert_relative_strength',
  'alert_webhook',
  'alert_social_media',
  'alert_process_state',
  'alert_position_quantity',
  'alert_other',
])

export const PREDICTION_MARKET_TASK_FEED_MODE_KEYS = Object.freeze([
  'pm_limit',
  'pm_alert_price',
  'pm_alert_volatility',
])

const ALERT_MODE_TO_FEED_MODE_KEY = Object.freeze({
  AVERAGE: 'alert_price',
  PM_AVERAGE: 'pm_alert_price',
  SINGLE: 'alert_price',
  FUNDING: 'alert_funding',
  RSI: 'alert_rsi',
  VOLUME: 'alert_volume',
  VOLUME_VOLATILITY_SINGLE: 'alert_volume_volatility_single',
  VOLATILITY_SINGLE: 'alert_volatility_single',
  VOLATILITY_FORMULA: 'alert_volatility_formula',
  RELATIVE_STRENGTH: 'alert_relative_strength',
  WEBHOOK: 'alert_webhook',
  TIMER: 'alert_other',
  SCHEDULED_TIME: 'alert_other',
  COMPOSITE_ARITHMETIC: 'alert_other',
  COMPOSITE_LOGIC: 'alert_other',
  SOCIAL_MEDIA: 'alert_social_media',
  PROCESS_STATE: 'alert_process_state',
  POSITION_QUANTITY: 'alert_position_quantity',
})

const PREDICTION_MARKET_ALERT_MODE_TO_FEED_MODE_KEY = Object.freeze({
  PM_PRICE: 'pm_alert_price',
  PM_VOLATILITY: 'pm_alert_volatility',
})

const TASK_FEED_MODE_DEFAULT_OVERRIDES = Object.freeze({
  ladder: FEED_MODE_PRECISION,
  break_even: FEED_MODE_PRECISION,
  trail: FEED_MODE_PRECISION,
  btd: FEED_MODE_PRECISION,
  signal: FEED_MODE_NONE,
  strangle: FEED_MODE_PRECISION,
  flip: FEED_MODE_PRECISION,
  closeall: FEED_MODE_SAVER,
  alert_price: FEED_MODE_PRECISION,
  alert_funding: FEED_MODE_SAVER,
  alert_rsi: FEED_MODE_SAVER,
  alert_volume: FEED_MODE_SAVER,
  alert_volume_volatility_single: FEED_MODE_SAVER,
  alert_volatility_single: FEED_MODE_PRECISION,
  alert_volatility_formula: FEED_MODE_PRECISION,
  alert_relative_strength: FEED_MODE_PRECISION,
  alert_webhook: FEED_MODE_NONE,
  alert_social_media: FEED_MODE_NONE,
  alert_process_state: FEED_MODE_NONE,
  alert_position_quantity: FEED_MODE_SAVER,
  alert_other: FEED_MODE_SAVER,
})

export const TRADING_PANEL_TASK_FEED_MODE_KEYS = Object.freeze([
  'pm_limit',
  'chase',
  'limit_in_exchange',
  'ladder',
  'twap',
  'break_even',
  'trail',
  'btd',
  'signal',
  'wick',
  'twbp',
  'cond',
  'strangle',
  'flip',
  'closeall',
  ...ALERT_TASK_FEED_MODE_KEYS,
  ...PREDICTION_MARKET_TASK_FEED_MODE_KEYS.filter((key) => key !== 'pm_limit'),
  'manual_entry',
  'manual_exit',
  'controlprocess',
])

export const TRADING_PANEL_PLAN_FEED_MODE_KEYS = Object.freeze([
  'CFSWING01',
  'SCALED',
  'CPM',
  'HANDOFF',
  'CFSWING02',
  'GRID01',
  'GRID02',
  'GC',
])

const TASK_FEED_MODE_KEY_SET = new Set(TRADING_PANEL_TASK_FEED_MODE_KEYS)
const PLAN_FEED_MODE_KEY_SET = new Set(TRADING_PANEL_PLAN_FEED_MODE_KEYS)
const NO_FEED_MODE_TASK_KEY_SET = new Set(['signal', 'alert_webhook', 'alert_social_media', 'alert_process_state'])
const NO_FEED_REASON_KEYS = {
  alert_webhook: 'strategy.strategy_alert.webhook.no_feed',
  signal: 'ui.app.text.signal_task_no_feed_subscription',
  pm_signal: 'ui.app.text.signal_task_no_feed_subscription',
  alert_social_media: 'ui.app.text.social_media_alert_no_feed_subscription',
  alert_process_state: 'strategy.strategy_alert.process_state.no_feed',
}
export const getTaskNoFeedReasonKey = (strategy, params) =>
  NO_FEED_REASON_KEYS[strategy] || NO_FEED_REASON_KEYS[resolveTaskFeedModePreferenceKey(strategy, params)] || ''
const PLAN_TYPE_TO_FEED_MODE_KEY = Object.freeze({
  plan_both_CFswing01: 'CFSWING01',
  plan_both_CFswing02: 'CFSWING02',
  plan_both_handoff: 'HANDOFF',
  plan_both_Scaled: 'SCALED',
  plan_both_grid01: 'GRID01',
  plan_both_grid02: 'GRID02',
  plan_both_CPM: 'CPM',
  plan_both_gc: 'GC',
})

const canUseStorage = () => typeof localStorage !== 'undefined'

export const normalizeFeedMode = (raw, fallback = FEED_MODE_SAVER) => {
  const normalized = String(raw || '')
    .trim()
    .toUpperCase()
  if (
    normalized === FEED_MODE_PRECISION ||
    normalized === FEED_MODE_SAVER ||
    normalized === FEED_MODE_THRIFTY ||
    normalized === FEED_MODE_NONE
  ) {
    return normalized
  }
  if (fallback === FEED_MODE_NONE) return FEED_MODE_NONE
  if (fallback === FEED_MODE_PRECISION) return FEED_MODE_PRECISION
  if (fallback === FEED_MODE_THRIFTY) return FEED_MODE_THRIFTY
  return FEED_MODE_SAVER
}

export const isNoFeedModeTask = (rawKey = '') => {
  const key = normalizeTaskFeedModeKey(rawKey)
  return NO_FEED_MODE_TASK_KEY_SET.has(key)
}

const normalizeTaskFeedModeKey = (rawKey) => {
  const normalized = String(rawKey || '')
    .trim()
    .toLowerCase()
  return TASK_FEED_MODE_KEY_SET.has(normalized) ? normalized : ''
}

const normalizePlanFeedModeKey = (rawKey) => {
  const rawText = String(rawKey || '').trim()
  if (!rawText) return ''

  if (PLAN_FEED_MODE_KEY_SET.has(rawText)) return rawText

  const upperKey = rawText.toUpperCase()
  if (PLAN_FEED_MODE_KEY_SET.has(upperKey)) return upperKey

  return PLAN_TYPE_TO_FEED_MODE_KEY[rawText] || ''
}

export const resolveAlertFeedModePreferenceKey = (alertMode = '') => {
  const normalizedMode = String(alertMode || '')
    .trim()
    .toUpperCase()
  return ALERT_MODE_TO_FEED_MODE_KEY[normalizedMode] || 'alert_other'
}

export const resolveTaskFeedModePreferenceKey = (strategyKey = '', params = null) => {
  const normalizedStrategyKey = String(strategyKey || '')
    .trim()
    .toLowerCase()
  const marketType = String(params?.marketType || params?.market_type || '')
    .trim()
    .toUpperCase()
  if (normalizedStrategyKey === 'limit_in_exchange' && marketType === 'PM') {
    return 'pm_limit'
  }
  if (normalizedStrategyKey === 'alert') {
    if (positionQuantityFeedReason(normalizedStrategyKey, params)) return resolveAlertFeedModePreferenceKey(params.alertMode)
    const pmAlertMode = String(
      params?.pmAlertMode || params?.pm_alert_mode || params?.alertMode || params?.alert_mode || '',
    )
      .trim()
      .toUpperCase()
    const pmAlertKey = PREDICTION_MARKET_ALERT_MODE_TO_FEED_MODE_KEY[pmAlertMode]
    if (pmAlertKey) return pmAlertKey
    if (marketType === 'PM') return 'pm_alert_price'
  }
  if (normalizedStrategyKey !== 'alert') {
    return normalizeTaskFeedModeKey(normalizedStrategyKey)
  }

  const alertMode = String(params?.alertMode || params?.alert_mode || '')
    .trim()
    .toUpperCase()
  return resolveAlertFeedModePreferenceKey(alertMode)
}

export const buildDefaultTaskFeedModeMap = () =>
  lockLadderFeedMap(lockPositionQuantityFeedMap(Object.fromEntries(
    TRADING_PANEL_TASK_FEED_MODE_KEYS.map((key) => [
      key,
      TASK_FEED_MODE_DEFAULT_OVERRIDES[key] || DEFAULT_TASK_FEED_MODE,
    ]),
  )))

export const buildDefaultPlanFeedModeMap = () =>
  applyGridPrecisionFeedModeLocks(
    Object.fromEntries(
      TRADING_PANEL_PLAN_FEED_MODE_KEYS.map((key) => [
        key,
        PLAN_FEED_MODE_DEFAULT_OVERRIDES[key] || DEFAULT_PLAN_FEED_MODE,
      ]),
    ),
  )

export const normalizeDefaultTaskFeedModeMap = (nextMap) => {
  const sanitized = buildDefaultTaskFeedModeMap()
  TRADING_PANEL_TASK_FEED_MODE_KEYS.forEach((key) => {
    sanitized[key] = isNoFeedModeTask(key)
      ? FEED_MODE_NONE
      : normalizeFeedMode(nextMap?.[key], sanitized[key])
  })

  return lockLadderFeedMap(lockPositionQuantityFeedMap(sanitized))
}

const readStoredFeedModeMap = (storageKey, normalize) => {
  if (canUseStorage()) {
    try {
      return normalize(JSON.parse(localStorage.getItem(storageKey)))
    } catch {
      // 存储不可读时按该市场的默认规则生成。
    }
  }
  return normalize()
}

const readStoredTaskFeedModeMap = () =>
  readStoredFeedModeMap(TASK_DEFAULT_FEED_MODE_STORAGE_KEY, normalizeDefaultTaskFeedModeMap)

const persistTaskFeedModeMap = (nextMap) => {
  if (!canUseStorage()) return
  localStorage.setItem(TASK_DEFAULT_FEED_MODE_STORAGE_KEY, JSON.stringify(normalizeDefaultTaskFeedModeMap(nextMap)))
}

const updateStoredTaskFeedModeEntry = (rawKey, mode) => {
  const key = normalizeTaskFeedModeKey(rawKey)
  if (!key) return

  const nextMap = readStoredTaskFeedModeMap()
  nextMap[key] = resolvePositionQuantityFeedMode(key, isNoFeedModeTask(key) ? FEED_MODE_NONE : normalizeFeedMode(mode, nextMap[key]))
  persistTaskFeedModeMap(nextMap)
}

export const getDefaultTaskFeedModeMap = () => readStoredTaskFeedModeMap()

export const normalizeDefaultPlanFeedModeMap = (nextMap) => {
  const sanitized = buildDefaultPlanFeedModeMap()
  TRADING_PANEL_PLAN_FEED_MODE_KEYS.forEach((key) => {
    sanitized[key] = isGridPrecisionFeedModePlan(key)
      ? FEED_MODE_PRECISION
      : normalizeFeedMode(nextMap?.[key], sanitized[key])
  })

  return sanitized
}

const readStoredPlanFeedModeMap = () =>
  readStoredFeedModeMap(PLAN_DEFAULT_FEED_MODE_STORAGE_KEY, normalizeDefaultPlanFeedModeMap)

const persistPlanFeedModeMap = (nextMap) => {
  if (!canUseStorage()) return
  localStorage.setItem(PLAN_DEFAULT_FEED_MODE_STORAGE_KEY, JSON.stringify(normalizeDefaultPlanFeedModeMap(nextMap)))
}

const updateStoredPlanFeedModeEntry = (rawKey, mode) => {
  const key = normalizePlanFeedModeKey(rawKey)
  if (!key) return

  const nextMap = readStoredPlanFeedModeMap()
  nextMap[key] = resolveGridPrecisionFeedMode(key, normalizeFeedMode(mode, nextMap[key]))
  persistPlanFeedModeMap(nextMap)
}

export const getDefaultPlanFeedModeMap = () => readStoredPlanFeedModeMap()

export const setDefaultTaskFeedModeMap = (nextMap) => persistTaskFeedModeMap(nextMap)

export const setDefaultPlanFeedModeMap = (nextMap) => persistPlanFeedModeMap(nextMap)

export const getDefaultTaskFeedMode = (strategyKey = '') => {
  if (isLadderTask(strategyKey)) return FEED_MODE_PRECISION
  const key = normalizeTaskFeedModeKey(strategyKey)
  if (!key) return DEFAULT_TASK_FEED_MODE
  if (isNoFeedModeTask(key)) return FEED_MODE_NONE
  return normalizeFeedMode(getDefaultTaskFeedModeMap()[key], DEFAULT_TASK_FEED_MODE)
}

export const getDefaultTaskFeedModeForPayload = (payload = {}, fallbackStrategyKey = '') => {
  const key = resolveTaskFeedModePreferenceKey(
    payload?.strategy_name || fallbackStrategyKey,
    payload,
  )
  if (!key) return DEFAULT_TASK_FEED_MODE
  return getDefaultTaskFeedMode(key)
}

export const getDefaultPlanFeedMode = (planKey = '') => {
  const key = normalizePlanFeedModeKey(planKey)
  if (!key) return DEFAULT_PLAN_FEED_MODE
  if (isGridPrecisionFeedModePlan(key)) return FEED_MODE_PRECISION
  return normalizeFeedMode(getDefaultPlanFeedModeMap()[key], DEFAULT_PLAN_FEED_MODE)
}

export const setDefaultTaskFeedMode = (strategyKey, mode) => updateStoredTaskFeedModeEntry(strategyKey, mode)

export const setDefaultPlanFeedMode = (planKey, mode) => updateStoredPlanFeedModeEntry(planKey, mode)

export const resolveFeedModeFromParams = (params, fallback = FEED_MODE_SAVER) => {
  if (!params || typeof params !== 'object') return normalizeFeedMode(undefined, fallback)
  return normalizeFeedMode(
    params.feedMode || params.feed_mode || params.marketFeedMode || params.market_feed_mode,
    fallback,
  )
}
