<!-- src/components/strategies/StrategySignal.vue -->
<script setup>
import SpotSellAccountHint from '@/components/shared/SpotSellAccountHint.vue'
import GetPositionDataButton from '@/components/strategies/shared/GetPositionDataButton.vue'
import OkxMarginModeButton from '@/components/shared/OkxMarginModeButton.vue'
import { usePageConfigMemory } from '@/composables/user/usePageConfigMemory'
import { tGlobal } from '@/i18n'
import { ref, onMounted, onUnmounted, watch, computed } from 'vue'
import api from '@/services/api/client'
import AmountSlider from '@/components/shared/AmountSlider.vue'
import BaseAmountTemporaryUnlockButton from '@/components/shared/BaseAmountTemporaryUnlockButton.vue'
import RefreshBtn from '@/components/shared/RefreshBtn.vue'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import HyperliquidHip3SymbolBadge from '@/components/shared/HyperliquidHip3SymbolBadge.vue'
import TradePairSymbolInput from '@/components/shared/TradePairSymbolInput.vue'
import NativeLikePicker from '@/components/shared/NativeLikePicker.vue'
import GuardedActionButton from '@/components/shared/GuardedActionButton.vue'
import PredictionMarketIdentifierPicker from '@/components/predictionMarkets/PredictionMarketIdentifierPicker.vue'
import { useLockControl } from '@/composables/shared/useLockControl'
import { useHyperliquidTradePairSubmitBlocked } from '@/composables/hyperliquid/useHyperliquidTradePairSelection'
import { usePredictionMarketPreferences } from '@/composables/user/usePredictionMarketPreferences'
import { POSITION_SCENE_KEYS } from '@/composables/market/runtimeSceneLabels'
import { isPredictionMarketMarketType } from '@/components/strategies/predictionMarket/pmShared'
import CustomSelect from '@/components/shared/CustomSelect.vue' // 
import { syncFuturesActionSideChange } from '@/components/strategies/composables/useFuturesActionSideSync'
import { collectActiveCompositeChildAlertIds } from '@/components/strategies/shared/alertCompositeTaskRefs'
import { isFormalTaskId } from '@/utils/recordId'
import {
  FRONTEND_POLLING_KEYS,
  FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
  getFrontendPollingIntervalMs,
} from '@/composables/app/useFrontendPollingSettings'
import {
  alertSubmitBlockReason,
  isSubmitPositiveInteger,
  resolveFirstSubmitBlockReason,
} from '@/utils/submitValidation'
import {
  flushAllDeferredStorageWrites,
  scheduleDeferredStorageWrite,
} from '@/utils/deferredStorage'
import {
  applyPmIdentifierPreset,
  usePredictionMarketPositionShares,
  usePredictionMarketIdentifierState,
} from '@/components/strategies/predictionMarket/pmShared'

const props = defineProps({
  marketType: String,
  futuresAction: String,
  futuresSide: String,
  spotSide: String,
  symbol: String,
  suggestedSymbol: String,
  quoteCurrency: String,
  orderMode: String,
  amount: [Number, String],
  isSubmitting: Boolean,
  submitBlockedReason: { type: String, default: '' },
  chaseTimeoutBehavior: String,
  chaseInterval: [Number, String],
  mode: { type: String, default: 'STANDALONE' },
  presetParams: { type: Object, default: () => ({}) },
  maxPosition: { type: [Number, String], default: 0 },
  selectedAccount: String,
  showMaxBtn: Boolean,
  isFetchingPos: Boolean,
  lockedFields: { type: Array, default: () => [] }, // 
})

const emit = defineEmits([
  'update:marketType',
  'update:futuresAction',
  'update:futuresSide',
  'update:spotSide',
  'update:symbol',
  'update:quoteCurrency',
  'update:orderMode',
  'update:amount',
  'update:chaseTimeoutBehavior',
  'update:chaseInterval',
  'toggleQuote',
  'handleTabComplete',
  'submitTask',
  'refreshPosition',
  'fillMax',
])
const update = (key, val) => emit(`update:${key}`, val)
const hyperliquidSubmitBlocked = useHyperliquidTradePairSubmitBlocked()
const signalHandleFuturesActionChange = (action) => {
  syncFuturesActionSideChange({
    nextAction: action,
    currentAction: props.futuresAction,
    currentSide: props.futuresSide,
    isActionLocked: isLocked('futuresAction'),
    isSideLocked: isLocked('futuresSide'),
    update,
  })
}

const signalExecutionOptions = [
  { value: 'CHASE', label: tGlobal('strategy.strategy_signal.label.follow_up_order_1s') },
  { value: 'MARKET', label: tGlobal('strategy.strategy_signal.label.market_order') },
]

