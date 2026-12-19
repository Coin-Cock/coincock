import { computed, ref } from 'vue'
import { tGlobal } from '@/i18n'

export const TRADING_PANEL_TAB_CUSTOM_NAME_MAX_LENGTH = 24
export const STRATEGY_TAB_ORDER_STORAGE_KEY = 'strategies_order_custom'
export const PLAN_TAB_ORDER_STORAGE_KEY = 'trade_plan_order_custom'
export const TRADING_PANEL_MAIN_PLAN_ORDER = Object.freeze([
  'CFSWING01', 'SCALED', 'CPM', 'HANDOFF', 'CFSWING02', 'GRID01', 'GRID02', 'GC',
])
export const TRADING_PANEL_MAIN_STRATEGY_ORDER = Object.freeze([
  'chase', 'limit_in_exchange', 'twap', 'break_even', 'cond', 'ladder', 'trail',
  'wick', 'btd', 'closeall', 'signal', 'strangle', 'flip', 'twbp',
])
export const TRADING_PANEL_STRATEGY_MENU_ORDER = Object.freeze([
  ...TRADING_PANEL_MAIN_STRATEGY_ORDER, 'controlprocess', 'manual_entry', 'manual_exit', 'alert',
])

const TRADING_PANEL_TAB_CUSTOM_NAMES_STORAGE_KEY = 'trade_panel_tab_custom_names'
const TRADING_PANEL_TAB_VISIBILITY_STORAGE_KEY = 'trade_panel_tab_visibility'

const STRATEGY_TAB_DEFINITIONS = Object.freeze([
  { key: 'chase', labelKey: 'ui.board_strategy.text.chase', englishLabel: 'Chase' },
  {
    key: 'limit_in_exchange',
    labelKey: 'ui.board_strategy.text.limit_in_exchange',
    englishLabel: 'LimitInExchange',
  },
  { key: 'twap', label: 'TWAP', englishLabel: 'TWAP' },
  { key: 'ladder', labelKey: 'strategy.ladder.title', englishLabel: 'Ladder' },
  { key: 'break_even', labelKey: 'ui.board_strategy.text.break_even', englishLabel: 'BreakEven' },
  { key: 'trail', labelKey: 'ui.board_strategy.text.trail', englishLabel: 'Trail' },
  { key: 'btd', labelKey: 'strategy.strategy_btd.text.label', englishLabel: 'BTD' },
  { key: 'signal', labelKey: 'ui.board_strategy.text.signal', englishLabel: 'Signal' },
  { key: 'wick', labelKey: 'ui.board_strategy.text.wick', englishLabel: 'Wick' },
  { key: 'twbp', labelKey: 'ui.board_strategy.text.twap2', englishLabel: 'TWBP' },
  { key: 'cond', labelKey: 'ui.board_strategy.text.cond', englishLabel: 'Cond' },
  { key: 'strangle', labelKey: 'ui.board_strategy.text.strangle', englishLabel: 'Strangle' },
  { key: 'flip', labelKey: 'ui.board_strategy.text.flip', englishLabel: 'Flip' },
  { key: 'closeall', labelKey: 'strategy.strategy_closeall.title', englishLabel: 'CloseAll' },
  { key: 'alert', labelKey: 'ui.board_strategy.text.alert', englishLabel: 'Alert' },
  { key: 'manual_entry', labelKey: 'ui.board_strategy.text.manual_entry', englishLabel: 'ManualEntry' },
  { key: 'manual_exit', labelKey: 'ui.board_strategy.text.manual_exit', englishLabel: 'ManualExit' },
  {
    key: 'controlprocess',
    labelKey: 'ui.board_strategy.tooltip.control_process',
    englishLabel: 'ControlProcess',
  },
])

export const PLAN_TAB_DEFINITIONS = Object.freeze([
  { key: 'CFSWING01', labelKey: 'ui.board_plan.text.cfswing01', englishLabel: 'CFswing01' },
  { key: 'SCALED', labelKey: 'ui.board_plan.text.scaled', englishLabel: 'Scaled' },
  { key: 'CPM', labelKey: 'ui.board_plan.text.cpm', englishLabel: 'CPM' },
  { key: 'HANDOFF', labelKey: 'ui.board_plan.text.handoff', englishLabel: 'Handoff' },
  { key: 'CFSWING02', labelKey: 'ui.board_plan.text.cfswing02', englishLabel: 'CFswing02' },
  { key: 'GRID01', labelKey: 'ui.board_plan.text.grid01', englishLabel: 'Grid01' },
  { key: 'GRID02', labelKey: 'ui.board_plan.text.grid02', englishLabel: 'Grid02' },
  { key: 'GC', labelKey: 'ui.board_plan.text.gc', englishLabel: 'GC' },
])

