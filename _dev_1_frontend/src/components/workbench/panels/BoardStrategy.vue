<script setup>
import { STRATEGY_PARENT_PLAN_ID_KEY } from '@/components/strategies/composables/strategyConfigurationContext'
import { tGlobal } from '@/i18n'
import { buildTaskOrderConfirmation } from '@/components/strategies/registry/taskOrderConfirmation'
import { computed, nextTick, onMounted, onUnmounted, provide, ref, watch } from 'vue'
import { fitButtonText as vFitButtonText } from '@/directives/fitButtonText'
import api from '@/services/api/client'
import { useToast } from '@/composables/shared/useToast'
import FloatingTooltip from '@/components/shared/FloatingTooltip.vue'
import { useBaseData } from '@/composables/app/useBaseData'
import { useDraggableTabs } from '@/composables/shared/useDraggableTabs'
import {
  STRATEGY_TAB_ORDER_STORAGE_KEY,
  TRADING_PANEL_MAIN_STRATEGY_ORDER,
  useTradingPanelTabCustomNames,
} from '@/composables/user/useTradingPanelTabCustomNames'
import { useTradingPanelTabOverflowPreferences } from '@/composables/user/useTradingPanelTabOverflowPreferences'
import { PAGE_CONFIG_MEMORY_ENABLED_KEY } from '@/composables/user/usePageConfigMemory'
import {
  HYPERLIQUID_HIP3_SELECTED_ACCOUNT_DEMO_KEY,
  HYPERLIQUID_HIP3_SELECTED_ACCOUNT_KEY,
} from '@/composables/tools/useHyperliquidHip3Catalog'
import STRATEGY_VIEW_MAP from '@/components/strategies/registry/index_StrategyView'
import { useHyperliquidOrderConfirmation } from './hyperliquidOrderConfirmation'
import { FEED_MODE_PRECISION, getDefaultTaskFeedModeForPayload } from '@/utils/feedMode'
import {
  isPredictionMarketMarketType,
} from '@/components/strategies/predictionMarket/pmShared'
import { POSITION_STATS_CREATE_ALERT_SUBSCRIPTION_EVENT } from '@/constants/account/positionStatsBinding'

const props = defineProps({
  availableAccounts: Array,
  selectedAccount: String,
  isBaseAmountLocked: Boolean,
  copiedAlert: Object,
  copiedTask: { type: Object, default: null },
  mode: { type: String, default: 'STANDALONE' },
  slotConfig: { type: Object, default: () => ({}) },
  planParams: { type: Object, default: null },
  planId: String,
  slotWillDispatch: Boolean,
  globalTasks: { type: Object, default: () => ({}) },
  showSwitchHint: Boolean,
})

const emit = defineEmits([
  'switch-to-plan',
  'confirm-config',
  'cancel-config',
  'task-submit-committed',
  'start-optimistic-task',
  'resolve-optimistic-task',
  'end-optimistic-task',
])

provide(PAGE_CONFIG_MEMORY_ENABLED_KEY, () =>
  props.mode !== 'EMBEDDED' && !props.copiedTask && !props.copiedAlert,
)

const { addToast } = useToast()
const { confirmConfig } = useBaseData()
const { strategyTabLabelMap, tradingPanelTabCustomNames, visibleStrategyTabKeys } =
  useTradingPanelTabCustomNames()
const { strategyTabVisibleWidthRatio } = useTradingPanelTabOverflowPreferences()
const activeStrategyViewRef = ref(null)
const isSubmitting = ref(false)
const confirmHyperliquidOpening = useHyperliquidOrderConfirmation()

const strategyName = ref(localStorage.getItem('trade_strategy_tab') || 'chase')

const defaultStrategiesOrder = [...TRADING_PANEL_MAIN_STRATEGY_ORDER]
const visibleLimit = 7
const dropdownOpen = ref(false)
const strategyTabsBarRef = ref(null)
const strategyTrailingTabsRef = ref(null)
const strategyOverflowMeasureRef = ref(null)
// 模板回调只登记 DOM 节点，布局依赖实际测得的宽度。
const strategyTabMeasureRefs = new Map()
const strategyTabWidthMap = ref({})
const strategyTabsBarWidthPx = ref(0)
const strategyTrailingTabsWidthPx = ref(0)
const strategyOverflowTriggerWidthPx = ref(0)
let strategyTabsResizeObserver = null

const setStrategyTabMeasureRef = (key, element) => {
  if (element) {
    strategyTabMeasureRefs.set(key, element)
  } else {
    strategyTabMeasureRefs.delete(key)
  }
}

const syncStrategyTabMeasurements = () => {
  const nextWidthMap = {}

  defaultStrategiesOrder.forEach((key) => {
    const currentElement = strategyTabMeasureRefs.get(key)
    if (!currentElement) return
    nextWidthMap[key] = Math.ceil(currentElement.getBoundingClientRect().width)
  })

  strategyTabWidthMap.value = nextWidthMap
  strategyTabsBarWidthPx.value = strategyTabsBarRef.value
    ? Math.ceil(strategyTabsBarRef.value.getBoundingClientRect().width)
    : 0
  strategyTrailingTabsWidthPx.value =
    visibleTrailingStrategyTabKeys.value.length > 0 && strategyTrailingTabsRef.value
    ? Math.ceil(strategyTrailingTabsRef.value.getBoundingClientRect().width)
    : 0
  strategyOverflowTriggerWidthPx.value = strategyOverflowMeasureRef.value
    ? Math.ceil(strategyOverflowMeasureRef.value.getBoundingClientRect().width)
    : 0
}

const queueStrategyTabMeasurement = () => {
  nextTick(() => {
    syncStrategyTabMeasurements()
  })
}

const strategyTabMeasurementSignature = computed(() =>
  defaultStrategiesOrder.map((key) => strategyTabLabelMap.value[key] || '').join('|'),
)
const strategyLeadingWidthPx = computed(() => (props.mode === 'EMBEDDED' ? 0 : 16))
const strategyVisibleTabsMaxWidthPx = computed(() => {
  const configuredWidthPx = Math.floor(strategyTabsBarWidthPx.value * strategyTabVisibleWidthRatio.value)
  const safeVisibleWidthPx = Math.max(
    0,
    strategyTabsBarWidthPx.value - strategyTrailingTabsWidthPx.value,
  )

  if (!Number.isFinite(configuredWidthPx) || configuredWidthPx <= 0) {
    return safeVisibleWidthPx
  }

  return Math.max(0, Math.min(configuredWidthPx, safeVisibleWidthPx))
})
const visibleMainStrategyTabKeys = computed(() =>
  defaultStrategiesOrder.filter((key) => visibleStrategyTabKeys.value.includes(key)),
)