// 通用锁定控制
const { isLocked, lockClass } = useLockControl(props)
const { predictionMarketEnabled } = usePredictionMarketPreferences()
const isPredictionMarket = computed(() => isPredictionMarketMarketType(props.marketType))
const effectiveHyperliquidSubmitBlocked = computed(
  () => !isPredictionMarket.value && hyperliquidSubmitBlocked.value,
)
const isOrderModeLocked = computed(() => !isPredictionMarket.value && isLocked('orderMode'))
const shouldLockOrderModeByMode = computed(() => props.mode === 'EMBEDDED' && !isPredictionMarket.value)
const pmForm = ref({
  eventIdentifier: '',
  identifierMode: 'URL',
  outcomeSide: '',
})
const {
  parsedTitle: pmParsedTitle,
  selectedOption: pmSelectedOption,
  pickerResetKey: pmIdentifierPickerResetKey,
  executionTokenId: pmExecutionTokenId,
  outcomeLabels: pmOutcomeLabels,
  handleIdentifierParsed: handlePmIdentifierParsed,
  handleIdentifierSelected: handlePmIdentifierSelected,
  handleIdentifierCleared: handlePmIdentifierCleared,
} = usePredictionMarketIdentifierState()
const pmIdentifierHeadingText = computed(
  () => pmParsedTitle.value || tGlobal('ui.app.text.prediction_markets_identifier_label'),
)
const pmIdentifierPlaceholder = computed(() =>
  tGlobal('ui.app.text.prediction_markets_identifier_placeholder_url_or_token_id'),
)
const {
  positionSharesValue: pmPositionSharesValue,
  positionSharesText: pmPositionSharesText,
  positionLoading: pmPositionLoading,
  loadPositionShares: loadPmPositionShares,
  resetPositionShares: resetPmPositionShares,
} = usePredictionMarketPositionShares({
  selectedAccountRef: computed(() => props.selectedAccount),
  tokenIdRef: pmExecutionTokenId,
  enabledRef: isPredictionMarket,
  debugLabel: 'PM-SIGNAL',
})
const showPmSignalAmountTools = computed(
  () =>
    isPredictionMarket.value &&
    String(props.futuresSide || '').trim().toUpperCase() === 'SELL' &&
    String(props.orderMode || '').trim().toUpperCase() === 'BY_BASE',
)
const signalShowMaxButton = computed(() =>
  isPredictionMarket.value ? showPmSignalAmountTools.value : props.showMaxBtn,
)
const signalFillPmMaxShares = () => {
  if (!showPmSignalAmountTools.value) return
  update('amount', pmPositionSharesText.value)
}
const signalAmountPlaceholder = computed(() => {
  if (isPredictionMarket.value) {
    if (showPmSignalAmountTools.value) {
      if (pmPositionLoading.value && pmExecutionTokenId.value) return '...'
      if (pmExecutionTokenId.value) return pmPositionSharesText.value
    }
    return props.orderMode === 'BY_BASE'
      ? tGlobal('ui.app.text.prediction_markets_amount_shares_placeholder')
      : tGlobal('ui.app.text.prediction_markets_amount_placeholder')
  }
  if (props.isFetchingPos && (!props.maxPosition || props.maxPosition == 0)) return '...'
  if (props.showMaxBtn) return props.maxPosition
  return '0.00'
})
const signalSliderMax = computed(() =>
  isPredictionMarket.value ? pmPositionSharesValue.value : parseFloat(props.maxPosition) || 0,
)

const syncPmSignalLockedValues = () => {
  if (!isPredictionMarket.value) return
  if (props.chaseTimeoutBehavior !== 'MARKET') update('chaseTimeoutBehavior', 'MARKET')
}

const SIGNAL_TRIGGER_LIMIT_STORAGE_KEY = 'signal_trigger_limit'
const SIGNAL_CUSTOM_COUNT_STORAGE_KEY = 'signal_custom_count'
const SIGNAL_INITIAL_PAUSE_STORAGE_KEY = 'signal_initial_pause'

const signalNormalizeTriggerLimitMode = (raw) => {
  const normalized = String(raw || '').trim().toUpperCase()
  if (normalized === 'EVERY' || normalized === 'NUM') return normalized
  return 'ONCE'
}
const signalNormalizeBoolean = (raw, fallback = false) => {
  if (raw === true || raw === false) return raw
  if (raw === undefined || raw === null || raw === '') return fallback
  const normalized = String(raw).trim().toLowerCase()
  if (normalized === 'true') return true
  if (normalized === 'false') return false
  return fallback
}
const signalReadStoredTriggerLimitMode = () => {
  const saved = typeof localStorage !== 'undefined' ? localStorage.getItem(SIGNAL_TRIGGER_LIMIT_STORAGE_KEY) : ''
  return signalNormalizeTriggerLimitMode(saved)
}
const signalReadStoredCustomCount = () => {
  const saved = typeof localStorage !== 'undefined' ? localStorage.getItem(SIGNAL_CUSTOM_COUNT_STORAGE_KEY) : ''
  return String(saved || '').trim() || '1'
}
const signalReadStoredInitialPause = () => {
  const saved = typeof localStorage !== 'undefined' ? localStorage.getItem(SIGNAL_INITIAL_PAUSE_STORAGE_KEY) : ''
  return signalNormalizeBoolean(saved, false)
}

// === 自动填充 ===
watch(
  () => props.presetParams,
  (newVal) => {
    applyPmIdentifierPreset({
      presetParams: newVal,
      formRef: pmForm,
      selectedOptionRef: pmSelectedOption,
      parsedTitleRef: pmParsedTitle,
    })
  },
  { immediate: true, deep: true, flush: 'post' },
)

const targetTaskId = ref('')
const runningAlerts = ref([])
const triggerLimitMode = ref(signalReadStoredTriggerLimitMode())
const maxTriggerCount = ref(signalReadStoredCustomCount())
const initialPause = ref(signalReadStoredInitialPause())
let pollTimer = null

const signalStopAlertsPolling = () => {
  if (!pollTimer) return
  clearInterval(pollTimer)
  pollTimer = null
}

const signalStartAlertsPolling = () => {
  signalStopAlertsPolling()
  signalFetchRunningAlerts()
  pollTimer = setInterval(
    signalFetchRunningAlerts,
    getFrontendPollingIntervalMs(FRONTEND_POLLING_KEYS.AVAILABLE_LIST_OBJECTS),
  )
}

const handleFrontendPollingSettingsUpdated = () => {
  signalStartAlertsPolling()
}

// === 增强：刷新持仓 ===
const signalHandleRefreshPosition = () => {
  if (isPredictionMarket.value) {
    void loadPmPositionShares({
      refresh: true,
      scene: POSITION_SCENE_KEYS.TRADING_PANEL_MANUAL_REFRESH,
    })
    return
  }
  emit('refreshPosition')
}