const ALL_TAB_DEFINITIONS = Object.freeze([...STRATEGY_TAB_DEFINITIONS, ...PLAN_TAB_DEFINITIONS])
const ALL_TAB_KEYS = new Set(ALL_TAB_DEFINITIONS.map((item) => item.key))
const PLAN_TYPE_TO_TAB_KEY_MAP = Object.freeze({
  plan_both_CFswing01: 'CFSWING01',
  plan_both_Scaled: 'SCALED',
  plan_both_CPM: 'CPM',
  plan_both_handoff: 'HANDOFF',
  plan_both_CFswing02: 'CFSWING02',
  plan_both_grid01: 'GRID01',
  plan_both_grid02: 'GRID02',
  plan_both_gc: 'GC',
})
const STRATEGY_NAME_TO_TAB_KEY_MAP = Object.freeze({
  limit: 'limit_in_exchange',
  limit_in_exchange: 'limit_in_exchange',
  ladder: 'ladder',
  chase: 'chase',
  cond: 'cond',
  break_even: 'break_even',
  twap: 'twap',
  trail: 'trail',
  btd: 'btd',
  wick: 'wick',
  strangle: 'strangle',
  flip: 'flip',
  closeall: 'closeall',
  signal: 'signal',
  twbp: 'twbp',
  alert: 'alert',
  manual_entry: 'manual_entry',
  manual_exit: 'manual_exit',
  controlprocess: 'controlprocess',
})

const getTabDefinitionByKey = (key) => ALL_TAB_DEFINITIONS.find((item) => item.key === key) || null
const normalizePlanType = (value) => String(value || '').trim()
const normalizeStrategyName = (value) => String(value || '').trim().toLowerCase()

const normalizeTradingPanelTabCustomName = (value) => {
  if (typeof value !== 'string') return ''
  return value
    .replace(/[\r\n]+/g, ' ')
    .trim()
    .slice(0, TRADING_PANEL_TAB_CUSTOM_NAME_MAX_LENGTH)
}

export const normalizeTradingPanelTabNames = (value) =>
  Object.fromEntries(Object.entries(value ?? {})
    .filter(([key]) => ALL_TAB_KEYS.has(key))
    .map(([key, name]) => [key, normalizeTradingPanelTabCustomName(name)])
    .filter(([, name]) => name))

export const normalizeTradingPanelTabVisibility = (value) =>
  Object.fromEntries(Object.entries(value ?? {})
    .filter(([key, visible]) => ALL_TAB_KEYS.has(key) && visible === false))

const readStoredTabSettings = (storageKey, normalize) => {
  try {
    return normalize(JSON.parse(localStorage.getItem(storageKey)))
  } catch {
    return {}
  }
}

const persistTradingPanelTabCustomNames = (namesMap) => {
  if (typeof localStorage === 'undefined') return

  const validEntries = Object.entries(namesMap || {}).filter(
    ([key, value]) => ALL_TAB_KEYS.has(key) && normalizeTradingPanelTabCustomName(value),
  )

  if (validEntries.length <= 0) {
    localStorage.removeItem(TRADING_PANEL_TAB_CUSTOM_NAMES_STORAGE_KEY)
    return
  }

  localStorage.setItem(
    TRADING_PANEL_TAB_CUSTOM_NAMES_STORAGE_KEY,
    JSON.stringify(Object.fromEntries(validEntries)),
  )
}

const persistTradingPanelTabVisibility = (visibilityMap) => {
  if (typeof localStorage === 'undefined') return

  const validEntries = Object.entries(visibilityMap || {}).filter(
    ([key, value]) => ALL_TAB_KEYS.has(key) && value === false,
  )

  if (validEntries.length <= 0) {
    localStorage.removeItem(TRADING_PANEL_TAB_VISIBILITY_STORAGE_KEY)
    return
  }

  localStorage.setItem(
    TRADING_PANEL_TAB_VISIBILITY_STORAGE_KEY,
    JSON.stringify(Object.fromEntries(validEntries)),
  )
}

const tradingPanelTabCustomNames = ref(readStoredTabSettings(
  TRADING_PANEL_TAB_CUSTOM_NAMES_STORAGE_KEY, normalizeTradingPanelTabNames,
))
const tradingPanelTabVisibility = ref(readStoredTabSettings(
  TRADING_PANEL_TAB_VISIBILITY_STORAGE_KEY, normalizeTradingPanelTabVisibility,
))

const getDefaultTradingPanelTabLabel = (key) => {
  const definition = getTabDefinitionByKey(key)
  if (!definition) return ''
  return definition.label || tGlobal(definition.labelKey)
}

const isTradingPanelTabVisible = (key) => {
  if (!ALL_TAB_KEYS.has(key)) return false
  return tradingPanelTabVisibility.value[key] !== false
}

const setTradingPanelTabCustomName = (key, value) => {
  if (!ALL_TAB_KEYS.has(key)) return

  const normalized = normalizeTradingPanelTabCustomName(value)
  const nextNames = { ...tradingPanelTabCustomNames.value }

  if (normalized) {
    nextNames[key] = normalized
  } else {
    delete nextNames[key]
  }

  tradingPanelTabCustomNames.value = nextNames
  persistTradingPanelTabCustomNames(nextNames)
}