const {
  tabsOrder,
  fixedTabs,
  overflowPool,
  dynamicTabName,
  dropdownList,
  handleTabClickBase,
  handleDragStart,
  handleDragEnd,
  handleDragOver,
  handleDrop,
  dragOverTab,
} = useDraggableTabs(
  defaultStrategiesOrder,
  STRATEGY_TAB_ORDER_STORAGE_KEY,
  'trade_strategy_dynamic_tab',
  strategyName,
  {
    overflowMode: 'width',
    visibleLimit,
    fallbackVisibleLimit: visibleLimit,
    maxVisibleWidthPxRef: strategyVisibleTabsMaxWidthPx,
    tabWidthMapRef: strategyTabWidthMap,
    overflowTriggerWidthPxRef: strategyOverflowTriggerWidthPx,
    leadingWidthPxRef: strategyLeadingWidthPx,
    visibleTabKeysRef: visibleMainStrategyTabKeys,
  },
)

const STRATEGY_TAB_KEYS = [
  'chase',
  'limit_in_exchange',
  'cond',
  'break_even',
  'twap',
  'twbp',
  'trail',
  'btd',
  'flip',
  'closeall',
  'strangle',
  'signal',
  'wick',
  'controlprocess',
  'alert',
  'manual_entry',
  'manual_exit',
]

const normalizeStrategyTabName = (value) => {
  if (typeof value !== 'string') return ''
  const normalized = value.trim()
  return STRATEGY_TAB_KEYS.includes(normalized) ? normalized : ''
}

const isEmbeddedAllowedTabVisible = (tab) => {
  const normalized = normalizeStrategyTabName(tab)
  if (!normalized) return false
  if (normalized === 'controlprocess') {
    return (
      props.mode === 'EMBEDDED' &&
      !!props.slotConfig?._allowControlProcess &&
      visibleStrategyTabKeys.value.includes('controlprocess')
    )
  }
  return visibleStrategyTabKeys.value.includes(normalized)
}

const resolveEmbeddedStrategyTab = () => {
  const allowedRaw = Array.isArray(props.slotConfig?._allowedStrategies)
    ? props.slotConfig._allowedStrategies
    : null
  const allowedTabs = Array.isArray(allowedRaw)
    ? allowedRaw
        .map((x) => normalizeStrategyTabName(x))
        .filter((item) => item && isEmbeddedAllowedTabVisible(item))
    : null
  const allowedSet = allowedTabs && allowedTabs.length > 0 ? new Set(allowedTabs) : null

  const candidates = [
    props.slotConfig?._preferredStrategy,
    props.slotConfig?.strategy_name,
    props.slotConfig?.params?.strategy_name,
  ]
    .map((x) => normalizeStrategyTabName(x))
    .filter(Boolean)

  for (const candidate of candidates) {
    if (allowedSet && !allowedSet.has(candidate)) continue
    return candidate
  }

  if (allowedTabs && allowedTabs.length > 0) return allowedTabs[0]
  return 'chase'
}

watch(strategyName, (value) => {
  if (props.mode !== 'STANDALONE') return
  if (value !== 'manual_entry' && value !== 'manual_exit' && value !== 'controlprocess') {
    localStorage.setItem('trade_strategy_tab', value)
  }
})

watch(
  () => props.copiedAlert,
  (value) => {
    const copiedStrategy = String(value?.strategy_name || '').trim().toLowerCase()
    if (value && visibleStrategyTabKeys.value.includes('alert') && copiedStrategy === 'alert') {
      strategyName.value = 'alert'
    }
  },
  { immediate: true },
)

const embeddedAllowedStrategies = computed(() => {
  if (props.mode !== 'EMBEDDED') return null
  if (!Array.isArray(props.slotConfig?._allowedStrategies)) return null
  return [
    ...new Set(
      props.slotConfig._allowedStrategies
        .map((item) => normalizeStrategyTabName(item))
        .filter((item) => item && isEmbeddedAllowedTabVisible(item)),
    ),
  ]
})

const embeddedStrategySignature = computed(() => {
  if (props.mode !== 'EMBEDDED') return ''
  const allowed = Array.isArray(props.slotConfig?._allowedStrategies)
    ? props.slotConfig._allowedStrategies.join('|')
    : ''
  return [
    props.slotConfig?._preferredStrategy || '',
    props.slotConfig?.strategy_name || '',
    props.slotConfig?.params?.strategy_name || '',
    allowed,
  ].join('::')
})

const slotHeaderMeta = computed(() => {
  if (props.mode !== 'EMBEDDED') return null
  const meta = props.slotConfig?._headerMeta
  if (!meta || typeof meta !== 'object') return null

  const rows = Array.isArray(meta.rows) ? meta.rows : []
  return {
    mode: meta.mode || (rows.length > 0 ? 'BASIC' : 'NONE'),
    rows,
  }
})

const configTitle = computed(() => {
  if (props.mode === 'EMBEDDED' && props.slotConfig?._configTitle) {
    return props.slotConfig._configTitle
  }

  const idx = props.slotConfig?.index
  if (props.mode === 'EMBEDDED' && idx !== undefined && idx !== null) {
    return tGlobal('ui.board_strategy.tooltip.configure_position_param0', { p0: idx })
  }

  return tGlobal('ui.board_strategy.tooltip.configuration_tasks')
})

const disabledTabs = computed(() => {
  if (props.mode !== 'EMBEDDED') return []

  const allowed = embeddedAllowedStrategies.value
  if (!allowed) return []

  return STRATEGY_TAB_KEYS.filter((tab) => !allowed.includes(tab))
})
const isStrategyTabDisabled = (tab) => disabledTabs.value.includes(tab)

const showManualEntryTab = computed(
  () =>
    props.mode === 'EMBEDDED' &&
    !!props.slotConfig?._allowManualEntry &&
    visibleStrategyTabKeys.value.includes('manual_entry'),
)