const signalHandleTabPress = () => {
  emit('handleTabComplete')
}

// === 滑块逻辑 ===
const signalSliderPercentage = ref(0)
const signalHandleSliderChange = (pct) => {
  if (isLocked('amount')) return
  signalSliderPercentage.value = pct
  const maxVal = parseFloat(signalSliderMax.value) || 0
  if (maxVal <= 0) return

  const target = maxVal * (pct / 100)
  let valStr = target.toFixed(6).replace(/\.?0+$/, '')
  update('amount', valStr)
}
watch(
  () => props.amount,
  (newVal) => {
    const maxVal = parseFloat(signalSliderMax.value) || 0
    if (maxVal <= 0) {
      signalSliderPercentage.value = 0
      return
    }
    const amt = parseFloat(newVal) || 0
    let pct = (amt / maxVal) * 100
    pct = Math.max(0, Math.min(100, pct))
    if (Math.abs(pct - signalSliderPercentage.value) > 0.1) signalSliderPercentage.value = pct
  },
)

const showSignalAmountSlider = computed(() => {
  if (isPredictionMarket.value) return showPmSignalAmountTools.value
  if (props.orderMode !== 'BY_BASE') return false
  if (props.marketType === 'FUTURES') return props.futuresAction === 'CLOSE'
  if (props.marketType === 'SPOT') return props.spotSide === 'SELL'
  return false
})

watch(
  () => [predictionMarketEnabled.value, props.marketType],
  ([enabled, marketType]) => {
    if (enabled) return
    if (String(marketType || '').trim().toUpperCase() !== 'PM') return
    update('marketType', 'FUTURES')
  },
  { immediate: true },
)

watch(
  () => [
    isPredictionMarket.value,
    props.orderMode,
    props.chaseTimeoutBehavior,
    props.futuresSide,
    pmExecutionTokenId.value,
  ],
  () => {
    syncPmSignalLockedValues()
    if (!isPredictionMarket.value) {
      resetPmPositionShares()
      return
    }
    void loadPmPositionShares()
  },
  { immediate: true },
)

const signalFetchRunningAlerts = async () => {
  try {
    const res = await api.get('/tasks')
    const tasks = res.data || {}
    const list = []
    const activeCompositeChildAlertIds = collectActiveCompositeChildAlertIds(tasks)

    for (const tid in tasks) {
      const t = tasks[tid]
      if (!isFormalTaskId(tid)) continue
      if (activeCompositeChildAlertIds.has(String(tid || '').trim())) continue
      if (t.strategy_name === 'alert' && ['RUNNING', 'PAUSED'].includes(t.status)) {
        const alertId = String(tid || '').trim()
        list.push({ id: tid, label: `ID: ${alertId || '--'}` })
      }
    }
    runningAlerts.value = list
  } catch {
    runningAlerts.value = []
  }
}

const signalHandleLimitModeClick = () => {
  if (isLocked('triggerLimitMode')) return
  const current = triggerLimitMode.value
  let next = 'ONCE'
  //  移除切换时的确认弹窗，改为提交时确认
  if (current === 'ONCE') {
    next = 'EVERY'
  } else if (current === 'EVERY') {
    next = 'NUM'
  } else {
    next = 'ONCE'
  }
  triggerLimitMode.value = next
  //  持久化保存
  scheduleDeferredStorageWrite(SIGNAL_TRIGGER_LIMIT_STORAGE_KEY, next)
}

const signalGetLimitButtonText = () => {
  if (triggerLimitMode.value === 'ONCE') return tGlobal('strategy.strategy_signal.button.single_trigger')
  if (triggerLimitMode.value === 'EVERY') return tGlobal('strategy.strategy_signal.button.every_trigger')
  return tGlobal('strategy.strategy_signal.button.prescribed_number_times')
}

const signalSubmitBlockedReason = computed(() =>
  resolveFirstSubmitBlockReason([
    {
      valid: !props.submitBlockedReason,
      reason: props.submitBlockedReason,
    },
    {
      valid: Boolean(String(targetTaskId.value || '').trim()),
      reason: tGlobal('strategy.strategy_signal.dialog.select_associated_alert_task'),
    },
    {
      when: triggerLimitMode.value === 'NUM',
      valid: isSubmitPositiveInteger(signalUserCustomCount.value),
      reason: tGlobal('strategy.strategy_signal.dialog.max_trigger_count_required'),
    },
  ]),
)

const signalSubmitDisabled = computed(
  () =>
    Boolean(signalSubmitBlockedReason.value) ||
    props.isSubmitting ||
    effectiveHyperliquidSubmitBlocked.value,
)

const signalHandleSubmit = () => {
  if (alertSubmitBlockReason(signalSubmitBlockedReason.value)) return

  if (!targetTaskId.value) return alert(tGlobal('strategy.strategy_signal.dialog.select_associated_alert_task'))

  //  如果还是 'EVERY' 模式，提交时强制弹窗 (绕过全局确认)
  // 这样做更安全，确保用户在点击最终按钮那一刻知道自己在做什么
  if (triggerLimitMode.value === 'EVERY') {
    const msg =
      tGlobal('strategy.strategy_signal.dialog.high_risk_mode_warning') +
      tGlobal('strategy.strategy_signal.text.currently_select_trigger_mode') +
      tGlobal('strategy.strategy_signal.text.means_time_alert_calls_police_system_automatically_place_order_until_account_runs_out_money') +
      tGlobal('strategy.strategy_signal.text.make_sure_intention_taken_control_risks') +
      tGlobal('strategy.strategy_signal.text.click_ok_continue_submitting_click_cancel_abort')

    if (!confirm(msg)) return
  }

  emit('submitTask')
}