const resetTradingPanelTabCustomName = (key) => {
  setTradingPanelTabCustomName(key, '')
}

const resetAllTradingPanelTabCustomNames = () => {
  tradingPanelTabCustomNames.value = {}
  persistTradingPanelTabCustomNames({})
  tradingPanelTabVisibility.value = {}
  persistTradingPanelTabVisibility({})
}

const setTradingPanelTabVisible = (key, visible) => {
  if (!ALL_TAB_KEYS.has(key)) return

  const nextVisibility = { ...tradingPanelTabVisibility.value }
  if (visible === false) {
    nextVisibility[key] = false
  } else {
    delete nextVisibility[key]
  }

  tradingPanelTabVisibility.value = nextVisibility
  persistTradingPanelTabVisibility(nextVisibility)
}

export const replaceTradingPanelTabCustomSettings = ({ namesMap, visibilityMap }) => {
  const nextNames = normalizeTradingPanelTabNames(namesMap)
  const nextVisibility = normalizeTradingPanelTabVisibility(visibilityMap)
  tradingPanelTabCustomNames.value = nextNames
  tradingPanelTabVisibility.value = nextVisibility
  persistTradingPanelTabCustomNames(nextNames)
  persistTradingPanelTabVisibility(nextVisibility)

  return {
    namesMap: { ...nextNames },
    visibilityMap: { ...nextVisibility },
  }
}

const resolveTradingPanelTabLabel = (key) =>
  tradingPanelTabCustomNames.value[key] || getDefaultTradingPanelTabLabel(key)

export const resolvePlanTypeTabKey = (planType) => PLAN_TYPE_TO_TAB_KEY_MAP[normalizePlanType(planType)] || ''

export const resolveStrategyNameTabKey = (strategyName) =>
  STRATEGY_NAME_TO_TAB_KEY_MAP[normalizeStrategyName(strategyName)] || ''

export const resolvePlanTypeDisplayLabel = (planType) => {
  const tabKey = resolvePlanTypeTabKey(planType)
  return tabKey ? resolveTradingPanelTabLabel(tabKey) : ''
}

export const resolveStrategyTypeDisplayLabel = (strategyName) => {
  const tabKey = resolveStrategyNameTabKey(strategyName)
  return tabKey ? resolveTradingPanelTabLabel(tabKey) : ''
}

const buildTabViewModel = (definition) => ({
  ...definition,
  customName: tradingPanelTabCustomNames.value[definition.key] || '',
  visible: isTradingPanelTabVisible(definition.key),
  displayLabel: resolveTradingPanelTabLabel(definition.key),
  originalLabel: getDefaultTradingPanelTabLabel(definition.key),
})

export function useTradingPanelTabCustomNames() {
  const strategyTabs = computed(() => STRATEGY_TAB_DEFINITIONS.map(buildTabViewModel))
  const strategyMenuTabs = computed(() => TRADING_PANEL_STRATEGY_MENU_ORDER.map((key) =>
    strategyTabs.value.find((item) => item.key === key),
  ))
  const planTabs = computed(() => PLAN_TAB_DEFINITIONS.map(buildTabViewModel))
  const visibleStrategyTabKeys = computed(() =>
    strategyTabs.value.filter((item) => item.visible).map((item) => item.key),
  )
  const visiblePlanTabKeys = computed(() =>
    planTabs.value.filter((item) => item.visible).map((item) => item.key),
  )
  const hasCustomTradingPanelTabNames = computed(() => {
    const hasCustomNames = Object.keys(tradingPanelTabCustomNames.value).length > 0
    const hasVisibilityOverrides = Object.keys(tradingPanelTabVisibility.value).length > 0
    return hasCustomNames || hasVisibilityOverrides
  })

  const strategyTabLabelMap = computed(() =>
    Object.fromEntries(strategyTabs.value.map((item) => [item.key, item.displayLabel])),
  )
  const planTabLabelMap = computed(() =>
    Object.fromEntries(planTabs.value.map((item) => [item.key, item.displayLabel])),
  )

  return {
    tradingPanelTabCustomNames,
    tradingPanelTabVisibility,
    strategyTabs,
    strategyMenuTabs,
    planTabs,
    visibleStrategyTabKeys,
    visiblePlanTabKeys,
    hasCustomTradingPanelTabNames,
    strategyTabLabelMap,
    planTabLabelMap,
    getDefaultTradingPanelTabLabel,
    isTradingPanelTabVisible,
    setTradingPanelTabCustomName,
    setTradingPanelTabVisible,
    resetTradingPanelTabCustomName,
    resetAllTradingPanelTabCustomNames,
    replaceTradingPanelTabCustomSettings,
    resolveTradingPanelTabLabel,
  }
}