const showManualExitTab = computed(
  () =>
    props.mode === 'EMBEDDED' &&
    !!props.slotConfig?._allowManualExit &&
    visibleStrategyTabKeys.value.includes('manual_exit'),
)

const showControlProcessTab = computed(
  () =>
    props.mode === 'EMBEDDED' &&
    !!props.slotConfig?._allowControlProcess &&
    visibleStrategyTabKeys.value.includes('controlprocess'),
)

const showAlertTab = computed(() => visibleStrategyTabKeys.value.includes('alert'))
const visibleTrailingStrategyTabKeys = computed(() => {
  const nextKeys = []

  if (showManualEntryTab.value) nextKeys.push('manual_entry')
  if (showManualExitTab.value) nextKeys.push('manual_exit')
  if (showControlProcessTab.value) nextKeys.push('controlprocess')
  if (showAlertTab.value) nextKeys.push('alert')

  return nextKeys
})
const showStrategyTrailingTabs = computed(
  () => visibleTrailingStrategyTabKeys.value.length > 0,
)
const strategySpecialTabMeasurementSignature = computed(() =>
  visibleTrailingStrategyTabKeys.value
    .map((key) => `${key}:${strategyTabLabelMap.value[key] || ''}`)
    .join('|'),
)

const currentSelectableStrategyTabs = computed(() => {
  if (props.mode === 'EMBEDDED') {
    const nextTabs = embeddedAllowedStrategies.value
      ? [...embeddedAllowedStrategies.value]
      : [...visibleMainStrategyTabKeys.value]
    if (showManualEntryTab.value) nextTabs.push('manual_entry')
    if (showManualExitTab.value) nextTabs.push('manual_exit')
    if (showControlProcessTab.value) nextTabs.push('controlprocess')
    if (showAlertTab.value) nextTabs.push('alert')
    return [...new Set(nextTabs)]
  }

  const nextTabs = [...visibleMainStrategyTabKeys.value]
  if (showAlertTab.value) nextTabs.push('alert')
  return [...new Set(nextTabs)]
})

watch(
  () => props.copiedTask,
  (value) => {
    if (!value || props.mode !== 'STANDALONE') return
    const nextStrategy = normalizeStrategyTabName(value.strategy_name)
    if (!nextStrategy || !currentSelectableStrategyTabs.value.includes(nextStrategy)) {
      return
    }
    strategyName.value = nextStrategy
  },
  { immediate: true, deep: true },
)

const embeddedHeaderRows = computed(() => {
  const rows = slotHeaderMeta.value?.rows
  return Array.isArray(rows) ? rows : []
})

const formatHeaderCellValue = (value) => {
  if (value === undefined || value === null || value === '') return '--'
  if (typeof value === 'number' && Number.isFinite(value)) {
    if (Math.abs(value) >= 1000 || Number.isInteger(value)) return value
    return parseFloat(value.toFixed(6))
  }
  return value
}

const formatHeaderRowValue = (row) => {
  const left = formatHeaderCellValue(row?.value)
  const unitText = row?.unit ? ` ${row.unit}` : ''
  if (row?.total === undefined || row?.total === null || row?.total === '') {
    return `${left}${unitText}`
  }
  const right = formatHeaderCellValue(row.total)
  return `${left}${unitText} / ${right}${unitText}`
}

const handleTabClick = (name) => {
  if (disabledTabs.value.includes(name)) return
  handleTabClickBase(name)
  dropdownOpen.value = false
}

const handlePositionStatsCreateAlertSubscription = () => {
  if (props.mode !== 'STANDALONE') return
  if (!currentSelectableStrategyTabs.value.includes('alert')) return
  handleTabClickBase('alert')
  dropdownOpen.value = false
}

const hasCustomStrategyTabLabel = (key) =>
  Boolean(normalizeStrategyTabName(key) && tradingPanelTabCustomNames.value[key])

watch(strategyTabMeasurementSignature, () => {
  queueStrategyTabMeasurement()
})

watch(strategySpecialTabMeasurementSignature, () => {
  queueStrategyTabMeasurement()
})

watch(visibleStrategyTabKeys, () => {
  queueStrategyTabMeasurement()
})

watch(
  () => props.mode,
  () => {
    queueStrategyTabMeasurement()
  },
)

watch(
  () => tabsOrder.value.join('|'),
  () => {
    queueStrategyTabMeasurement()
  },
)

watch(
  currentSelectableStrategyTabs,
  (visibleTabs) => {
    if (Array.isArray(visibleTabs) && visibleTabs.includes(strategyName.value)) return
    strategyName.value = Array.isArray(visibleTabs) && visibleTabs.length > 0 ? visibleTabs[0] : ''
    dropdownOpen.value = false
  },
  { immediate: true },
)

watch(
  embeddedStrategySignature,
  () => {
    if (props.mode !== 'EMBEDDED') return
    const nextTab = resolveEmbeddedStrategyTab()
    if (!nextTab || strategyName.value === nextTab) return
    handleTabClickBase(nextTab)
    dropdownOpen.value = false
  },
  { immediate: true },
)

const currentStrategyView = computed(() => {
  if (!strategyName.value) return null
  return STRATEGY_VIEW_MAP[strategyName.value] || STRATEGY_VIEW_MAP.chase
})
const strategyNeedsGlobalTasks = computed(() => strategyName.value === 'controlprocess')
const currentStrategyGlobalTasks = computed(() =>
  strategyNeedsGlobalTasks.value ? props.globalTasks : undefined,
)
const shouldForwardCopiedTaskPreset = computed(
  () => !['controlprocess', 'manual_entry', 'manual_exit'].includes(strategyName.value),
)

const selectedAccountName = computed(() => {
  const account = (props.availableAccounts || []).find(
    (a) => a.id === props.selectedAccount && !a.isBreak,
  )
  return account ? account.name : tGlobal('ui.board_strategy.text.name')
})

const selectedAccountIsDemo = computed(() => {
  const account = (props.availableAccounts || []).find(
    (item) => item.id === props.selectedAccount && !item.isBreak,
  )
  return Boolean(account?.local_account_is_demo)
})

provide(STRATEGY_PARENT_PLAN_ID_KEY, computed(() => props.planId || ''))
provide(HYPERLIQUID_HIP3_SELECTED_ACCOUNT_KEY, computed(() => props.selectedAccount || ''))
provide(HYPERLIQUID_HIP3_SELECTED_ACCOUNT_DEMO_KEY, selectedAccountIsDemo)