const signalToggleInitialPause = () => {
  if (isLocked('initialPause')) return
  initialPause.value = !initialPause.value
}
//  用于存储用户输入的自定义次数
const signalUserCustomCount = ref('')

//  恢复持久化配置
onMounted(() => {
  signalStartAlertsPolling()
  if (typeof window !== 'undefined') {
    window.addEventListener(
      FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
      handleFrontendPollingSettingsUpdated,
    )
  }

  // 恢复模式
  const savedLimit = localStorage.getItem(SIGNAL_TRIGGER_LIMIT_STORAGE_KEY)
  if (savedLimit && ['ONCE', 'EVERY', 'NUM'].includes(savedLimit)) {
    triggerLimitMode.value = savedLimit
  }

  // 恢复自定义数字
  const savedCount = localStorage.getItem(SIGNAL_CUSTOM_COUNT_STORAGE_KEY)
  if (savedCount) signalUserCustomCount.value = savedCount

  // 初始化一次 maxTriggerCount
  signalSyncMaxTriggerCount()
})

//  同步逻辑：根据模式决定 maxTriggerCount (传给后端的真实值)
const signalSyncMaxTriggerCount = () => {
  if (triggerLimitMode.value === 'ONCE') {
    maxTriggerCount.value = '1'
  } else if (triggerLimitMode.value === 'EVERY') {
    maxTriggerCount.value = '999999' // 只是给后端一个足够大的数
  } else {
    maxTriggerCount.value = signalUserCustomCount.value
  }
}

// 监听模式变化，触发同步
watch(triggerLimitMode, signalSyncMaxTriggerCount)

//  输入逻辑
const signalHandleCountInput = (e) => {
  const raw = String(e.target.value ?? '')
  const digitsOnly = raw.replace(/[^\d]/g, '')
  const val = digitsOnly === '' ? '' : String(Math.max(0, parseInt(digitsOnly, 10) || 0))
  e.target.value = val
  signalUserCustomCount.value = val
  maxTriggerCount.value = val
  scheduleDeferredStorageWrite(SIGNAL_CUSTOM_COUNT_STORAGE_KEY, val)
}

//  显示逻辑
const displayTriggerCount = computed(() => {
  if (triggerLimitMode.value === 'ONCE') return '1'
  if (triggerLimitMode.value === 'EVERY') return '∞'
  return signalUserCustomCount.value // NUM 模式显示用户存储的值
})

const signalButtonClass = computed(() => {
  if (props.marketType === 'SPOT') {
    return props.spotSide === 'SELL' ? 'btn-red' : ''
  }
  return props.futuresSide === 'SELL' ? 'btn-red' : ''
})

const signalResetToDefault = () => {
  //  响应用户需求：下单后不重置模式和次数
  // triggerLimitMode.value = 'ONCE'
  // maxTriggerCount.value = '1'
  initialPause.value = false
  if (typeof localStorage !== 'undefined') {
    localStorage.removeItem(SIGNAL_INITIAL_PAUSE_STORAGE_KEY)
  }
}

defineExpose({
  targetTaskId,
  triggerLimitMode,
  maxTriggerCount,
  initialPause,
  signalResetToDefault,
  pmForm,
  pmExecutionTokenId,
  pmSelectedOption,
})

onUnmounted(() => {
  flushAllDeferredStorageWrites()
  if (typeof window !== 'undefined') {
    window.removeEventListener(
      FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
      handleFrontendPollingSettingsUpdated,
    )
  }
  signalStopAlertsPolling()
})

usePageConfigMemory('strategy:signal', {
  'signal.targetTaskId': targetTaskId,
  'signal.triggerLimitMode': triggerLimitMode,
  'signal.maxTriggerCount': maxTriggerCount,
  'signal.initialPause': initialPause,
}, { enabled: () => props.mode !== 'EMBEDDED' })
</script>

<template>
  <div class="strategy-wrapper prediction-market-strategy">
    <!-- 新增：右上角说明图标 -->
    <div class="abs-help-container">
      <InfoIcon :title="$t('strategy.strategy_signal.tooltip.signal_description')" align="right" width="360px">
        <div class="tt-desc">
          <b>{{ $t('strategy.strategy_signal.text.core_logic') }}</b>{{ $t('strategy.strategy_signal.text.listen_configured_alert_alarm_task_automatically_execute_preset_trading_operation_alarm_triggered') }}
        </div>

        <div class="tt-divider-small"></div>

        <div class="tt-item">
          <b>{{ $t('strategy.strategy_signal.text.trigger_number_control') }}</b>
          <br />• <b>{{ $t('strategy.strategy_signal.text.single_trigger') }}</b>{{ $t('strategy.strategy_signal.text.automatically_stops_signal_triggered_once_default_safest') }} <br />•
          <b>{{ $t('strategy.strategy_signal.text.every_trigger') }}</b>{{ $t('strategy.strategy_signal.text.execute_transactions_time_signal_triggered_high_risk_need_ensure_sufficient_funds') }} <br />•
          <b>{{ $t('strategy.strategy_signal.text.specified_number_times') }}</b>{{ $t('strategy.strategy_signal.text.set_maximum_number_triggers_automatically_stop_reached') }}
          <br />• {{ $t('strategy.strategy_signal.text.insufficient_funds_skip_consumes_trigger') }}
        </div>
      </InfoIcon>
    </div>

    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <label>{{ $t('strategy.strategy_signal.text.market_type') }}</label>
        <div class="segmented-control market-type-control" :class="lockClass('marketType')">
          <input autocomplete="off"
            type="radio"
            id="sig_fut"
            value="FUTURES"
            :checked="marketType === 'FUTURES'"
            @change="update('marketType', 'FUTURES')"
            :disabled="isLocked('marketType')"
          /><label for="sig_fut">{{ $t('strategy.strategy_signal.text.futures') }}</label>
          <input autocomplete="off"
            type="radio"
            id="sig_spot"
            value="SPOT"
            :checked="marketType === 'SPOT'"
            @change="update('marketType', 'SPOT')"
            :disabled="isLocked('marketType')"
          /><label for="sig_spot">{{ $t('strategy.strategy_signal.text.spot_goods') }}</label>
          <template v-if="predictionMarketEnabled">
            <input autocomplete="off"
              type="radio"
              id="sig_pm"
              value="PM"
              :checked="marketType === 'PM'"
              @change="update('marketType', 'PM')"
              :disabled="isLocked('marketType')"
            /><label for="sig_pm">{{ $t('ui.app.text.sidebar_prediction_markets') }}</label>
          </template>
        </div>
      </div>
      <div class="form-item-group">
        <div class="label-row">
          <label>{{ $t('strategy.strategy_signal.text.associated_signal_sources_alert') }}</label>
        </div>
        <div :class="lockClass('targetTaskId')">
          <NativeLikePicker
            v-model="targetTaskId"
            :options="runningAlerts"
            :placeholder="$t('strategy.strategy_signal.text.select_running_paused')"
            @before-open="signalFetchRunningAlerts"
          />
        </div>
      </div>
    </div>

    <div
      v-if="marketType === 'FUTURES' || isPredictionMarket"
      class="form-row order-entry-aligned-row"
      :class="{ 'signal-pm-direction-row': isPredictionMarket }"
    >
      <div class="form-item-group">
        <template v-if="isPredictionMarket">
          <label>{{ $t('ui.app.text.prediction_markets_direction_label') }}</label>
          <div class="segmented-control pm-full-width-segmented" :class="lockClass('futuresSide')">
            <input autocomplete="off"
              type="radio"
              id="sig_pm_buy"
              value="BUY"
              :checked="futuresSide === 'BUY'"
              @change="update('futuresSide', 'BUY')"
              :disabled="isLocked('futuresSide')"
            /><label for="sig_pm_buy" :class="futuresSide">{{ $t('ui.app.text.prediction_markets_side_buy') }}</label>
            <input autocomplete="off"
              type="radio"
              id="sig_pm_sell"
              value="SELL"
              :checked="futuresSide === 'SELL'"
              @change="update('futuresSide', 'SELL')"
              :disabled="isLocked('futuresSide')"
            /><label for="sig_pm_sell" :class="futuresSide">{{ $t('ui.app.text.prediction_markets_side_sell') }}</label>
          </div>
        </template>
        <template v-else-if="marketType === 'FUTURES'">
          <label>{{ $t('strategy.strategy_signal.text.position') }}</label>
          <div
            class="segmented-control"
            :class="lockClass('futuresAction')"
          >
            <input autocomplete="off"
              type="radio"
              id="sig_open"
              value="OPEN"
              :checked="futuresAction === 'OPEN'"
              @change="signalHandleFuturesActionChange('OPEN')"
              :disabled="isLocked('futuresAction')"
            /><label for="sig_open">{{ $t('strategy.strategy_signal.text.open_a_position') }}</label>
            <input autocomplete="off"
              type="radio"
              id="sig_close"
              value="CLOSE"
              :checked="futuresAction === 'CLOSE'"
              @change="signalHandleFuturesActionChange('CLOSE')"
              :disabled="isLocked('futuresAction')"
            /><label for="sig_close">{{ $t('strategy.strategy_signal.text.close_position') }}</label>
          </div>
        </template>
      </div>
      <div v-if="!isPredictionMarket" class="form-item-group">
        <label>{{ $t('strategy.strategy_signal.text.execution_method') }}</label>
        <div class="custom-select-wrapper" :class="lockClass('chaseTimeoutBehavior')">
          <CustomSelect
            :modelValue="chaseTimeoutBehavior"
            @update:modelValue="(val) => update('chaseTimeoutBehavior', val)"
            :options="signalExecutionOptions"
            storage-key="signal_default_exec_type"
            :disabled="isLocked('chaseTimeoutBehavior')"
          />
        </div>
      </div>
      <div v-else class="form-item-group">
        <label>{{ $t('strategy.strategy_signal.text.execution_method') }}</label>
        <div class="custom-select-wrapper disabled-mode" :class="lockClass('chaseTimeoutBehavior')">
          <CustomSelect
            modelValue="MARKET"
            :options="[{ value: 'MARKET', label: $t('strategy.strategy_signal.label.market_order') }]"
            storage-key=""
            disabled
          />
        </div>
      </div>
    </div>

    <div
      class="form-row order-entry-aligned-row"
      :class="{ 'signal-pm-order-mode-row': isPredictionMarket }"
    >
      <div v-if="marketType === 'FUTURES' || isPredictionMarket" class="form-item-group">
        <label>{{
          isPredictionMarket
            ? $t('ui.app.text.prediction_markets_outcome_label')
            : $t('strategy.strategy_signal.text.direction')
        }}</label>
        <div v-if="!isPredictionMarket" class="segmented-control" :class="lockClass('futuresSide')">
          <input autocomplete="off"
            type="radio"
            id="sig_fBuy"
            value="BUY"
            :checked="futuresSide === 'BUY'"
            @change="update('futuresSide', 'BUY')"
            :disabled="isLocked('futuresSide')"
          /><label for="sig_fBuy" :class="futuresSide">
            <span class="order-entry-side-text is-stacked">{{
              futuresAction === 'OPEN'
                ? $t('strategy.strategy_signal.text.open_long')
                : $t('strategy.strategy_signal.text.empty')
            }}</span>
          </label>
          <input autocomplete="off"
            type="radio"
            id="sig_fSell"
            value="SELL"
            :checked="futuresSide === 'SELL'"
            @change="update('futuresSide', 'SELL')"
            :disabled="isLocked('futuresSide')"
          /><label for="sig_fSell" :class="futuresSide">
            <span class="order-entry-side-text is-stacked">{{
              futuresAction === 'OPEN'
                ? $t('strategy.strategy_signal.text.open_short')
                : $t('strategy.strategy_signal.text.pinduo')
            }}</span>
          </label>
        </div>
        <div v-else class="segmented-control pm-outcome-control pm-full-width-segmented disabled-mode">
          <input autocomplete="off" type="radio" id="sigPmOutcomeYes" value="YES" :checked="pmForm.outcomeSide === 'YES'" disabled />
          <label for="sigPmOutcomeYes">{{ pmOutcomeLabels.left }}</label>
          <input autocomplete="off" type="radio" id="sigPmOutcomeNo" value="NO" :checked="pmForm.outcomeSide === 'NO'" disabled />
          <label for="sigPmOutcomeNo">{{ pmOutcomeLabels.right }}</label>
        </div>
      </div>
      <div v-else class="form-item-group">
        <div class="signal-spot-row-two-left order-entry-aligned-fields">
          <div class="signal-spot-row-two-left__item order-entry-field">
            <label>{{ $t('strategy.strategy_limit.text.spot_direction') }}</label>
            <div class="segmented-control" :class="lockClass('spotSide')">
              <input autocomplete="off"
                type="radio"
                id="sig_buy"
                value="BUY"
                :checked="spotSide === 'BUY'"
                @change="update('spotSide', 'BUY')"
                :disabled="isLocked('spotSide')"
              /><label for="sig_buy" :class="spotSide">{{ $t('strategy.strategy_signal.text.buy') }}</label>
              <input autocomplete="off"
                type="radio"
                id="sig_sell"
                value="SELL"
                :checked="spotSide === 'SELL'"
                @change="update('spotSide', 'SELL')"
                :disabled="isLocked('spotSide')"
              /><label for="sig_sell" :class="spotSide">{{ $t('strategy.strategy_signal.text.sell') }}</label>
            </div>
          </div>
          <div class="signal-spot-row-two-left__item order-entry-field">
            <label>{{ $t('strategy.strategy_signal.text.execution_method') }}</label>
            <div class="custom-select-wrapper" :class="lockClass('chaseTimeoutBehavior')">
              <CustomSelect
                :modelValue="chaseTimeoutBehavior"
                @update:modelValue="(val) => update('chaseTimeoutBehavior', val)"
                :options="signalExecutionOptions"
                storage-key="signal_default_exec_type"
                :disabled="isLocked('chaseTimeoutBehavior')"
              />
            </div>
          </div>
        </div>
      </div>
      <div class="form-item-group">
        <div class="order-mode-label-row" :class="{ 'signal-pm-order-mode-label-row': isPredictionMarket }">
          <label>{{ $t('strategy.strategy_signal.text.order_mode') }}</label>
          <BaseAmountTemporaryUnlockButton
            :show="!isPredictionMarket && orderMode === 'BY_BASE' && (marketType === 'FUTURES' ? futuresAction !== 'CLOSE' : spotSide === 'BUY')"
          />
        </div>
        <div
          class="segmented-control"
          :class="[{ 'disabled-mode': shouldLockOrderModeByMode || isOrderModeLocked }]"
        >
          <input autocomplete="off"
            type="radio"
            id="sig_om_quote"
            value="BY_QUOTE"
            :checked="orderMode === 'BY_QUOTE'"
            @change="update('orderMode', 'BY_QUOTE')"
            :disabled="shouldLockOrderModeByMode || isOrderModeLocked"
          /><label for="sig_om_quote">{{ $t('strategy.strategy_signal.text.by_amount_u') }}</label>
          <input autocomplete="off"
            type="radio"
            id="sig_om_base"
            value="BY_BASE"
            :checked="orderMode === 'BY_BASE'"
            @change="update('orderMode', 'BY_BASE')"
            :disabled="shouldLockOrderModeByMode || isOrderModeLocked"
          /><label for="sig_om_base">{{
            isPredictionMarket
              ? $t('ui.app.text.prediction_markets_order_mode_by_shares')
              : $t('strategy.strategy_signal.text.by_currency_amount')
          }}</label>
        </div>
      </div>
    </div>

    <div class="form-row order-entry-aligned-row">
      <div class="form-item-group">
        <!-- 交易对 + 刷新按钮 -->
        <div v-if="!isPredictionMarket" class="label-row">
          <label>{{ $t('strategy.strategy_signal.text.trading_pair') }}</label>
          <!-- 【使用 RefreshBtn】 -->
          <RefreshBtn @click="signalHandleRefreshPosition" :title="$t('strategy.strategy_signal.tooltip.refresh_positions')" />
        </div>
        <div v-else class="order-entry-picker-wrapper">
          <PredictionMarketIdentifierPicker class="order-entry-aligned-picker"
            :key="pmIdentifierPickerResetKey"
            v-model="pmForm.eventIdentifier"
            :heading-text="pmIdentifierHeadingText"
            :placeholder="pmIdentifierPlaceholder"
            :selected-account="selectedAccount"
            @parsed="handlePmIdentifierParsed($event, pmForm)"
            @selected="handlePmIdentifierSelected($event, pmForm)"
            @cleared="handlePmIdentifierCleared(pmForm)"
            @parse-error="(message) => alert(String(message || ''))"
          >
            <template #label-actions>
              <RefreshBtn
                inline
                :loading="pmPositionLoading"
                @click="signalHandleRefreshPosition"
                :title="$t('strategy.strategy_limit.tooltip.refresh_position_price')"
              />
              <InfoIcon width="264px" align="right">
                <div class="tt-desc" style="white-space: pre-line;">
                  {{ $t('ui.app.text.prediction_markets_identifier_hint_v2') }}
                </div>
              </InfoIcon>
            </template>
          </PredictionMarketIdentifierPicker>
        </div>
        <TradePairSymbolInput
          v-if="!isPredictionMarket"
          :class="lockClass('symbol')"
          :symbol="symbol"
          :suggested-symbol="suggestedSymbol"
          :quote-currency="quoteCurrency"
          :separator="marketType === 'SPOT' ? '/' : '-'"
          :disabled="isLocked('symbol')"
          @update:symbol="update('symbol', $event)"
          @update:quoteCurrency="update('quoteCurrency', $event)"
          @tab-complete="signalHandleTabPress"
          @toggle-quote="emit('toggleQuote')"
        />
      </div>
      <div class="form-item-group">
        <div class="label-row">
          <label>{{
            isPredictionMarket
              ? orderMode === 'BY_QUOTE'
                ? $t('strategy.strategy_signal.text.amount_order_placed_time_triggered_u')
                : $t('ui.app.text.prediction_markets_per_trigger_amount_shares_label')
              : orderMode === 'BY_QUOTE'
                ? $t('strategy.strategy_signal.text.amount_order_placed_time_triggered_u')
                : $t('strategy.strategy_signal.text.number_orders_placed_time_triggered')
          }}</label>
          <SpotSellAccountHint :exchange-id="selectedAccount" :market-type="marketType" :side="spotSide" :order-mode="orderMode" />
        </div>
        <div class="input-wrapper" :class="[{ 'suffix-input': signalShowMaxButton }, lockClass('amount')]">
          <OkxMarginModeButton />
          <input autocomplete="off"
            v-number-input
            min="0"
            type="number"
            :value="amount"
            @input="update('amount', $event.target.value)"
            :placeholder="signalAmountPlaceholder"
            class="no-border"
            :disabled="isLocked('amount')"
            :style="mode === 'EMBEDDED' ? 'color: var(--accent-gold); font-weight: bold;' : ''"
          />
          <span
            v-if="signalShowMaxButton && !isLocked('amount')"
            class="max-btn"
            @click="isPredictionMarket ? signalFillPmMaxShares() : emit('fillMax')"
            >MAX</span
          >
          <GetPositionDataButton
            v-if="mode !== 'EMBEDDED' && !isPredictionMarket && showSignalAmountSlider && !isLocked('amount')"
            :account-id="selectedAccount"
            :market-type="marketType"
          />
        </div>
      </div>
    </div>

    <div class="form-row order-entry-aligned-row">
      <!-- 左侧 -->
      <div class="form-item-group">
        <label>{{ $t('strategy.strategy_signal.text.maximum_number_triggers') }}</label>
        <div class="split-inputs-row">
          <button
            class="toggle-button flex-1"
            @click="signalHandleLimitModeClick"
            :class="lockClass('triggerLimitMode')"
            :disabled="isLocked('triggerLimitMode')"
          >
            {{ signalGetLimitButtonText() }}
          </button>
          <div
            class="input-wrapper suffix-input flex-2"
            :class="[{ disabled: triggerLimitMode !== 'NUM' }, lockClass('maxTriggerCount')]"
          >
            <input autocomplete="off"
              type="text"
              :value="displayTriggerCount"
              @input="signalHandleCountInput"
              class="no-border"
              :disabled="triggerLimitMode !== 'NUM' || isLocked('maxTriggerCount')"
              :placeholder="triggerLimitMode === 'NUM' ? $t('strategy.strategy_signal.text.enter_number_times') : ''"
              style="text-align: center"
            /><span class="suffix" v-if="triggerLimitMode === 'NUM'">{{ $t('strategy.strategy_signal.text.second_rate') }}</span
            ><span class="suffix" v-else></span>
          </div>
        </div>
      </div>

      <!-- 右侧：动态 -->
      <div class="form-item-group">
        <div class="top-row-dynamic">
          <template v-if="showSignalAmountSlider">
            <div class="slider-row-full">
              <AmountSlider
                v-if="!isLocked('amount')"
                :modelValue="signalSliderPercentage"
                @update:modelValue="signalHandleSliderChange"
              />
            </div>
          </template>
          <template v-else>
            <label class="sub-label">{{ $t('strategy.strategy_signal.text.start_mode') }}</label>
          </template>
        </div>
        <div class="split-inputs-row">
          <div class="sub-item-col flex-2">
            <button
              class="smart-btn smart-btn-unified"
              :class="[{ active: initialPause }, lockClass('initialPause')]"
              @click="signalToggleInitialPause"
              :disabled="isLocked('initialPause')"
              :title="$t('strategy.strategy_signal.tooltip.selected_default_state_paused_placing_order')"
            >
              {{ $t('strategy.strategy_signal.text.initial_pause') }}
            </button>
          </div>
          <div class="sub-item-col flex-3">
            <GuardedActionButton
              :button-class="['action-btn', signalButtonClass]"
              :disabled="signalSubmitDisabled"
              :disabled-reason="signalSubmitBlockedReason"
              @click="signalHandleSubmit"
            >
              {{
                effectiveHyperliquidSubmitBlocked
                  ? $t('ui.app.text.hyperliquid_trade_pair_confirm_first')
                  : mode === 'EMBEDDED'
                    ? $t('strategy.strategy_signal.text.confirm_configuration')
                    : isSubmitting
                      ? '...'
                      : $t('strategy.strategy_signal.text.start_signal_order')
              }}
            </GuardedActionButton>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped src="@/components/strategies/predictionMarket/pm-strategy.css"></style>