const normalizePayload = (payload) => {
  if (!payload || typeof payload !== 'object') return null

  const cloned = { ...payload }
  const meta = cloned._meta && typeof cloned._meta === 'object' ? cloned._meta : {}
  delete cloned._meta

  if (!cloned.strategy_name) {
    cloned.strategy_name = strategyName.value
  }

  if (typeof cloned.symbol === 'string') {
    cloned.symbol = cloned.symbol.toUpperCase()
  }

  return { payload: cloned, meta }
}

const isBlockedBaseAmountOpenPayload = (payload) => {
  if (!props.isBaseAmountLocked) return false

  const marketType = String(payload?.marketType || '')
    .trim()
    .toUpperCase()
  const action = String(payload?.action || '')
    .trim()
    .toUpperCase()
  const orderMode = String(payload?.orderMode || '')
    .trim()
    .toUpperCase()
  const side = String(payload?.side || '')
    .trim()
    .toUpperCase()

  if (orderMode !== 'BY_BASE') return false
  if (marketType === 'SPOT') return side === 'BUY'
  return action === 'OPEN'
}

const toFormParams = (payload) => {
  const form = new URLSearchParams()

  Object.entries(payload).forEach(([key, value]) => {
    if (value === undefined || value === null) return
    if (typeof value === 'object') return

    form.append(key, typeof value === 'boolean' ? String(value) : `${value}`)
  })

  return form
}


const isForcedPrecisionHyperliquidAlertPayload = (payload) => {
  const strategyKey = String(payload?.strategy_name || strategyName.value || '').trim().toLowerCase()
  if (strategyKey !== 'alert') return false
  const exchangeId = String(payload?.exchange || '').trim().toLowerCase()
  if (exchangeId !== 'hyperliquid') return false
  const alertMode = String(payload?.alertMode || payload?.alert_mode || 'SINGLE').trim().toUpperCase()
  if (!['SINGLE', 'AVERAGE', 'VOLATILITY_SINGLE', 'VOLATILITY_FORMULA'].includes(alertMode)) return false
  const priceType = String(payload?.priceType || payload?.price_type || 'LAST').trim().toUpperCase()
  return priceType === 'LAST'
}

const confirmOpeningForCurrentTask = async (payload, openingSides, selectedAccount) => {
  const submittedStrategy = strategyName.value
  const submittedPlan = props.planId
  const isCurrent = () =>
    props.selectedAccount === selectedAccount &&
    strategyName.value === submittedStrategy &&
    props.planId === submittedPlan

  isSubmitting.value = true
  try {
    const confirmed = await confirmHyperliquidOpening({
      selectedAccount,
      params: payload,
      openingSides,
      isCurrent,
    })
    return confirmed && isCurrent()
  } finally {
    isSubmitting.value = false
  }
}

const submitTask = async (rawPayload) => {
  if (isSubmitting.value) return
  const normalized = normalizePayload(rawPayload)
  if (!normalized) return

  const { payload, meta } = normalized
  const selectedAccount = props.selectedAccount

  if (props.mode === 'EMBEDDED') {
    if (props.slotConfig?._is_automated) {
      payload._is_automated = true
    }
    if (
      props.slotWillDispatch &&
      !(await confirmOpeningForCurrentTask(payload, meta.openingSides, selectedAccount))
    ) return
    emit('task-submit-committed', { mode: props.mode, payload: { ...payload } })
    emit('confirm-config', payload)
    return
  }

  if (isBlockedBaseAmountOpenPayload(payload)) {
    alert(
      tGlobal(
        'strategy.strategy_view_chase.dialog.currently_function_opening_position_based_coin_quantity_locked_place_order_based_quoted_quantity_instead',
      ),
    )
    return
  }

  if (!props.selectedAccount) {
    alert(tGlobal('ui.board_strategy.dialog.select_account'))
    return
  }

  if (props.mode !== 'EMBEDDED' && confirmConfig.value.tactical) {
    const confirmMsg = buildTaskOrderConfirmation(payload, strategyName.value)
    if (!confirm(confirmMsg)) return
  }

  if (!(await confirmOpeningForCurrentTask(payload, meta.openingSides, selectedAccount))) return
  emit('task-submit-committed', { mode: props.mode, payload: { ...payload } })
  isSubmitting.value = true

  const [exchange, account] = selectedAccount.split('/')
  payload.exchange = exchange
  payload.account = account
  payload.account_desc = selectedAccountName.value
  if (isForcedPrecisionHyperliquidAlertPayload(payload)) {
    payload.feedMode = FEED_MODE_PRECISION
    payload.feed_mode = FEED_MODE_PRECISION
    payload.marketFeedMode = FEED_MODE_PRECISION
    payload.market_feed_mode = FEED_MODE_PRECISION
  }
  const strategyLevelFeedModeOverride =
    payload.feedMode ||
    payload.feed_mode ||
    payload.marketFeedMode ||
    payload.market_feed_mode
  payload.feedMode =
    strategyLevelFeedModeOverride ||
    getDefaultTaskFeedModeForPayload(payload, strategyName.value)

  const shouldUsePmOptimisticTask = isPredictionMarketMarketType(
    payload?.marketType || payload?.market_type,
  )
  const isOptimistic = (!!meta.optimistic || shouldUsePmOptimisticTask) && !payload._is_automated
  let tempId = null

  if (isOptimistic) {
    tempId = `temp_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`
    emit('start-optimistic-task', {
      task_id: tempId,
      strategy_name: payload.strategy_name,
      status: 'LOADING',
      progress: tGlobal('ui.board_strategy.progress.progress'),
      params: { ...payload },
      creation_time: new Date().toISOString(),
      is_optimistic: true,
    })
  }

  try {
    const res = await api.post('/execute_strategy', toFormParams(payload))

    if (isOptimistic && tempId && res?.data?.task?.task_id) {
      emit('resolve-optimistic-task', { tempId, task: res.data.task })
    }

    addToast({
      title: tGlobal('ui.board_strategy.tooltip.order_placed_successfully'),
      type: 'success',
      size: 'small',
    })

    if (activeStrategyViewRef.value?.onSubmitSuccess) {
      activeStrategyViewRef.value.onSubmitSuccess(res?.data || {})
    }
  } catch (error) {
    if (isOptimistic && tempId) {
      emit('end-optimistic-task', tempId)
    }
    alert(tGlobal('ui.board_strategy.dialog.submission_failed_param0', { p0: error.message }))
  } finally {
    isSubmitting.value = false
  }
}

onMounted(() => {
  queueStrategyTabMeasurement()

  if (typeof ResizeObserver !== 'undefined' && strategyTabsBarRef.value) {
    strategyTabsResizeObserver = new ResizeObserver(() => {
      syncStrategyTabMeasurements()
    })
    strategyTabsResizeObserver.observe(strategyTabsBarRef.value)
  }

  if (typeof window !== 'undefined') {
    window.addEventListener('resize', syncStrategyTabMeasurements)
    window.addEventListener(
      POSITION_STATS_CREATE_ALERT_SUBSCRIPTION_EVENT,
      handlePositionStatsCreateAlertSubscription,
    )
  }
})

onUnmounted(() => {
  if (strategyTabsResizeObserver) {
    strategyTabsResizeObserver.disconnect()
    strategyTabsResizeObserver = null
  }

  if (typeof window !== 'undefined') {
    window.removeEventListener('resize', syncStrategyTabMeasurements)
    window.removeEventListener(
      POSITION_STATS_CREATE_ALERT_SUBSCRIPTION_EVENT,
      handlePositionStatsCreateAlertSubscription,
    )
  }
})
</script>

<template>
  <div class="strategy-view-content">
    <div class="embedded-header" v-if="mode === 'EMBEDDED'">
      <div class="config-info">
        &nbsp;{{ configTitle }}

        <template
          v-for="(row, rowIdx) in embeddedHeaderRows"
          :key="`${row.label || 'row'}-${rowIdx}`"
        >
          <span class="divider">|</span>
          <span class="dim-info">
            {{ row.label }}:
            <span :class="{ 'warn-text': row.warn }">
              {{ formatHeaderRowValue(row) }}
            </span>
          </span>
        </template>
      </div>
      <button class="exit-config-btn" @click="emit('cancel-config')">
        {{ $t('ui.board_strategy.text.exit_configuration') }}
      </button>
    </div>

    <div ref="strategyTabsBarRef" class="binance-tabs">
      <div class="switch-btn-container" v-if="mode === 'STANDALONE'">
        <FloatingTooltip placement="left" align="center" tooltip-class="compact-floating-tooltip">
          <div class="switch-btn" @click="emit('switch-to-plan')">
            <span v-if="showSwitchHint" class="exclamation-icon" aria-hidden="true">!</span>
            <svg
              xmlns="http://www.w3.org/2000/svg"
              width="16"
              height="16"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="2"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <polyline points="9 18 15 12 9 6"></polyline>
            </svg>
          </div>
          <template #content>
            <span class="tt-desc">{{ $t('ui.board_strategy.tooltip.data_tooltip') }}</span>
          </template>
        </FloatingTooltip>
      </div>

      <div class="strategy-main-tabs">
        <div
          v-for="(strat, index) in fixedTabs"
          :key="strat"
          class="tab-item"
          :class="{
            'first-tab': index === 0,
            'no-indent': mode === 'EMBEDDED' && index === 0,
            active: strategyName === strat,
            disabled: isStrategyTabDisabled(strat),
            'drag-over': dragOverTab === strat,
          }"
          :draggable="!isStrategyTabDisabled(strat)"
          @dragstart="handleDragStart(strat, $event)"
          @dragend="handleDragEnd"
          @dragover="handleDragOver(strat, $event)"
          @drop="handleDrop(strat)"
          @click="handleTabClick(strat)"
        >
          <FloatingTooltip
            placement="top"
            align="center"
            :disabled="!isStrategyTabDisabled(strat)"
            tooltip-class="compact-floating-tooltip small-floating-tooltip"
          >
            <span class="tab-item__label" :title="strategyTabLabelMap[strat]">
              {{ strategyTabLabelMap[strat] }}
            </span>
            <template #content>
              <span class="tt-desc">{{ $t('ui.board_strategy.tooltip.unsupported_strategy_type') }}</span>
            </template>
          </FloatingTooltip>
          <div class="active-bar" v-if="strategyName === strat"></div>
        </div>

        <div
          v-if="overflowPool.length > 0"
          class="tab-item"
          :class="{
            'first-tab': fixedTabs.length === 0,
            'no-indent': mode === 'EMBEDDED' && fixedTabs.length === 0,
            active: strategyName === dynamicTabName,
            disabled: isStrategyTabDisabled(dynamicTabName),
            'drag-over': dragOverTab === dynamicTabName,
          }"
          :draggable="!isStrategyTabDisabled(dynamicTabName)"
          @dragstart="handleDragStart(dynamicTabName, $event)"
          @dragend="handleDragEnd"
          @dragover="handleDragOver(dynamicTabName, $event)"
          @drop="handleDrop(dynamicTabName)"
          @click="handleTabClick(dynamicTabName)"
        >
          <FloatingTooltip
            placement="top"
            align="center"
            :disabled="!isStrategyTabDisabled(dynamicTabName)"
            tooltip-class="compact-floating-tooltip small-floating-tooltip"
          >
            <span class="tab-item__label" :title="strategyTabLabelMap[dynamicTabName]">
              {{ strategyTabLabelMap[dynamicTabName] }}
            </span>
            <template #content>
              <span class="tt-desc">{{ $t('ui.board_strategy.tooltip.unsupported_strategy_type') }}</span>
            </template>
          </FloatingTooltip>
          <div class="active-bar" v-if="strategyName === dynamicTabName"></div>
        </div>

        <div
          v-if="overflowPool.length > 0"
          class="tab-more-container"
          @mouseenter="dropdownOpen = true"
          @mouseleave="dropdownOpen = false"
        >
          <div class="tab-more-btn" :class="{ open: dropdownOpen }">
            <svg viewBox="0 0 24 24" width="12" height="12" fill="currentColor">
              <path d="M12 16L6 10H18L12 16Z"></path>
            </svg>
          </div>

          <Transition name="fade-fast">
            <div class="tab-dropdown-menu" v-if="dropdownOpen">
              <div
                v-for="strat in dropdownList"
                :key="strat"
                class="dropdown-item"
                v-option-title="strategyTabLabelMap[strat]"
                :class="{
                  active: strategyName === strat,
                  disabled: isStrategyTabDisabled(strat),
                }"
                :draggable="!isStrategyTabDisabled(strat)"
                @dragstart="handleDragStart(strat, $event)"
                @dragend="handleDragEnd"
                @click="handleTabClick(strat)"
              >
                <FloatingTooltip
                  placement="left"
                  align="center"
                  :disabled="!isStrategyTabDisabled(strat)"
                  tooltip-class="compact-floating-tooltip small-floating-tooltip"
                >
                  <span class="dd-label" :title="strategyTabLabelMap[strat]">
                    {{ strategyTabLabelMap[strat] }}
                  </span>
                  <template #content>
                    <span class="tt-desc">{{ $t('ui.board_strategy.tooltip.unsupported_strategy_type') }}</span>
                  </template>
                </FloatingTooltip>
                <svg v-if="strategyName === strat" class="check-icon" viewBox="0 0 24 24">
                  <path
                    d="M9 16.17L4.83 12l-1.42 1.41L9 19 21 7l-1.41-1.41L9 16.17z"
                    fill="currentColor"
                  />
                </svg>
              </div>
            </div>
          </Transition>
        </div>
      </div>

      <div
        v-if="showStrategyTrailingTabs"
        ref="strategyTrailingTabsRef"
        class="strategy-trailing-tabs"
      >
        <div
          v-if="showControlProcessTab"
          class="tab-item special-tab"
          :class="{
            active: strategyName === 'controlprocess',
            disabled: isStrategyTabDisabled('controlprocess'),
          }"
          @click="handleTabClick('controlprocess')"
          :title="$t('ui.board_strategy.tooltip.control_process')"
        >
          <FloatingTooltip
            placement="top"
            align="center"
            :disabled="!isStrategyTabDisabled('controlprocess')"
            tooltip-class="compact-floating-tooltip small-floating-tooltip"
          >
            <div class="special-tab__content">
              <svg
                xmlns="http://www.w3.org/2000/svg"
                viewBox="0 0 24 24"
                width="15"
                height="15"
                fill="none"
                stroke="currentColor"
                stroke-width="1.5"
                stroke-linecap="round"
                stroke-linejoin="round"
                :style="{
                  opacity: strategyName === 'controlprocess' ? 1 : 0.92,
                  transform: 'translateY(1px)',
                }"
              >
                <path d="M8.5 11V14M7 12.5L10 12.5" />
                <path d="M2.62271 15.1185L2.08029 17.3766C1.69894 18.9643 2.71265 20.552 4.34414 20.9225C5.71996 21.2349 7.1352 20.5814 7.75663 19.3466L7.88464 19.0923C8.45521 17.9586 9.63921 17.2399 10.9364 17.2399H13.0636C14.3608 17.2399 15.5448 17.9586 16.1154 19.0923L16.2434 19.3466C16.8648 20.5814 18.28 21.2349 19.6559 20.9225C21.2873 20.552 22.3011 18.9643 21.9197 17.3766L20.8349 12.8603C20.2217 10.3074 19.915 9.03089 19.0453 8.19371C18.8251 7.98184 18.5819 7.79404 18.3198 7.63367C17.2841 7 15.9371 7 13.2432 7H10.7568C8.06287 7 6.71588 7 5.68024 7.63367C5.41814 7.79404 5.17486 7.98184 4.95474 8.19371C4.32815 8.79682 3.99384 9.62792 3.6266 11" />
                <path d="M12 7V6C12 5.44772 12.4477 5 13 5H14C14.5523 5 15 4.55228 15 4V3" />
                <path d="M16 11C16 11.5523 15.5523 12 15 12C14.4477 12 14 11.5523 14 11C14 10.4477 14.4477 10 15 10C15.5523 10 16 10.4477 16 11Z" fill="currentColor" stroke="none" />
                <path d="M18 14C18 14.5523 17.5523 15 17 15C16.4477 15 16 14.5523 16 14C16 13.4477 16.4477 13 17 13C17.5523 13 18 13.4477 18 14Z" fill="currentColor" stroke="none" />
              </svg>
            </div>
            <template #content>
              <span class="tt-desc">{{ $t('ui.board_strategy.tooltip.unsupported_strategy_type') }}</span>
            </template>
          </FloatingTooltip>
          <div class="active-bar" v-if="strategyName === 'controlprocess'"></div>
        </div>

        <div
          class="tab-item special-tab"
          :class="{
            'special-tab--with-label': hasCustomStrategyTabLabel('manual_entry'),
            active: strategyName === 'manual_entry',
            disabled: isStrategyTabDisabled('manual_entry'),
          }"
          @click="handleTabClick('manual_entry')"
          :title="$t('ui.board_strategy.tooltip.opened_position_entry')"
          v-if="showManualEntryTab"
        >
          <FloatingTooltip
            placement="top"
            align="center"
            :disabled="!isStrategyTabDisabled('manual_entry')"
            tooltip-class="compact-floating-tooltip small-floating-tooltip"
          >
            <div class="special-tab__content">
              <svg
                xmlns="http://www.w3.org/2000/svg"
                viewBox="0 0 24 24"
                width="14"
                height="14"
                fill="none"
                stroke="currentColor"
                stroke-width="1.4"
                stroke-linecap="round"
                stroke-linejoin="round"
                :style="{
                  opacity: strategyName === 'manual_entry' ? 1 : 0.9,
                  transform: 'translateY(1.2px)',
                }"
              >
                <path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"></path>
                <path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"></path>
              </svg>
              <span
                v-if="hasCustomStrategyTabLabel('manual_entry')"
                class="special-tab__label"
                :title="strategyTabLabelMap.manual_entry"
              >
                {{ strategyTabLabelMap.manual_entry }}
              </span>
            </div>
            <template #content>
              <span class="tt-desc">{{ $t('ui.board_strategy.tooltip.unsupported_strategy_type') }}</span>
            </template>
          </FloatingTooltip>
          <div
            class="active-bar active-bar-manual-entry"
            v-if="strategyName === 'manual_entry'"
          ></div>
        </div>

        <div
          class="tab-item special-tab"
          :class="{
            'special-tab--with-label': hasCustomStrategyTabLabel('manual_exit'),
            active: strategyName === 'manual_exit',
            disabled: isStrategyTabDisabled('manual_exit'),
          }"
          @click="handleTabClick('manual_exit')"
          :title="$t('ui.board_strategy.tooltip.closed_position_entry')"
          v-if="showManualExitTab"
        >
          <FloatingTooltip
            placement="top"
            align="center"
            :disabled="!isStrategyTabDisabled('manual_exit')"
            tooltip-class="compact-floating-tooltip small-floating-tooltip"
          >
            <div class="special-tab__content">
              <svg
                xmlns="http://www.w3.org/2000/svg"
                viewBox="0 0 24 24"
                width="14"
                height="14"
                fill="none"
                stroke="currentColor"
                stroke-width="1.4"
                stroke-linecap="round"
                stroke-linejoin="round"
                :style="{
                  opacity: strategyName === 'manual_exit' ? 1 : 0.9,
                  transform: 'translateY(1.2px) scaleX(-1)',
                }"
              >
                <path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"></path>
                <path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"></path>
              </svg>
              <span
                v-if="hasCustomStrategyTabLabel('manual_exit')"
                class="special-tab__label"
                :title="strategyTabLabelMap.manual_exit"
              >
                {{ strategyTabLabelMap.manual_exit }}
              </span>
            </div>
            <template #content>
              <span class="tt-desc">{{ $t('ui.board_strategy.tooltip.unsupported_strategy_type') }}</span>
            </template>
          </FloatingTooltip>
          <div
            class="active-bar active-bar-manual-exit"
            v-if="strategyName === 'manual_exit'"
          ></div>
        </div>

        <div
          v-if="showAlertTab"
          class="tab-item special-tab"
          :class="{
            'special-tab--with-label': hasCustomStrategyTabLabel('alert'),
            active: strategyName === 'alert',
            disabled: isStrategyTabDisabled('alert'),
          }"
          @click="handleTabClick('alert')"
          :title="$t('ui.board_strategy.tooltip.alarm')"
        >
          <FloatingTooltip
            placement="top"
            align="center"
            :disabled="!isStrategyTabDisabled('alert')"
            tooltip-class="compact-floating-tooltip small-floating-tooltip"
          >
            <div class="special-tab__content">
              <svg
                xmlns="http://www.w3.org/2000/svg"
                viewBox="0 0 44 44"
                width="15"
                height="15"
                stroke="currentColor"
                stroke-width="0.8"
                style="transform: scale(1.5) translateY(1.5px)"
              >
                <path
                  fill="currentColor"
                  d="M35 14.66 29.16 9l-.7.72 5.84 5.66.7-.72ZM9 14.66 14.84 9l.7.72-5.84 5.66-.7-.72ZM22 16v7h-5v1h6v-8h-1Z"
                ></path>
                <path
                  fill="currentColor"
                  fill-rule="evenodd"
                  d="M22 33a11 11 0 1 0 0-22 11 11 0 0 0 0 22Zm0-1a10 10 0 1 0 0-20 10 10 0 0 0 0 20Z"
                ></path>
              </svg>
              <span
                v-if="hasCustomStrategyTabLabel('alert')"
                class="special-tab__label"
                :title="strategyTabLabelMap.alert"
              >
                {{ strategyTabLabelMap.alert }}
              </span>
            </div>
            <template #content>
              <span class="tt-desc">{{ $t('ui.board_strategy.tooltip.unsupported_strategy_type') }}</span>
            </template>
          </FloatingTooltip>
          <div class="active-bar" v-if="strategyName === 'alert'"></div>
        </div>
      </div>
    </div>

    <div class="tab-measure-layer" aria-hidden="true">
      <div
        v-for="strat in defaultStrategiesOrder"
        :key="`strategy-measure-${strat}`"
        :ref="(element) => setStrategyTabMeasureRef(strat, element)"
        class="tab-item tab-item--measure"
      >
        <span class="tab-item__label">{{ strategyTabLabelMap[strat] }}</span>
      </div>
      <div ref="strategyOverflowMeasureRef" class="tab-measure-layer__overflow">
        <div class="tab-more-container">
          <div class="tab-more-btn">
            <svg viewBox="0 0 24 24" width="12" height="12" fill="currentColor">
              <path d="M12 16L6 10H18L12 16Z"></path>
            </svg>
          </div>
        </div>
      </div>
    </div>

    <div
      v-fit-button-text
      class="strategy-form-container"
      :class="{ 'embedded-form': mode === 'EMBEDDED' }"
    >
      <component
        v-if="currentStrategyView"
        :is="currentStrategyView"
        ref="activeStrategyViewRef"
        :mode="mode"
        :slotConfig="slotConfig"
        :planParams="planParams"
        :selectedAccount="selectedAccount"
        :availableAccounts="availableAccounts"
        :isBaseAmountLocked="isBaseAmountLocked"
        :copiedAlert="copiedAlert"
        :copiedTask="shouldForwardCopiedTaskPreset ? copiedTask : null"
        :globalTasks="currentStrategyGlobalTasks"
        :isSubmitting="isSubmitting"
        @submitTask="submitTask"
      />
    </div>
  </div>