<style scoped>
/* 绝对定位容器：固定在右上角 */

/* 补充样式 */
.max-btn {
  font-size: 11px;
  color: var(--accent-gold);
  cursor: pointer;
  font-weight: bold;
  margin-left: 8px;
  user-select: none;
}
.max-btn:hover {
  filter: brightness(1.2);
}

/* 同 StrategyFlip 的样式，保持一致 */
.top-row-dynamic {
  width: 100%;
  height: 20px;
  margin-bottom: 2px;
  display: flex;
  align-items: center;
}
.slider-row-full {
  width: 100%;
  height: 100%;
  display: flex;
  align-items: center;
  padding: 0;
}
.sub-item-col {
  display: flex;
  flex-direction: column;
  min-width: 0;
  height: 40px;
}
.sub-label {
  font-size: 14px;
  color: var(--text-secondary);
  font-weight: 500;
  margin-bottom: 0;
  white-space: nowrap;
  display: block;
}
.strategy-wrapper {
  display: flex;
  flex-direction: column;
  gap: 0px;
  position: relative; /* 新增：确保绝对定位子元素相对于此容器 */
}
.form-row {
  display: flex;
  gap: 20px;
  align-items: flex-end;
  margin-bottom: 16px;
}
.form-item-group {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  position: relative;
} /* 加 relative 给 refresh-btn 定位 */
.form-item-group label {
  font-size: 12px;
  color: var(--text-secondary);
  font-weight: 500;
  margin-bottom: 6px;
}
.label-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 4px;
  position: relative;
  height: 17px;
} /* 确保高度 */
.refresh-btn {
  cursor: pointer;
  color: var(--text-secondary);
  font-size: 16px;
  font-weight: bold;
  position: absolute;
  right: 0;
  top: 0;
  height: 100%;
  display: flex;
  align-items: center;
  transition: transform 0.3s;
}
.refresh-btn:hover {
  color: var(--accent-gold);
}
.refresh-btn:active {
  transform: rotate(180deg);
}
.split-inputs-row {
  display: flex;
  gap: 8px;
  width: 100%;
}
.flex-1 {
  flex: 1;
}
.flex-2 {
  flex: 2;
}
.flex-3 {
  flex: 3;
}
.toggle-button,
.action-btn,
.input-wrapper {
  height: 40px;
  box-sizing: border-box;
}
.toggle-button {
  border: 1px solid var(--border-color);
  background: var(--bg-input);
  color: var(--text-primary);
  border-radius: 4px;
  cursor: pointer;
  font-size: 12px;
  font-weight: 500;
  transition: all 0.2s;
}
.toggle-button:hover {
  border-color: var(--accent-gold);
  color: var(--accent-gold);
}
.input-wrapper.disabled {
  background-color: var(--bg-segment);
  cursor: not-allowed;
}
.input-wrapper.disabled input {
  color: var(--text-tertiary);
}
.action-btn {
  width: 100%;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  background-color: var(--accent-green);
  color: white;
  border: none;
  border-radius: 4px;
  margin-top: 0;
  transition: background-color 0.2s;
}
.action-btn:hover {
  filter: brightness(1.1);
}
.action-btn:disabled {
  background-color: var(--bg-segment) !important;
  color: var(--text-secondary) !important;
  cursor: not-allowed;
}
.segmented-control label.BUY {
  background-color: transparent;
}
.segmented-control label.SELL {
  background-color: transparent;
}
.segmented-control input:checked + label.BUY {
  background-color: var(--accent-green) !important;
  color: white !important;
  box-shadow: none;
}
.segmented-control input:checked + label.SELL {
  background-color: var(--accent-red) !important;
  color: white !important;
  box-shadow: none;
}
.signal-spot-row-two-left {
  display: grid;
  grid-template-columns: 1fr 1fr;
  column-gap: 10px;
  width: 100%;
}
.signal-spot-row-two-left__item {
  min-width: 0;
}
.signal-spot-row-two-left__item > label {
  display: block;
}
.signal-pm-direction-row {
  margin-bottom: 12px;
}
.signal-pm-order-mode-row {
  margin-bottom: 12px;
}
.signal-pm-order-mode-label-row {
  height: auto;
  margin-bottom: 4px;
  align-items: center;
}
.signal-pm-order-mode-label-row > label {
  margin-bottom: 0;
}
.custom-select-wrapper {
  position: relative;
  height: 40px;
  width: 100%;
}
.custom-select {
  appearance: none;
  -webkit-appearance: none;
  -moz-appearance: none;
  width: 100%;
  height: 100%;
  padding: 0 30px 0 12px;
  background-color: var(--bg-input);
  border: 1px solid var(--border-color);
  border-radius: 4px;
  color: var(--text-primary);
  font-size: 13px;
  font-weight: 500;
  font-family: inherit;
  cursor: pointer;
  outline: none;
  background-image: url('data:image/svg+xml;charset=US-ASCII,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20width%3D%22292.4%22%20height%3D%22292.4%22%3E%3Cpath%20fill%3D%22%23707a8a%22%20d%3D%22M287%2069.4a17.6%2017.6%200%200%200-13-5.4H18.4c-5%200-9.3%201.8-12.9%205.4A17.6%2017.6%200%200%200%200%2082.2c0%205%201.8%209.3%205.4%2012.9l128%20127.9c3.6%203.6%207.8%205.4%2012.8%205.4s9.2-1.8%2012.8-5.4L287%2095c3.5-3.5%205.4-7.8%205.4-12.8%200-5-1.9-9.2-5.5-12.8z%22%2F%3E%3C%2Fsvg%3E');
  background-repeat: no-repeat;
  background-position: right 10px top 50%;
  background-size: 10px auto;
}
</style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