</template>

<style scoped>
.strategy-view-content {
  display: flex;
  flex-direction: column;
  width: 100%;
  position: relative;
}

.binance-tabs {
  position: relative;
  padding-left: 0;
  margin-left: 0;
  display: flex;
  align-items: center;
  border-bottom: 1px solid var(--border-color);
  user-select: none;
  min-width: 0;
}
.strategy-main-tabs {
  display: flex;
  align-items: center;
  min-width: 0;
  flex: 1 1 auto;
}
.strategy-trailing-tabs {
  display: flex;
  align-items: center;
  flex: 0 0 auto;
  min-width: 0;
  margin-left: auto;
}
/* [新增] 拖拽时的视觉反馈 */
.tab-item.drag-over {
  border-left: 2px solid var(--accent-gold) !important;
  background-color: rgba(252, 213, 53, 0.1);
}
.switch-btn-container {
  position: absolute;
  left: -8px;
  top: 0;
  bottom: 6px;
  width: 24px;
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 10;
}
.switch-btn {
  position: relative;
  width: 24px;
  height: 24px;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--text-tertiary);
  transition: all 0.2s;
  border-radius: 4px;
}
.switch-btn:hover {
  color: var(--accent-gold);
  background-color: transparent;
}
.first-tab {
  margin-left: 16px;
}
.first-tab.no-indent {
  margin-left: 0;
}
.strategy-form-container {
  padding-inline: var(--order-entry-content-inset, 16px);
}
.embedded-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 0 4px;
  border-bottom: 1px dashed var(--border-color);
  margin-top: -6px;
  margin-bottom: 12px;
  font-size: 13px;
  color: var(--text-primary);
  height: 32px;
}
.exit-config-btn {
  cursor: pointer;
  color: var(--accent-red);
  border: 1px solid var(--accent-red);
  background: transparent;
  font-weight: 600;
  font-size: 12px;
  padding: 2px 8px;
  border-radius: 4px;
  transition: all 0.2s;
  display: flex;
  align-items: center;
}
.exit-config-btn:hover {
  background-color: var(--accent-red);
  color: white;
}
.divider {
  margin: 0 8px;
  color: var(--text-tertiary);
  font-weight: normal;
}
.config-info {
  font-weight: 600;
  display: flex;
  align-items: center;
}
.embedded-form {
  padding-top: 10px;
}
.tab-item {
  padding: 1px 9px 8px 7px;
  margin-right: 0;
  font-size: 14px;
  font-weight: 500;
  color: var(--text-secondary);
  cursor: pointer;
  position: relative;
  transition: color 0.2s;
  display: flex;
  flex-direction: column;
  align-items: center;
  letter-spacing: 0px;
}
.tab-item__label {
  display: block;
  max-width: 106px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.tab-item:last-child {
  margin-left: 0;
}
.tab-item.special-tab {
  margin-left: 2px;
  padding: 1px 4px 8px 4px;
  min-width: 24px;
}
.tab-item.special-tab.special-tab--with-label {
  min-width: 0;
  padding: 1px 8px 8px 6px;
}
.tab-item:hover {
  color: var(--text-primary);
}
.tab-item.active {
  color: var(--text-primary);
}
.tab-item.active svg {
  color: var(--text-primary);
}
.special-tab__content {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}
.special-tab__label {
  display: block;
  max-width: 92px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 13px;
}
.active-bar {
  position: absolute;
  bottom: -1px;
  left: 50%;
  transform: translateX(-50%);
  height: 2px;
  background-color: var(--accent-gold);
  border-radius: 0;
  width: 15px;
}
.active-bar-manual-entry {
  transform: translateX(calc(-50% - 0.5px));
}
.active-bar-manual-exit {
  transform: translateX(calc(-50% + 1px));
}
.tab-item.disabled {
  opacity: 0.4;
  cursor: not-allowed;
}
.dim-info {
  color: var(--text-secondary);
  font-weight: 600;
}
.warn-text {
  color: var(--accent-red) !important;
  font-weight: 600;
}
/* === 新增：下拉菜单样式 === */
.tab-more-container {
  position: relative;
  height: 100%;
  display: flex;
  align-items: center;
  padding: 0 4px;
}
.tab-more-btn {
  cursor: pointer;
  color: var(--text-tertiary);
  padding: 4px;
  transition:
    transform 0.2s,
    color 0.2s;
  display: flex;
  align-items: center;
  margin-left: -12px;
  position: relative; /* 开启相对定位 */
  top: -2px;
}

.tab-more-btn svg {
  width: 16px; /* 原来是12，改大一点 */
  height: 16px;
  transform: rotate(0deg);
  transition: transform 0.2s ease;
}

.tab-more-btn:hover,
.tab-more-container:hover .tab-more-btn {
  color: var(--text-primary);
}
/* 小三角旋转 */
.tab-more-btn.open svg {
  transform: rotate(180deg);
  transition: transform 0.2s ease;
}

.tab-dropdown-menu {
  position: absolute;
  top: 100%;
  right: 0; /* 右对齐于小三角 */
  background-color: var(--bg-header); /* 背景色变淡 */
  border: 1px solid #474d57; /* 边框变淡 */
  border-radius: 4px;
  box-shadow: 0 12px 36px rgba(0, 0, 0, 0.4); /* 立体阴影 */
  z-index: 200;
  min-width: 120px;
  padding: 4px 0;
  margin-top: -2px;
  margin-right: 10px;
}
/* === 新增：隐形桥梁 (解决闪烁问题) === */
.tab-dropdown-menu::before {
  content: '';
  position: absolute;
  /* 向上延伸，盖住那个 2px 的间距 */
  top: -10px;
  left: 0;
  width: 100%;
  height: 10px;
  background: transparent; /* 透明的，用户看不见，但鼠标能感应到 */
}
.dropdown-item {
  padding: 8px 12px;
  font-size: 13px;
  color: var(--text-secondary);
  cursor: pointer;
  display: flex;
  justify-content: space-between;
  align-items: center;
  transition: all 0.2s;
}
.dd-label {
  display: block;
  max-width: 140px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.dropdown-item:hover {
  background-color: var(--bg-segment-active);
  color: var(--text-primary);
}
.dropdown-item.active {
  color: var(--text-primary);
  font-weight: 500;
}
/* 勾选图标 */
.check-icon {
  width: 14px;
  height: 14px;
  color: #ffffff; /* 原来是 var(--accent-gold)，改为白色 */
  flex-shrink: 0;
  margin-left: 8px;
}
/* 动画 */
.fade-fast-enter-active,
.fade-fast-leave-active {
  transition:
    opacity 0.2s,
    transform 0.2s;
}
.fade-fast-enter-from,
.fade-fast-leave-to {
  opacity: 0;
  transform: translateY(-5px);
}

.tab-measure-layer {
  position: absolute;
  left: -9999px;
  top: 0;
  display: flex;
  align-items: center;
  visibility: hidden;
  pointer-events: none;
  white-space: nowrap;
  height: 0;
  overflow: hidden;
}

.tab-item--measure {
  position: static;
}

.tab-item--measure .active-bar {
  display: none;
}

.tab-measure-layer__overflow {
  display: inline-flex;
  align-items: center;
}

.strategy-view-content :deep(.action-btn) {
  height: 40px !important;
}

.strategy-view-content :deep(.action-btn.attached-btn) {
  height: 28px !important;
}
</style>
