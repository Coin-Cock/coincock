<!-- src/components/plans/PlanSlot.vue -->
<script setup>
import { tGlobal } from '@/i18n'
import { usePlanSlotHighlight } from '@/composables/plan/usePlanSlotHighlight'
import PlanSlotDispatchButton from './PlanSlotDispatchButton.vue'
import CfSwingAutoOrderReplenishButton from './CfSwingAutoOrderReplenishButton.vue'
import { useCfSwingMergeAutoAlias } from './cfswingMergeAutoAlias'
import { ref, computed, watch, onUnmounted, nextTick } from 'vue'
import api from '@/services/api/client'
import TaskCard from '@/components/tasks/TaskCard.vue'
import TaskCardAction_TwapForceFillRemaining from '@/components/strategies/taskCardActions/TaskCardAction_TwapForceFillRemaining.vue'
import {
  TRAY_FIELD,
  TRAY_KIND,
  getTaskTrayDebugText,
  getTrayPlaceholderDisplayText,
  getTrayDebugTextFromIndex,
  isTrayFilledTask,
} from '@/composables/plan/usePlanStore'
// import { usePlanStore } from '@/composables/plan/usePlanStore' // 暂未使用，保留注释便于回溯
import PlanSlotBase, {
  isEditingPlaceholderByTrayIndex,
  SlotIconAdd,
  SlotIconLock,
  SlotIconRemove,
  SlotIconStatsToggle,
  useSlotExpandState,
  usePlanSlotTaskExpandState,
  useSlotCancelEmitter,
  useSlotEditingState,
  useUnlockHint,
} from '../base/Base_PlanSlot.vue'
import { useAutoAliasPreferences } from '@/composables/user/useAutoAliasPreferences'
import { usePlanSubTaskPagePreferences } from '@/composables/user/usePlanSubTaskPagePreferences'

// ===== Module: cfSwing02Slot =====
// ===== Inputs =====
const props = defineProps({
  slotData: { type: Object, required: true },
  currencyUnit: { type: String, default: 'U' },
  isLast: Boolean,
  planId: { type: String, default: '' },
  activeContext: { type: Object, default: null },
  // showCopyBtn: { type: Boolean, default: false }, // 暂未使用，保留注释便于回溯
  planType: { type: String, default: 'plan_both_CFswing02' },
  planParams: { type: Object, default: () => ({}) },
  isSeqDisabled: { type: Boolean, default: false },
  currentPrice: { type: Number, default: 0 },
  isPlanTerminal: { type: Boolean, default: false },
  disableAutoCloseToggle: { type: Boolean, default: false },
  planStatus: { type: String, default: 'DRAFT' },
  isPlanStopping: { type: Boolean, default: false },
  headerHoverCloseMode: { type: String, default: '' },
  // prereqLabel: { type: String, default: null }, // 暂未使用，保留注释便于回溯
  // postPlanCount: { type: Number, default: 0 }, // 暂未使用，保留注释便于回溯
  // triggerLabel: { type: String, default: '' }, // 暂未使用，保留注释便于回溯
  // totalPostPlanCount: { type: Number, default: 0 }, // 暂未使用，保留注释便于回溯
  // CPM 相关
  // isCpmFormulaConfirmed: { type: Boolean, default: false }, // 暂未使用，保留注释便于回溯
  // isCpmAlertSlot: { type: Boolean, default: false }, // 暂未使用，保留注释便于回溯
  // availableAccounts: { type: Array, default: () => [] }, // 暂未使用，保留注释便于回溯
  planRealtimeStats: { type: Object, default: () => ({}) },
  allSlotsState: { type: Array, default: () => [] },
  // planStatus: { type: String, default: 'DRAFT' }, // 暂未使用，保留注释便于回溯
  isOptimisticPlan: { type: Boolean, default: false },
})

// ===== Outputs =====
const isControlTargetHighlighted = usePlanSlotHighlight(() => props.planId, () => props.slotData.index)

const emit = defineEmits([
  'lock-toggle',
  // 'copy-down', // 暂未使用，保留注释便于回溯
  'add-task',
  'configure-slot',
  'toggle-auto-close-orders',
  'cancel-task',
  'remove-task',
  'remove-slot',
  'update-slot-title', // 用于更新 Slot 别名
  'update-slot-params-local',
  'slot-mass-close',
])

// const { localPlans } = usePlanStore() // 暂未使用，保留注释便于回溯

const isStatsPanelOpen = ref(false)
const showRealizedPnl = ref(false)
const showUnrealizedPnl = ref(false)
const isManualAreaVisible = ref(false)
let manualAreaRevealTimer = null
const { isPlanSlotAutoAliasEnabled } = useAutoAliasPreferences()

const cfSwing02SlotStatsPanelStorageKey = computed(() => {
  const slotIndex = props.slotData?.index
  const planKey = String(props.planId || props.planType || '').trim()
  if (!planKey || slotIndex === undefined || slotIndex === null) return ''
  return `cfswing02_slot_stats_panel:${planKey}:slot:${slotIndex}`
})

const cfSwing02SlotRealizedPnlStorageKey = computed(() => {
  const slotIndex = props.slotData?.index
  const planKey = String(props.planId || props.planType || '').trim()
  if (!planKey || slotIndex === undefined || slotIndex === null) return ''
  return `cfswing02_slot_pnl_realized:${planKey}:slot:${slotIndex}`
})

const cfSwing02SlotUnrealizedPnlStorageKey = computed(() => {
  const slotIndex = props.slotData?.index
  const planKey = String(props.planId || props.planType || '').trim()
  if (!planKey || slotIndex === undefined || slotIndex === null) return ''
  return `cfswing02_slot_pnl_unrealized:${planKey}:slot:${slotIndex}`
})

const cfSwing02SlotIsDraftStatus = computed(
  () => String(props.planStatus || 'DRAFT').trim().toUpperCase() === 'DRAFT',
)

const cfSwing02SlotParamLockStorageKey = computed(() => {
  if (!cfSwing02SlotIsDraftStatus.value) return ''
  const slotIndex = props.slotData?.index
  const planKey = String(props.planId || props.planType || '').trim()
  if (!planKey || slotIndex === undefined || slotIndex === null) return ''
  return `cfswing02_slot_param_lock:${planKey}:slot:${slotIndex}`
})

const cfSwing02SlotParamLockHintStorageKey = computed(() => {
  if (!cfSwing02SlotIsDraftStatus.value) return ''
  const slotIndex = props.slotData?.index
  const planKey = String(props.planId || props.planType || '').trim()
  if (!planKey || slotIndex === undefined || slotIndex === null) return ''
  return `cfswing02_slot_param_lock_hint_dismissed_v1:${planKey}:slot:${slotIndex}`
})

const cfSwing02SlotReadStatsPanelOpen = (storageKey) => {
  if (!storageKey) return null
  try {
    const raw = localStorage.getItem(storageKey)
    if (raw === null) return null
    return raw === 'true'
  } catch {
    return null
  }
}

const cfSwing02SlotPersistStatsPanelOpen = (storageKey, value) => {
  if (!storageKey) return
  try {
    localStorage.setItem(storageKey, value ? 'true' : 'false')
  } catch {
    //
  }
}

const cfSwing02SlotReadDraftParamLocked = (storageKey) => {
  if (!cfSwing02SlotIsDraftStatus.value || !storageKey) return null
  try {
    const raw = localStorage.getItem(storageKey)
    if (raw === null) return null
    return raw === '1'
  } catch {
    return null
  }
}

const cfSwing02SlotPersistDraftParamLocked = (storageKey, value) => {
  if (!cfSwing02SlotIsDraftStatus.value || !storageKey) return
  try {
    localStorage.setItem(storageKey, value ? '1' : '0')
  } catch {
    //
  }
}

const cfSwing02SlotReadDraftParamLockHintDismissed = (storageKey) => {
  if (!cfSwing02SlotIsDraftStatus.value || !storageKey) return false
  try {
    return localStorage.getItem(storageKey) === '1'
  } catch {
    return false
  }
}

const cfSwing02SlotPersistDraftParamLockHintDismissed = (storageKey, dismissed) => {
  if (!cfSwing02SlotIsDraftStatus.value || !storageKey) return
  try {
    if (dismissed) localStorage.setItem(storageKey, '1')
    else localStorage.removeItem(storageKey)
  } catch {
    //
  }
}

const cfSwing02SlotClearManualAreaRevealTimer = () => {
  if (manualAreaRevealTimer) {
    clearTimeout(manualAreaRevealTimer)
    manualAreaRevealTimer = null
  }
}

const { isExpanded, toggleExpand } = useSlotExpandState({
  storageKey: () => `slot_expand:${props.planId || props.planType}:slot:${props.slotData?.index}`,
})
const { expandedTaskIds, toggleTaskExpand, setTaskExpanded } = usePlanSlotTaskExpandState(props)
const { showUnlockHint, triggerUnlockHint } = useUnlockHint()
const { handleTaskCancel } = useSlotCancelEmitter(emit, {
  isLocked: () => props.slotData.isLocked,
  onLocked: triggerUnlockHint,
})
const { getTaskClasses, isEditingTask } = useSlotEditingState(props)
const { resolvePlanSubTaskDefaultConfigPage } = usePlanSubTaskPagePreferences()
const CF02_TRAY_KIND = Object.freeze({
  entry: TRAY_KIND.CF02_ENTRY || '2e',
  sl: TRAY_KIND.CF02_SL || '2s',
  tp: TRAY_KIND.CF02_TP || '2t',
  be: TRAY_KIND.CF02_BE || '2b',
  manual: TRAY_KIND.CF02_EXIT || '2x',
})
const cfSwing02SlotIsAnyTrayKind = (trayKind, kinds = []) => {
  const normalized = String(trayKind || '')
  if (!normalized) return false
  return kinds.map((k) => String(k || '')).includes(normalized)
}

const paramLocked = ref(false)
const cfSwing02SlotParamLockHintDismissed = ref(false)
const paramSlPrice = ref('')
const paramRrRatio = ref('')
const paramBeRiskRatio = ref('')
const cfSwing02SlotNormalizeBaselineMode = (rawMode) => {
  const mode = String(rawMode || '')
    .trim()
    .toUpperCase()
  if (['SL_PLUS_RR', 'TP_PLUS_RR', 'SL_RATIO_PLUS_RR', 'TP_RATIO_PLUS_RR'].includes(mode)) {
    return mode
  }
  return 'SL_PLUS_RR'
}
const cfSwing02SlotBaselineMode = computed(() =>
  cfSwing02SlotNormalizeBaselineMode(
    props.planParams?.baselineMode || props.planParams?.baseline_mode,
  ),
)
const cfSwing02SlotShouldShowParamLockHint = computed(
  () =>
    cfSwing02SlotIsDraftStatus.value &&
    !props.isPlanTerminal &&
    !paramLocked.value &&
    !cfSwing02SlotParamLockHintDismissed.value,
)

const cfSwing02SlotSyncParamLockHintDismissed = () => {
  cfSwing02SlotParamLockHintDismissed.value = cfSwing02SlotReadDraftParamLockHintDismissed(
    cfSwing02SlotParamLockHintStorageKey.value,
  )
}

const cfSwing02SlotDismissParamLockHint = () => {
  if (cfSwing02SlotParamLockHintDismissed.value) return
  cfSwing02SlotParamLockHintDismissed.value = true
  cfSwing02SlotPersistDraftParamLockHintDismissed(
    cfSwing02SlotParamLockHintStorageKey.value,
    true,
  )
}

const cfSwing02SlotIsTpBaselineMode = computed(() =>
  ['TP_PLUS_RR', 'TP_RATIO_PLUS_RR'].includes(cfSwing02SlotBaselineMode.value),
)
const cfSwing02SlotIsSlPriceBaselineMode = computed(() => cfSwing02SlotBaselineMode.value === 'SL_PLUS_RR')
const cfSwing02SlotIsTpPriceBaselineMode = computed(() => cfSwing02SlotBaselineMode.value === 'TP_PLUS_RR')
const cfSwing02SlotIsSlRatioBaselineMode = computed(
  () => cfSwing02SlotBaselineMode.value === 'SL_RATIO_PLUS_RR',
)
const cfSwing02SlotIsTpRatioBaselineMode = computed(
  () => cfSwing02SlotBaselineMode.value === 'TP_RATIO_PLUS_RR',
)
const cfSwing02SlotIsRatioBaselineMode = computed(
  () => cfSwing02SlotIsSlRatioBaselineMode.value || cfSwing02SlotIsTpRatioBaselineMode.value,
)
const cfSwing02SlotPrimaryParamKey = computed(() =>
  cfSwing02SlotIsTpPriceBaselineMode.value
    ? 'tp_price'
    : cfSwing02SlotIsSlRatioBaselineMode.value
      ? 'sl_ratio'
      : cfSwing02SlotIsTpRatioBaselineMode.value
        ? 'tp_ratio'
        : 'sl_price',
)
const rrStep = 0.01
const rrDefaultX = computed(() => {
  const premiumRate = parseFloat(props.planParams?.bePremiumRate)
  if (!Number.isFinite(premiumRate) || premiumRate < 0) return 1
  return 1 + (2 * premiumRate) / 100
})
const rrDefaultXText = computed(() => {
  const v = rrDefaultX.value
  if (!Number.isFinite(v) || v <= 0) return '1'
  return v.toFixed(6).replace(/\.?0+$/, '')
})
const paramNoneText = computed(() => tGlobal('plan.plan_slot_cfswing02.text.none'))
const slPlaceholderText = computed(() =>
  paramLocked.value && !String(paramSlPrice.value || '').trim() ? paramNoneText.value : '',
)
const rrPlaceholderText = computed(() => {
  if (!paramLocked.value) return rrDefaultXText.value
  return !String(paramRrRatio.value || '').trim() ? paramNoneText.value : ''
})
const bePlaceholderText = computed(() =>
  paramLocked.value && !String(paramBeRiskRatio.value || '').trim() ? paramNoneText.value : '',
)
const showRrSuffix = computed(
  () => !(paramLocked.value && !String(paramRrRatio.value || '').trim()),
)
const cfSwing02SlotShowPrimaryPercentSuffix = computed(
  () => cfSwing02SlotIsRatioBaselineMode.value,
)
const cfSwing02SlotFirstParamLabelText = computed(() =>
  cfSwing02SlotIsTpPriceBaselineMode.value
    ? tGlobal('plan.plan_slot_cfswing02.text.take_profit_price')
    : cfSwing02SlotIsSlRatioBaselineMode.value
      ? tGlobal('plan.plan_slot_cfswing02.text.stop_loss_ratio')
      : cfSwing02SlotIsTpRatioBaselineMode.value
        ? tGlobal('plan.plan_slot_cfswing02.text.take_profit_ratio')
        : tGlobal('plan.plan_slot_cfswing02.text.stop_loss_price'),
)

const cfSwing02SlotToParamString = (value, fallback = '') => {
  if (value === null || value === undefined) return fallback
  const text = String(value).trim()
  return text || fallback
}
const cfSwing02SlotFormatPrimaryNumberText = (value, precision = 8) => {
  const parsed = Number(value)
  if (!Number.isFinite(parsed)) return ''
  const safePrecision = Math.max(0, Math.min(12, Number(precision) || 0))
  return parsed
    .toFixed(safePrecision)
    .replace(/(\.\d*?[1-9])0+$/, '$1')
    .replace(/\.0+$/, '')
}
const cfSwing02SlotToPercentDisplayString = (ratioValue, fallback = '') => {
  const ratio = cfSwing02SlotParseOptionalPositive(ratioValue)
  if (ratio === null) return fallback
  return cfSwing02SlotFormatPrimaryNumberText(ratio * 100, 8)
}
const cfSwing02SlotParseOptionalPositive = (value) => {
  if (value === null || value === undefined) return null
  const text = String(value).trim()
  if (!text) return null
  const parsed = Number(text)
  if (!Number.isFinite(parsed) || parsed <= 0) return null
  return parsed
}
const cfSwing02SlotParsePrimaryParamInputValue = () => {
  const parsed = cfSwing02SlotParseOptionalPositive(paramSlPrice.value)
  if (parsed === null) return null
  if (cfSwing02SlotIsRatioBaselineMode.value) {
    return parsed / 100
  }
  return parsed
}
const cfSwing02SlotNormalizeNumericInput = (raw) => {
  let text = String(raw ?? '')
  text = text.replace(/[^\d.]/g, '')
  const firstDot = text.indexOf('.')
  if (firstDot !== -1) {
    text = `${text.slice(0, firstDot + 1)}${text.slice(firstDot + 1).replace(/\./g, '')}`
  }
  return text
}
const cfSwing02SlotPreventInvalidNumericKey = (event) => {
  if (!event) return
  if (['e', 'E', '+', '-'].includes(event.key)) {
    event.preventDefault()
  }
}
const cfSwing02SlotSanitizeParamInputs = () => {
  paramSlPrice.value = cfSwing02SlotNormalizeNumericInput(paramSlPrice.value)
  paramRrRatio.value = cfSwing02SlotNormalizeNumericInput(paramRrRatio.value)
  paramBeRiskRatio.value = cfSwing02SlotNormalizeNumericInput(paramBeRiskRatio.value)
}
const cfSwing02SlotBuildParamPatch = (locked = true) => {
  cfSwing02SlotSanitizeParamInputs()
  const primaryParamValue = cfSwing02SlotParsePrimaryParamInputValue()
  const primaryParamKey = cfSwing02SlotPrimaryParamKey.value
  const patch = {
    sl_price: null,
    tp_price: null,
    sl_ratio: null,
    tp_ratio: null,
    rr_ratio: cfSwing02SlotParseOptionalPositive(paramRrRatio.value),
    be_risk_ratio: cfSwing02SlotParseOptionalPositive(paramBeRiskRatio.value),
    param_locked: !!locked,
  }
  patch[primaryParamKey] = primaryParamValue
  return patch
}
const cfSwing02SlotSyncUnlockedParamInputsToLocalSlot = () => {
  if (props.isPlanTerminal || paramLocked.value) return
  if (props.slotData?.index === undefined || props.slotData?.index === null) return
  cfSwing02SlotApplyParamPayloadToLocalSlot({
    index: props.slotData.index,
    ...cfSwing02SlotBuildParamPatch(false),
  })
}
const cfSwing02SlotApplyInputEventValue = (target, event) => {
  const value = cfSwing02SlotNormalizeNumericInput(event?.target?.value ?? '')
  if (target === 'primary') {
    paramSlPrice.value = value
  } else if (target === 'rr') {
    paramRrRatio.value = value
  } else if (target === 'be') {
    paramBeRiskRatio.value = value
  }
  if (event?.target && event.target.value !== value) {
    event.target.value = value
  }
}
const cfSwing02SlotHandleParamInput = (target, event) => {
  cfSwing02SlotApplyInputEventValue(target, event)
  cfSwing02SlotSyncUnlockedParamInputsToLocalSlot()
}
const cfSwing02SlotApplyDefaultRrByTab = (event) => {
  if (!event || event.key !== 'Tab') return
  if (String(paramRrRatio.value || '').trim()) return
  paramRrRatio.value = rrDefaultXText.value
  cfSwing02SlotSyncUnlockedParamInputsToLocalSlot()
}
const cfSwing02SlotGetDecimalPlaces = (raw) => {
  const text = String(raw ?? '').trim()
  if (!text.includes('.')) return 0
  return text.split('.')[1]?.length || 0
}
const cfSwing02SlotFormatNumeric = (value, precision) => {
  const safePrecision = Math.max(0, Math.min(8, Number(precision) || 0))
  return Number(value)
    .toFixed(safePrecision)
    .replace(/(\.\d*?[1-9])0+$/, '$1')
    .replace(/\.0+$/, '')
}
const cfSwing02SlotAdjustRr = (delta) => {
  if (paramLocked.value) return
  const currentRaw = String(paramRrRatio.value || '').trim() || rrDefaultXText.value
  const current = cfSwing02SlotParseOptionalPositive(currentRaw) ?? rrDefaultX.value
  const precision = Math.max(
    cfSwing02SlotGetDecimalPlaces(currentRaw),
    cfSwing02SlotGetDecimalPlaces(delta),
    2,
  )
  const next = Math.max(0, current + delta)
  paramRrRatio.value = next <= 0 ? '' : cfSwing02SlotFormatNumeric(next, precision)
  cfSwing02SlotSyncUnlockedParamInputsToLocalSlot()
}
const cfSwing02SlotHasOwnField = (key) => {
  const src = props.slotData
  if (!src || typeof src !== 'object') return false
  return Object.prototype.hasOwnProperty.call(src, key)
}
const cfSwing02SlotLastIncomingParamLocked = ref(null)
const cfSwing02SlotResolveIncomingParamLocked = () => {
  if (!cfSwing02SlotHasOwnField('param_locked')) return null
  const rawLocked = props.slotData?.param_locked
  if (typeof rawLocked === 'boolean') return rawLocked
  const rawText = String(rawLocked ?? '')
    .trim()
    .toLowerCase()
  return rawText.length > 0 && ['1', 'true', 'yes', 'y', 'on'].includes(rawText)
}
const cfSwing02SlotSyncParamValueInputsFromSlot = () => {
  const primaryParamKey = cfSwing02SlotPrimaryParamKey.value
  if (cfSwing02SlotHasOwnField(primaryParamKey)) {
    const rawPrimaryParam = props.slotData?.[primaryParamKey]
    paramSlPrice.value = cfSwing02SlotIsRatioBaselineMode.value
      ? cfSwing02SlotToPercentDisplayString(rawPrimaryParam, '')
      : cfSwing02SlotToParamString(rawPrimaryParam, '')
  } else if (
    cfSwing02SlotHasOwnField('sl_price') ||
    cfSwing02SlotHasOwnField('tp_price') ||
    cfSwing02SlotHasOwnField('sl_ratio') ||
    cfSwing02SlotHasOwnField('tp_ratio')
  ) {
    paramSlPrice.value = ''
  }
  if (cfSwing02SlotHasOwnField('rr_ratio')) {
    paramRrRatio.value = cfSwing02SlotToParamString(props.slotData?.rr_ratio, '')
  }
  if (cfSwing02SlotHasOwnField('be_risk_ratio')) {
    paramBeRiskRatio.value = cfSwing02SlotToParamString(props.slotData?.be_risk_ratio, '')
  }
}
const cfSwing02SlotSyncParamInputsFromSlot = () => {
  const incomingLocked = cfSwing02SlotResolveIncomingParamLocked()
  if (incomingLocked !== null) {
    paramLocked.value = incomingLocked
    cfSwing02SlotLastIncomingParamLocked.value = incomingLocked
  } else if (cfSwing02SlotIsDraftStatus.value) {
    const cachedLocked = cfSwing02SlotReadDraftParamLocked(cfSwing02SlotParamLockStorageKey.value)
    paramLocked.value = cachedLocked === null ? false : cachedLocked
  } else {
    paramLocked.value = true
  }
  cfSwing02SlotPersistDraftParamLocked(cfSwing02SlotParamLockStorageKey.value, paramLocked.value)
  cfSwing02SlotSyncParamValueInputsFromSlot()
}
const cfSwing02SlotBuildParamPayload = (locked = true) => {
  const payload = {
    index: props.slotData.index,
    ...cfSwing02SlotBuildParamPatch(locked),
  }
  return payload
}
const cfSwing02SlotApplyParamPayloadToLocalSlot = (slotPayload) => {
  if (!props.slotData || typeof props.slotData !== 'object') return
  const patchKeys = [
    'sl_price',
    'tp_price',
    'sl_ratio',
    'tp_ratio',
    'rr_ratio',
    'be_risk_ratio',
    'param_locked',
  ]
  const slotPatch = {}
  patchKeys.forEach((key) => {
    if (!Object.prototype.hasOwnProperty.call(slotPayload, key)) return
    slotPatch[key] = slotPayload[key]
  })
  if (Object.keys(slotPatch).length <= 0) return
  emit('update-slot-params-local', {
    slotIndex: props.slotData.index,
    slotPatch,
  })
}
const cfSwing02SlotShouldSyncParamPayloadToBackend = () => {
  const planId = String(props.planId || '').trim()
  if (!planId || props.isOptimisticPlan) return false
  return !planId.toLowerCase().startsWith('draft')
}
const cfSwing02SlotCommitParamPayload = async (locked = true) => {
  const slotPayload = cfSwing02SlotBuildParamPayload(locked)
  if (!cfSwing02SlotShouldSyncParamPayloadToBackend()) {
    cfSwing02SlotApplyParamPayloadToLocalSlot(slotPayload)
    return true
  }
  try {
    await api.patch(`/plans/${props.planId}/params`, { slots: [slotPayload] })
    cfSwing02SlotApplyParamPayloadToLocalSlot(slotPayload)
    return true
  } catch (e) {
    if (e?.response?.status !== 404) {
      console.warn('[CF02] slot params patch failed:', e?.response?.data || e?.message)
    }
    return false
  }
}
const cfSwing02SlotToggleParamLock = async () => {
  if (props.isPlanTerminal) return
  if (props.slotData.isLocked && paramLocked.value) {
    triggerUnlockHint()
    return
  }
  if (props.slotData.isLocked && !paramLocked.value) {
    triggerUnlockHint()
    return
  }
  if (!paramLocked.value) {
    const committed = await cfSwing02SlotCommitParamPayload()
    if (!committed) return
    paramLocked.value = true
    cfSwing02SlotPersistDraftParamLocked(cfSwing02SlotParamLockStorageKey.value, true)
    return
  }
  paramLocked.value = false
  cfSwing02SlotPersistDraftParamLocked(cfSwing02SlotParamLockStorageKey.value, false)
}
const cfSwing02SlotGetTrayDebugText = (task) => getTaskTrayDebugText(task)
const cfSwing02SlotGetRealTaskIndex = (task) => {
  const tasks = props.slotData.tasks || []
  const sameObjectIndex = tasks.findIndex((t) => t === task)
  if (sameObjectIndex >= 0) return sameObjectIndex

  const uiKey = String(task?._ui_key || '').trim()
  if (uiKey) {
    const uiKeyIndex = tasks.findIndex((t) => String(t?._ui_key || '').trim() === uiKey)
    if (uiKeyIndex >= 0) return uiKeyIndex
  }

  const taskId = String(task?.task_id || '').trim()
  if (taskId) {
    const taskIdIndex = tasks.findIndex((t) => String(t?.task_id || '').trim() === taskId)
    if (taskIdIndex >= 0) return taskIdIndex
  }

  const trayKind = cfSwing02SlotGetTrayKind(task)
  const trayIndex = cfSwing02SlotGetTrayTaskIndex(task)
  if (trayKind && Number.isFinite(trayIndex)) {
    return tasks.findIndex(
      (t) =>
        cfSwing02SlotGetTrayKind(t) === trayKind &&
        cfSwing02SlotGetTrayTaskIndex(t) === trayIndex,
    )
  }

  return -1
}
const cfSwing02SlotIsEditingManualPlaceholder = (task) => {
  return isEditingPlaceholderByTrayIndex({
    activeContext: props.activeContext,
    planId: props.planId,
    slotIndex: props.slotData.index,
    task,
    trayTaskIndexField: TRAY_FIELD.taskIndex,
    trayKindField: TRAY_FIELD.kind,
    expectedTrayKind: CF02_TRAY_KIND.manual,
  })
}

cfSwing02SlotSyncParamInputsFromSlot()

watch(
  () => [paramSlPrice.value, paramRrRatio.value, paramBeRiskRatio.value],
  () => {
    cfSwing02SlotSyncUnlockedParamInputsToLocalSlot()
  },
  { flush: 'post' },
)

watch(
  () => cfSwing02SlotParamLockHintStorageKey.value,
  () => {
    cfSwing02SlotSyncParamLockHintDismissed()
  },
  { immediate: true },
)

watch(
  () => props.slotData?._cf02_draft_settings_prefill_token,
  (token, previousToken) => {
    if (token === undefined || token === null || token === previousToken) return
    if (!cfSwing02SlotIsDraftStatus.value) return
    cfSwing02SlotSyncParamValueInputsFromSlot()
  },
)

watch(
  () => [
    props.slotData?.index,
    props.slotData?.param_locked,
    props.slotData?.sl_price,
    props.slotData?.tp_price,
    props.slotData?.sl_ratio,
    props.slotData?.tp_ratio,
    props.slotData?.rr_ratio,
    props.slotData?.be_risk_ratio,
  ],
  () => {
    const incomingLocked = cfSwing02SlotResolveIncomingParamLocked()
    const incomingChanged = incomingLocked !== cfSwing02SlotLastIncomingParamLocked.value
    if (incomingChanged) {
      cfSwing02SlotSyncParamInputsFromSlot()
      return
    }
    if (paramLocked.value) {
      cfSwing02SlotSyncParamInputsFromSlot()
      return
    }
  },
  { immediate: true },
)

watch(
  () => cfSwing02SlotBaselineMode.value,
  () => {
    if (!paramLocked.value) return
    cfSwing02SlotSyncParamInputsFromSlot()
  },
)

watch(
  () => paramLocked.value,
  (locked) => {
    if (!locked) return
    cfSwing02SlotDismissParamLockHint()
  },
  { immediate: true },
)

watch(
  () => props.slotData?.isLocked,
  (locked) => {
    if (!locked || paramLocked.value) return
    void (async () => {
      const committed = await cfSwing02SlotCommitParamPayload()
      if (!committed) return
      paramLocked.value = true
      cfSwing02SlotPersistDraftParamLocked(cfSwing02SlotParamLockStorageKey.value, true)
    })()
  },
  { immediate: true },
)

watch(
  () => cfSwing02SlotStatsPanelStorageKey.value,
  (newKey, oldKey) => {
    if (newKey === oldKey) return
    const stored = cfSwing02SlotReadStatsPanelOpen(newKey)
    if (stored === null && oldKey && newKey) {
      cfSwing02SlotPersistStatsPanelOpen(newKey, isStatsPanelOpen.value)
      return
    }
    if (stored !== null) {
      isStatsPanelOpen.value = stored
    }
  },
  { immediate: true },
)

watch(
  isStatsPanelOpen,
  (open) => {
    cfSwing02SlotPersistStatsPanelOpen(cfSwing02SlotStatsPanelStorageKey.value, open)
  },
  { flush: 'post' },
)

watch(
  () => cfSwing02SlotRealizedPnlStorageKey.value,
  (newKey) => {
    const stored = cfSwing02SlotReadStatsPanelOpen(newKey)
    if (stored === null) {
      showRealizedPnl.value = true
      cfSwing02SlotPersistStatsPanelOpen(newKey, true)
      return
    }
    showRealizedPnl.value = stored
  },
  { immediate: true },
)

watch(
  () => cfSwing02SlotUnrealizedPnlStorageKey.value,
  (newKey) => {
    const stored = cfSwing02SlotReadStatsPanelOpen(newKey)
    if (stored === null) {
      showUnrealizedPnl.value = false
      cfSwing02SlotPersistStatsPanelOpen(newKey, false)
      return
    }
    showUnrealizedPnl.value = stored
  },
  { immediate: true },
)

watch(
  showRealizedPnl,
  (visible) => {
    cfSwing02SlotPersistStatsPanelOpen(cfSwing02SlotRealizedPnlStorageKey.value, visible)
  },
  { flush: 'post' },
)

watch(
  showUnrealizedPnl,
  (visible) => {
    cfSwing02SlotPersistStatsPanelOpen(cfSwing02SlotUnrealizedPnlStorageKey.value, visible)
  },
  { flush: 'post' },
)

const cfSwing02SlotResolveTpTriggerPrice = (entryPrice) => {
  const entry = parseFloat(entryPrice)
  if (!(entry > 0)) return 0

  const isLongPlan = props.planParams?.direction === 'OPEN_LONG'
  if (cfSwing02SlotIsTpPriceBaselineMode.value) {
    const tpPrice =
      cfSwing02SlotParseOptionalPositive(paramSlPrice.value) ??
      cfSwing02SlotParseOptionalPositive(props.slotData?.tp_price)
    if (tpPrice === null) return 0
    const tpRatio = isLongPlan ? (tpPrice - entry) / entry : (entry - tpPrice) / entry
    if (!(tpRatio > 0)) return 0
    return tpPrice
  }

  if (cfSwing02SlotIsTpRatioBaselineMode.value) {
    const tpRatio =
      cfSwing02SlotParsePrimaryParamInputValue() ??
      cfSwing02SlotParseOptionalPositive(props.slotData?.tp_ratio)
    if (!(tpRatio > 0)) return 0
    const tpPrice = isLongPlan ? entry * (1 + tpRatio) : entry * (1 - tpRatio)
    return tpPrice > 0 ? tpPrice : 0
  }

  if (cfSwing02SlotIsSlRatioBaselineMode.value) {
    const slRatio =
      cfSwing02SlotParsePrimaryParamInputValue() ??
      cfSwing02SlotParseOptionalPositive(props.slotData?.sl_ratio)
    const rrRatio =
      cfSwing02SlotParseOptionalPositive(paramRrRatio.value) ??
      cfSwing02SlotParseOptionalPositive(props.slotData?.rr_ratio)
    if (!(slRatio > 0) || !(rrRatio > 0)) return 0
    const tpRatio = slRatio * rrRatio
    if (!(tpRatio > 0)) return 0
    const tpPrice = isLongPlan ? entry * (1 + tpRatio) : entry * (1 - tpRatio)
    return tpPrice > 0 ? tpPrice : 0
  }

  const slPrice =
    cfSwing02SlotParseOptionalPositive(paramSlPrice.value) ??
    cfSwing02SlotParseOptionalPositive(props.slotData?.sl_price)
  const rrRatio =
    cfSwing02SlotParseOptionalPositive(paramRrRatio.value) ??
    cfSwing02SlotParseOptionalPositive(props.slotData?.rr_ratio)
  if (slPrice === null || rrRatio === null) return 0

  const slRatio = isLongPlan ? (entry - slPrice) / entry : (slPrice - entry) / entry
  if (!(slRatio > 0)) return 0

  const tpRatio = slRatio * rrRatio
  if (!(tpRatio > 0)) return 0

  const tpPrice = isLongPlan ? entry * (1 + tpRatio) : entry * (1 - tpRatio)
  return tpPrice > 0 ? tpPrice : 0
}

const cfSwing02SlotResolveSlTriggerPrice = (entryPrice) => {
  const entry = parseFloat(entryPrice)
  if (!(entry > 0)) return 0

  if (cfSwing02SlotIsSlPriceBaselineMode.value) {
    const directSlPrice =
      cfSwing02SlotParseOptionalPositive(paramSlPrice.value) ??
      cfSwing02SlotParseOptionalPositive(props.slotData?.sl_price)
    return directSlPrice && directSlPrice > 0 ? directSlPrice : 0
  }

  if (cfSwing02SlotIsSlRatioBaselineMode.value) {
    const slRatio =
      cfSwing02SlotParsePrimaryParamInputValue() ??
      cfSwing02SlotParseOptionalPositive(props.slotData?.sl_ratio)
    if (!(slRatio > 0)) return 0
    const isLongPlan = props.planParams?.direction === 'OPEN_LONG'
    const slPrice = isLongPlan ? entry * (1 - slRatio) : entry * (1 + slRatio)
    return slPrice > 0 ? slPrice : 0
  }

  const tpPrice =
    cfSwing02SlotIsTpPriceBaselineMode.value
      ? cfSwing02SlotParseOptionalPositive(paramSlPrice.value) ??
        cfSwing02SlotParseOptionalPositive(props.slotData?.tp_price)
      : cfSwing02SlotResolveTpTriggerPrice(entry)
  const rrRatio =
    cfSwing02SlotParseOptionalPositive(paramRrRatio.value) ??
    cfSwing02SlotParseOptionalPositive(props.slotData?.rr_ratio)
  if (tpPrice === null || rrRatio === null) return 0

  const isLongPlan = props.planParams?.direction === 'OPEN_LONG'
  const tpRatio = isLongPlan ? (tpPrice - entry) / entry : (entry - tpPrice) / entry
  if (!(tpRatio > 0)) return 0

  const slRatio = tpRatio / rrRatio
  if (!(slRatio > 0)) return 0

  const slPrice = isLongPlan ? entry * (1 - slRatio) : entry * (1 + slRatio)
  return slPrice > 0 ? slPrice : 0
}

const isCfSwing02 = computed(() => props.planType === 'plan_both_CFswing02')
const cfSwing02SlotNormalizeBool = (value) => {
  if (value === true || value === 1 || value === '1') return true
  if (typeof value === 'string') {
    const normalized = value.trim().toLowerCase()
    return ['true', 'yes', 'y', 'on'].includes(normalized)
  }
  return false
}
const isAutoCloseOrdersPaused = computed(() =>
  cfSwing02SlotNormalizeBool(props.slotData?.auto_close_orders_paused),
)
const isAutoCloseOrdersToggleDisabled = computed(
  () =>
    props.isPlanTerminal ||
    props.disableAutoCloseToggle ||
    ['CHASE', 'MARKET'].includes(
      String(props.slotData?._manualCloseModeLocal || props.slotData?.realtime_state?.manual_close_mode || '')
        .trim()
        .toUpperCase(),
    ),
)
const ENTRY_TERMINAL_STATUSES = ['COMPLETED', 'PARTIAL', 'FAILED', 'CANCELLED']
const cfSwing02SlotIsTerminalStatus = (status) =>
  ENTRY_TERMINAL_STATUSES.includes(String(status || '').toUpperCase())

// CPM 槽位标签显示逻辑
const slotLabel = computed(() => {
  return tGlobal('plan.plan_slot_cfswing02.text.position_param0', { p0: props.slotData.index })
})

const cfSwing02SlotFindActiveTask = (tasks, predicate) => {
  if (!tasks) return undefined
  const matches = tasks.filter(predicate)
  if (matches.length === 0) return undefined
  const active = matches.find((t) => !cfSwing02SlotIsTerminalStatus(t?.status))
  if (active) return active
  const completed = matches.find((t) => String(t?.status || '').toUpperCase() === 'COMPLETED')
  if (completed) return completed
  const partial = matches.find((t) => String(t?.status || '').toUpperCase() === 'PARTIAL')
  if (partial) return partial
  const cancelled = matches.find((t) => String(t?.status || '').toUpperCase() === 'CANCELLED')
  if (cancelled) return cancelled
  return matches[0]
}

const cfSwing02SlotAsBool = (value) => {
  if (typeof value === 'boolean') return value
  if (typeof value === 'string') {
    return ['1', 'true', 'yes', 'y', 'on'].includes(value.trim().toLowerCase())
  }
  return !!value
}

const cfSwing02SlotIsAutomatedTask = (task) => {
  if (!task) return false
  const p = task.params || {}
  return cfSwing02SlotAsBool(p._is_automated ?? task._is_automated)
}

const cfSwing02SlotIsSlTask = (task) => {
  if (!task || task.isPlaceholder) return false
  const p = task.params || {}
  const trayKind = p?.[TRAY_FIELD.kind] ?? task?.[TRAY_FIELD.kind]
  if (trayKind) return trayKind === CF02_TRAY_KIND.sl
  const explicitSlot = String(p?._cf_special_slot || '').toLowerCase()
  if (explicitSlot === 'sl') return true
  const strategyName = String(task.strategy_name || '').toLowerCase()
  if (strategyName !== 'cond') return false
  if (!cfSwing02SlotIsAutomatedTask(task)) return false
  return String(p.triggerPriceRef || '').toUpperCase() === 'MARK'
}

const cfSwing02SlotIsTpTask = (task) => {
  if (!task || task.isPlaceholder) return false
  const p = task.params || {}
  const trayKind = p?.[TRAY_FIELD.kind] ?? task?.[TRAY_FIELD.kind]
  if (trayKind) return trayKind === CF02_TRAY_KIND.tp
  if (cfSwing02SlotIsSlTask(task)) return false

  const strategyName = String(task.strategy_name || '').toLowerCase()
  const action = String(p.action || task.action || '').toUpperCase()
  if (!cfSwing02SlotIsAutomatedTask(task) || cfSwing02SlotAsBool(p?.is_entry_order)) return false
  if (action !== 'CLOSE') return false
  return strategyName === 'limit_in_exchange' || strategyName === 'cond'
}

const cfSwing02SlotGetTrayKind = (task) =>
  String(task?.params?.[TRAY_FIELD.kind] ?? task?.[TRAY_FIELD.kind] ?? '').trim()

const cfSwing02SlotGetTrayTaskIndex = (task) => {
  const raw = task?.params?.[TRAY_FIELD.taskIndex] ?? task?.[TRAY_FIELD.taskIndex]
  const parsed = Number.parseInt(raw, 10)
  return Number.isFinite(parsed) ? parsed : Number.NaN
}

const cfSwing02SlotFindTrayPlaceholder = (trayKind, trayIndex) =>
  (props.slotData.tasks || []).find(
    (task) =>
      task?.isPlaceholder &&
      cfSwing02SlotGetTrayKind(task) === trayKind &&
      cfSwing02SlotGetTrayTaskIndex(task) === trayIndex,
  ) || null

const cfSwing02SlotIsManualAreaTask = (task) => {
  if (!task) return false
  const trayKind = cfSwing02SlotGetTrayKind(task)
  if (trayKind === CF02_TRAY_KIND.manual) return true
  if (
    trayKind === CF02_TRAY_KIND.entry ||
    trayKind === CF02_TRAY_KIND.sl ||
    trayKind === CF02_TRAY_KIND.tp ||
    trayKind === CF02_TRAY_KIND.be
  ) {
    return false
  }

  const trayIndex = cfSwing02SlotGetTrayTaskIndex(task)
  if (Number.isFinite(trayIndex)) return trayIndex >= 101

  const p = task?.params || {}
  if (task?.isPlaceholder) return false
  return !cfSwing02SlotAsBool(p._is_automated) && !cfSwing02SlotAsBool(p.is_entry_order)
}

const cfSwing02SlotIsEntryAreaTask = (task) => {
  if (!task || task.isPlaceholder) return false
  const trayKind = cfSwing02SlotGetTrayKind(task)
  if (trayKind) return trayKind === CF02_TRAY_KIND.entry

  const trayIndex = cfSwing02SlotGetTrayTaskIndex(task)
  if (Number.isFinite(trayIndex)) return trayIndex === 0

  const p = task.params || {}
  return cfSwing02SlotAsBool(p.is_entry_order) || String(p.action || task.action || '').toUpperCase() === 'OPEN'
}

// ============================================================
//  Handoff 专用逻辑（暂时注释保留）
// ============================================================

const manualPlaceholderText = computed(() => {
  return tGlobal('plan.plan_slot_cfswing02.placeholder.click_manually_close_position_advance')
})
const cfSwing02SlotEntryTrayPlaceholder = computed(() =>
  cfSwing02SlotFindTrayPlaceholder(CF02_TRAY_KIND.entry, 0),
)
const cfSwing02SlotSlTrayPlaceholder = computed(() =>
  cfSwing02SlotFindTrayPlaceholder(CF02_TRAY_KIND.sl, 1),
)
const cfSwing02SlotTpTrayPlaceholder = computed(() =>
  cfSwing02SlotFindTrayPlaceholder(CF02_TRAY_KIND.tp, 2),
)
const cfSwing02SlotBeTrayPlaceholder = computed(() =>
  cfSwing02SlotFindTrayPlaceholder(CF02_TRAY_KIND.be, 3),
)
const cfSwing02SlotEntryPlaceholderText = computed(() =>
  getTrayPlaceholderDisplayText(
    cfSwing02SlotEntryTrayPlaceholder.value,
    props.isSeqDisabled
      ? tGlobal('plan.plan_slot_cfswing02.text.is_seq_disabled')
      : tGlobal('plan.plan_slot_cfswing02.text.configuring_a_position'),
  ),
)

// ============================================================
//  CFswing02通用逻辑
// ============================================================

const entryTask = computed(() => {
  if (!isCfSwing02.value) return null
  const tasks = props.slotData.tasks || []
  return cfSwing02SlotFindActiveTask(tasks, (task) => cfSwing02SlotIsEntryAreaTask(task)) || null
})

const slTask = computed(() => {
  if (!isCfSwing02.value) return null
  const tasks = props.slotData.tasks || []
  const predicate = (t) => cfSwing02SlotIsSlTask(t)
  return cfSwing02SlotFindActiveTask(tasks, predicate) || null
})

const tpTask = computed(() => {
  if (!isCfSwing02.value) return null
  const tasks = props.slotData.tasks || []
  const predicate = (t) => cfSwing02SlotIsTpTask(t)
  return cfSwing02SlotFindActiveTask(tasks, predicate) || null
})

const cfSwing02SlotIsBeTask = (task) =>
  !task?.isPlaceholder && cfSwing02SlotGetTrayKind(task) === CF02_TRAY_KIND.be &&
  cfSwing02SlotIsAutomatedTask(task)

const beTask = computed(() => {
  if (!isCfSwing02.value) return null
  const tasks = props.slotData.tasks || []
  return cfSwing02SlotFindActiveTask(tasks, cfSwing02SlotIsBeTask) || null
})

const sortedAllTasks = computed(() => {
  const tasks = props.slotData.tasks || []

  if (isCfSwing02.value) {
    const excludeIds = new Set()
    if (entryTask.value) excludeIds.add(entryTask.value.task_id)
    tasks.forEach((t) => {
      if (cfSwing02SlotIsSlTask(t)) excludeIds.add(t.task_id)
      if (cfSwing02SlotIsTpTask(t)) excludeIds.add(t.task_id)
      if (cfSwing02SlotIsBeTask(t)) excludeIds.add(t.task_id)
    })
    return tasks.filter((t) => !excludeIds.has(t.task_id) && cfSwing02SlotIsManualAreaTask(t))
  }

  return []
})

const isEntryComplete = computed(() => {
  // 优先使用后端推送的实时状态
  const rs = props.slotData.realtime_state
  if (rs) {
    // 只要有成交量，就视为建仓开始/完成，解锁后续操作
    return rs.entry_filled > 0
  }

  const t = entryTask.value
  if (!t) return false

  // 1. 正常完成
  if (t.status === 'COMPLETED') return true

  // 2. 部分完成/手动停止，但有成交量
  if (['PARTIAL', 'CANCELLED'].includes(t.status)) {
    const qty = parseFloat(
      t.realtime_stats?.filled_qty ||
        t.realtime_stats?.real_filled ||
        t.realtime_stats?.last_filled_qty ||
        0,
    )
    return qty > 0
  }

  return false
})

const isEntryEnded = computed(() => {
  const rs = props.slotData.realtime_state
  if (typeof rs?.entry_ended === 'boolean') return rs.entry_ended

  const status = entryTask.value?.status
  if (!status) return false
  return ENTRY_TERMINAL_STATUSES.includes(status)
})

const cfSwing02SlotTpMode = computed(() => {
  const mode = String(props.slotData.realtime_state?.tp_mode || '')
    .trim()
    .toLowerCase()
  if (mode === 'cond' || mode === 'limit_in_exchange') return mode
  return 'limit_in_exchange'
})

const slotStats = computed(() => {
  // 优先使用后端 Slot State
  const rs = props.slotData.realtime_state
  if (rs) {
    const entryQtyFromState = parseFloat(rs.entry_filled || 0)
    const entryQtyFromTask = cfSwing02SlotGetTaskFilledQtyLocal(entryTask.value)
    const entryQty = Math.max(
      Number.isFinite(entryQtyFromState) ? entryQtyFromState : 0,
      Number.isFinite(entryQtyFromTask) ? entryQtyFromTask : 0,
    )
    const netQtyFromState = parseFloat(rs.net_qty)
    let netQty = Number.isFinite(netQtyFromState) ? Math.max(0, netQtyFromState) : NaN

    // 防抖兜底：若后端瞬时 net_qty=0 但本地任务尚未出现平仓成交，避免误判为“已平仓”。
    const localRemainingQty = cfSwing02SlotGetLocalRemainingQtyForSlot(
      props.slotData,
      entryTask.value,
    )

    if (!Number.isFinite(netQty)) {
      netQty = localRemainingQty
    } else if (netQty <= 1e-8 && localRemainingQty > 1e-8) {
      netQty = localRemainingQty
    }

    const avgPriceCandidates = [
      entryTask.value?.realtime_stats?.avg_fill_price,
      entryTask.value?.realtime_stats?.filled_price,
      entryTask.value?.realtime_stats?.avg_price,
      entryTask.value?.realtime_stats?.last_filled_price,
      rs.avg_price,
    ]
    let avgPrice = 0
    for (const candidate of avgPriceCandidates) {
      const val = parseFloat(candidate || 0)
      if (Number.isFinite(val) && val > 0) {
        avgPrice = val
        break
      }
    }
    const entryStats = entryTask.value?.realtime_stats || {}
    let entryCost = entryQty > 0 && avgPrice > 0 ? entryQty * avgPrice : 0
    if (entryCost <= 0) {
      const entryCostCandidates = [
        rs.entry_filled_value,
        entryStats.real_filled_value,
        entryStats.filled_value,
        entryStats.last_filled_value,
        entryTask.value?.params?.amount,
      ]
      for (const candidate of entryCostCandidates) {
        const value = parseFloat(candidate || 0)
        if (Number.isFinite(value) && value > 0) {
          entryCost = value
          break
        }
      }
    }

    // 如果还没建仓
    if (entryQty <= 0) {
      return {
        progressStr: rs.merge_closed ? tGlobal('plan.cf_merge.closed_progress') : tGlobal('plan.plan_slot_cfswing02.text.progress_str'),
        avgEntry: 0,
        avgLabel: tGlobal('plan.plan_slot_cfswing02.text.avg_label'),
        entryCost: 0,
        remainingCost: 0,
        realizedPnl: Number(rs.realized_pnl || 0),
        unrealizedPnl: 0,
        entryQty: 0,
        remainingQty: 0,
      }
    }

    const closedQty = Math.max(0, entryQty - netQty)
    const leftPct = ((netQty / entryQty) * 100).toFixed(1)

    const curPrice = Number(props.currentPrice)
    const isLongDir = props.planParams?.direction === 'OPEN_LONG'
    const pnlQty = Number(rs.pnl_net_qty)
    const pnlAvgPrice = Number(rs.avg_price)
    const priceDiff = isLongDir ? curPrice - pnlAvgPrice : pnlAvgPrice - curPrice
    const unrealized = curPrice > 0 && pnlQty > 0 && pnlAvgPrice > 0 ? priceDiff * pnlQty : 0
    const remainingCost = netQty > 0 && avgPrice > 0 ? netQty * avgPrice : 0

    let coinName = tGlobal('plan.plan_slot_cfswing02.text.coin_name')
    if (props.planParams?.symbol) coinName = props.planParams.symbol.split('/')[0]

    return {
      progressStr: tGlobal('plan.plan_slot_cfswing02.text.progress_str_2', {
        p0: closedQty.toFixed(4),
        p1: entryQty.toFixed(4),
        p2: coinName,
        p3: netQty.toFixed(4),
      }),
      avgEntry: avgPrice,
      avgLabel: isLongDir
        ? tGlobal('plan.plan_slot_cfswing02.text.is_long_dir')
        : tGlobal('plan.plan_slot_cfswing02.text.average_price_short_opening'),
      entryCost,
      remainingCost,
      realizedPnl: rs.realized_pnl || 0,
      unrealizedPnl: unrealized,
      entryQty: entryQty,
      remainingQty: netQty,
    }
  }

  // 槽位统计尚未到达时，只展示本地成交进度。
  const eTask = entryTask.value
  const entryStats = eTask?.realtime_stats || {}
  const entryQty = parseFloat(
    entryStats.filled_qty || entryStats.real_filled || entryStats.last_filled_qty || 0,
  )

  if (!eTask || (eTask.status !== 'COMPLETED' && entryQty <= 0)) {
    return {
      progressStr: tGlobal('plan.plan_slot_cfswing02.status.progress_str'),
      avgEntry: 0,
      avgLabel: tGlobal('plan.plan_slot_cfswing02.status.avg_label'),
      entryCost: 0,
      remainingCost: 0,
      realizedPnl: 0,
      unrealizedPnl: 0,
      entryQty: 0,
      remainingQty: 0,
    }
  }
  const entryAvg = parseFloat(
    entryStats.filled_price || entryStats.avg_price || entryStats.last_filled_price || 0,
  )

  if (entryQty <= 0) {
    return {
      progressStr: tGlobal('plan.plan_slot_cfswing02.text.progress_str_3'),
      avgEntry: 0,
      avgLabel: tGlobal('plan.plan_slot_cfswing02.text.avg_label'),
      entryCost: 0,
      remainingCost: 0,
      realizedPnl: 0,
      unrealizedPnl: 0,
      entryQty: 0,
      remainingQty: 0,
    }
  }

  const isLong = eTask.params?.side === 'BUY'
  let closedQty = 0

  const allTasks = props.slotData.tasks || []
  allTasks.forEach((t) => {
    if (t.isPlaceholder || t.task_id === eTask.task_id || t.params?.is_entry_order) return
    if (t.status === 'COMPLETED') {
      const s = t.realtime_stats || {}
      const q = parseFloat(s.filled_qty || s.real_filled || s.last_filled_qty || 0)
      if (q > 0) closedQty += q
    }
  })

  const safeClosed = Math.min(closedQty, entryQty)
  const remainingQty = Math.max(0, entryQty - safeClosed)
  const leftPct = ((remainingQty / entryQty) * 100).toFixed(1)

  const remainingCost = remainingQty > 0 && entryAvg > 0 ? remainingQty * entryAvg : 0
  let entryCost = entryQty > 0 && entryAvg > 0 ? entryQty * entryAvg : 0
  if (entryCost <= 0) {
    const fallbackCandidates = [
      entryStats.real_filled_value,
      entryStats.filled_value,
      entryStats.last_filled_value,
      eTask?.params?.amount,
    ]
    for (const candidate of fallbackCandidates) {
      const value = parseFloat(candidate || 0)
      if (Number.isFinite(value) && value > 0) {
        entryCost = value
        break
      }
    }
  }

  let coinName = tGlobal('plan.plan_slot_cfswing02.text.coin_name')
  if (eTask.params?.symbol) coinName = eTask.params.symbol.split('/')[0]

  return {
    progressStr: `${safeClosed.toFixed(4)} / ${entryQty.toFixed(4)} ${coinName} (${leftPct}% left)`,
    avgEntry: entryAvg,
    avgLabel: isLong
      ? tGlobal('plan.plan_slot_cfswing02.text.is_long_dir')
      : tGlobal('plan.plan_slot_cfswing02.text.average_price_short_opening'),
    entryCost,
    remainingCost,
    realizedPnl: 0,
    unrealizedPnl: 0,
    entryQty: entryQty,
    remainingQty: remainingQty,
  }
})

const cfSwing02SlotDisableAutoOrderReplenish = computed(
  () => props.planStatus !== 'RUNNING' || props.isPlanStopping || props.isOptimisticPlan ||
    props.disableAutoCloseToggle,
)
const cfSwing02SlotRemainingQty = computed(() => {
  const qty = Number(slotStats.value?.remainingQty || 0)
  return Number.isFinite(qty) ? Math.max(0, qty) : 0
})
const cfSwing02SlotPrimaryRuntimeParam = computed(() =>
  cfSwing02SlotParseOptionalPositive(props.slotData?.[cfSwing02SlotPrimaryParamKey.value]),
)
const cfSwing02SlotRrRuntimeParam = computed(() =>
  cfSwing02SlotParseOptionalPositive(props.slotData?.rr_ratio),
)
const cfSwing02SlotBeRiskRuntimeParam = computed(() =>
  cfSwing02SlotParseOptionalPositive(props.slotData?.be_risk_ratio),
)
const cfSwing02SlotCanShowAutoTrayPlaceholderBase = computed(
  () =>
    isCfSwing02.value &&
    !props.isPlanTerminal &&
    !isAutoCloseOrdersPaused.value &&
    isEntryEnded.value &&
    isEntryComplete.value &&
    cfSwing02SlotRemainingQty.value > 1e-8,
)
const cfSwing02SlotCanAutoRespawnSlTray = computed(() => {
  if (!cfSwing02SlotCanShowAutoTrayPlaceholderBase.value) return false
  if (cfSwing02SlotPrimaryRuntimeParam.value === null) return false
  return cfSwing02SlotIsTpBaselineMode.value ? cfSwing02SlotRrRuntimeParam.value !== null : true
})
const cfSwing02SlotCanAutoRespawnTpTray = computed(() => {
  if (!cfSwing02SlotCanShowAutoTrayPlaceholderBase.value) return false
  if (cfSwing02SlotPrimaryRuntimeParam.value === null) return false
  return cfSwing02SlotIsTpBaselineMode.value ? true : cfSwing02SlotRrRuntimeParam.value !== null
})
const cfSwing02SlotCanAutoRespawnBeTray = computed(() => {
  if (!cfSwing02SlotCanShowAutoTrayPlaceholderBase.value) return false
  if (cfSwing02SlotPrimaryRuntimeParam.value === null) return false
  if (cfSwing02SlotBeRiskRuntimeParam.value === null) return false
  return cfSwing02SlotIsTpBaselineMode.value ? cfSwing02SlotRrRuntimeParam.value !== null : true
})
const cfSwing02SlotShouldShowSlTray = computed(
  () => !!slTask.value || cfSwing02SlotCanAutoRespawnSlTray.value,
)
const cfSwing02SlotShouldShowTpTray = computed(
  () => !!tpTask.value || cfSwing02SlotCanAutoRespawnTpTray.value,
)
const cfSwing02SlotShouldShowBeTray = computed(
  () => !!beTask.value || cfSwing02SlotCanAutoRespawnBeTray.value,
)

const slotCostDisplayText = computed(() => {
  const initial = Number(slotStats.value?.entryCost || 0)
  if (!Number.isFinite(initial) || initial <= 0) return '--'
  const remaining = Number(slotStats.value?.remainingCost || 0)
  const safeRemaining = Number.isFinite(remaining) && remaining > 0 ? remaining : 0
  return `${safeRemaining.toFixed(2)} / ${initial.toFixed(2)} U`
})

const hasAutoAliasInjected = ref(false)
const hasAutoCloseAliasInjected = ref(false)
const hasAutoCollapsedAfterClose = ref(false)
const hasSeededInitialManualPlaceholder = ref(false)
let autoCollapseAfterCloseTimer = null

const seedFlagStorageKey = computed(() => {
  const pid = props.planId || '__draft__'
  return `cf_manual_seed:${pid}:slot:${props.slotData?.index ?? 0}`
})

const cfSwing02SlotReadSeedFlag = () => {
  try {
    return localStorage.getItem(seedFlagStorageKey.value) === '1'
  } catch {
    return false
  }
}

const cfSwing02SlotWriteSeedFlag = (value) => {
  try {
    localStorage.setItem(seedFlagStorageKey.value, value ? '1' : '0')
  } catch {
    // 忽略本地存储写入失败，避免影响槽位展示流程。
  }
}

const cfSwing02SlotClearAutoCollapseAfterCloseTimer = () => {
  if (autoCollapseAfterCloseTimer) {
    clearTimeout(autoCollapseAfterCloseTimer)
    autoCollapseAfterCloseTimer = null
  }
}

onUnmounted(() => {
  cfSwing02SlotClearAutoCollapseAfterCloseTimer()
  cfSwing02SlotClearManualAreaRevealTimer()
})

const isSlotFullyClosed = computed(() => {
  if (props.slotData.realtime_state?.merge_closed) return true
  const stats = slotStats.value || {}
  const entryQty = Number(stats.entryQty || 0)
  const remainingQty = Math.abs(Number(stats.remainingQty || 0))
  return entryQty > 0 && remainingQty <= 1e-8
})

const avgEntryPriceForAlias = computed(() => {
  if (!isCfSwing02.value) return NaN
  const candidates = [
    props.slotData.realtime_state?.avg_price,
    entryTask.value?.realtime_stats?.avg_fill_price,
    entryTask.value?.realtime_stats?.filled_price,
    entryTask.value?.realtime_stats?.avg_price,
    entryTask.value?.realtime_stats?.last_filled_price,
    entryTask.value?.avg_price,
    entryTask.value?.filled_avg_price,
    slotStats.value?.avgEntry,
  ]
  for (const value of candidates) {
    const n = parseFloat(value)
    if (Number.isFinite(n) && n > 0) return n
  }
  return NaN
})

const entryInitialCostForAlias = computed(() => {
  const initial = Number(slotStats.value?.entryCost || 0)
  return Number.isFinite(initial) && initial > 0 ? initial : NaN
})

const isEntryAliasReady = computed(() => {
  const status = String(entryTask.value?.status || '').toUpperCase()
  return status === 'COMPLETED' || status === 'PARTIAL'
})

const entryAliasText = computed(() => {
  const avgPrice = Number(avgEntryPriceForAlias.value)
  const initialCost = Number(entryInitialCostForAlias.value)
  if (!Number.isFinite(avgPrice) || avgPrice <= 0) return ''
  if (!Number.isFinite(initialCost) || initialCost <= 0) return ''
  const directionWord =
    props.planParams?.direction === 'OPEN_LONG'
      ? tGlobal('plan.plan_slot_cfswing02.text.auto_alias_open_long')
      : tGlobal('plan.plan_slot_cfswing02.text.auto_alias_open_short')
  return tGlobal('plan.plan_slot_cfswing02.text.auto_alias_entry_param0_param1_param2', {
    p0: avgPrice.toFixed(2),
    p1: directionWord,
    p2: initialCost.toFixed(2),
  })
})

const cfSwing02SlotGetTaskFilledQtyLocal = (task) => {
  if (!task) return 0
  const s = task.realtime_stats || {}
  const candidates = [
    s.filled_qty,
    s.last_filled_qty,
    task.filled_qty,
    task.last_filled_qty,
  ]

  let best = 0
  for (const value of candidates) {
    const n = parseFloat(value)
    if (Number.isFinite(n) && n > best) best = n
  }
  return best
}

const cfSwing02SlotGetTaskAvgFillPriceLocal = (task) => {
  if (!task) return 0
  const s = task.realtime_stats || {}
  const candidates = [
    s.avg_fill_price,
    s.filled_price,
    s.avg_price,
    s.last_filled_price,
    task.avg_price,
    task.filled_avg_price,
  ]
  for (const value of candidates) {
    const n = parseFloat(value)
    if (Number.isFinite(n) && n > 0) return n
  }
  return 0
}

const slotFinalCloseAvg = computed(() => {
  if (!isSlotFullyClosed.value) return NaN
  const tasks = props.slotData.tasks || []
  const entryTaskId = String(entryTask.value?.task_id || '').trim()
  let totalQty = 0
  let weightedNotional = 0

  tasks.forEach((task) => {
    if (!task || task.isPlaceholder) return
    if (String(task.task_id || '').trim() === entryTaskId) return
    if (cfSwing02SlotAsBool(task.params?.is_entry_order)) return

    const qty = cfSwing02SlotGetTaskFilledQtyLocal(task)
    const avgPrice = cfSwing02SlotGetTaskAvgFillPriceLocal(task)
    if (!(qty > 0) || !(avgPrice > 0)) return
    totalQty += qty
    weightedNotional += qty * avgPrice
  })

  if (totalQty > 0 && weightedNotional > 0) {
    return weightedNotional / totalQty
  }

  const entryAvg = Number(avgEntryPriceForAlias.value)
  const entryQty = Number(slotStats.value?.entryQty || 0)
  const realized = Number(slotStats.value?.realizedPnl || props.slotData?.realtime_state?.realized_pnl || 0)
  if (
    Number.isFinite(entryAvg) &&
    entryAvg > 0 &&
    Number.isFinite(entryQty) &&
    entryQty > 0 &&
    Number.isFinite(realized)
  ) {
    const isLong = props.planParams?.direction === 'OPEN_LONG'
    const inferredCloseAvg = isLong ? entryAvg + realized / entryQty : entryAvg - realized / entryQty
    if (Number.isFinite(inferredCloseAvg) && inferredCloseAvg > 0) return inferredCloseAvg
  }

  return Number.isFinite(entryAvg) && entryAvg > 0 ? entryAvg : NaN
})

const closeRoiTextForAlias = computed(() => {
  const entryAvg = Number(avgEntryPriceForAlias.value)
  const closeAvg = Number(slotFinalCloseAvg.value)
  if (!Number.isFinite(entryAvg) || entryAvg <= 0) return ''
  if (!Number.isFinite(closeAvg) || closeAvg <= 0) return ''
  const isLong = props.planParams?.direction === 'OPEN_LONG'
  const rawRoi = isLong ? ((closeAvg - entryAvg) / entryAvg) * 100 : ((entryAvg - closeAvg) / entryAvg) * 100
  if (!Number.isFinite(rawRoi)) return ''
  const safeRoi = Math.abs(rawRoi) < 0.005 ? 0 : rawRoi
  const sign = safeRoi >= 0 ? '+' : ''
  return `${sign}${safeRoi.toFixed(2)}%`
})

const closeAliasText = computed(() => {
  const entryQty = Number(slotStats.value?.entryQty || 0)
  const qty = Number.isFinite(entryQty) && entryQty > 0 ? entryQty : 0
  const qtyText = qty.toFixed(8).replace(/\.?0+$/, '')
  const symbolRaw = props.planParams?.symbol || entryTask.value?.params?.symbol || ''
  const baseSymbol = symbolRaw
    ? String(symbolRaw).split('/')[0].toUpperCase()
    : tGlobal('plan.plan_slot_cfswing02.text.coin_name')
  const roiText =
    closeRoiTextForAlias.value || tGlobal('plan.plan_slot_cfswing02.text.auto_alias_roi_calc_failed')
  return tGlobal('plan.plan_slot_cfswing02.text.auto_alias_closed_param0_param1_param2', {
    p0: qtyText,
    p1: baseSymbol,
    p2: roiText,
  })
})

const cfSwing02SlotGetOrderModeLocal = () =>
  String(
    props.planParams?.orderMode ||
      props.planParams?.order_mode ||
      props.planRealtimeStats?.orderMode ||
      props.planRealtimeStats?.order_mode ||
      '',
  ).toUpperCase()

const cfSwing02SlotIsByQuoteOrderModeLocal = () => cfSwing02SlotGetOrderModeLocal() === 'BY_QUOTE'

const cfSwing02SlotGetEntryAvgPriceForSlot = (slot, task) => {
  const candidates = [
    slot?.realtime_state?.avg_price,
    task?.realtime_stats?.avg_fill_price,
    task?.realtime_stats?.filled_price,
    task?.realtime_stats?.avg_price,
    task?.realtime_stats?.last_filled_price,
    task?.avg_price,
    task?.filled_avg_price,
    task?.params?.entry_price,
    task?.params?.entryPrice,
  ]
  for (const value of candidates) {
    const n = parseFloat(value)
    if (Number.isFinite(n) && n > 0) return n
  }
  return 0
}

const cfSwing02SlotGetTaskStatusLocal = (task) => {
  if (!task) return 'UNKNOWN'
  return String(task.status || '').toUpperCase()
}

const cfSwing02SlotPlanStatus = computed(() => String(props.planStatus || 'DRAFT').trim().toUpperCase())
const cfSwing02SlotManualCloseMode = computed(() => {
  const mode = String(
    props.slotData?._manualCloseModeLocal || props.slotData?.realtime_state?.manual_close_mode || '',
  )
    .trim()
    .toUpperCase()
  return ['CHASE', 'MARKET'].includes(mode) ? mode : ''
})
const cfSwing02SlotHeaderHoverCloseMode = computed(() => {
  const mode = String(props.headerHoverCloseMode || '')
    .trim()
    .toUpperCase()
  return ['CHASE', 'MARKET'].includes(mode) ? mode : ''
})
const cfSwing02SlotHasRuntimeTask = computed(() =>
  (props.slotData?.tasks || []).some((task) => {
    if (!task || task.isPlaceholder) return false
    const status = cfSwing02SlotGetTaskStatusLocal(task)
    return !['DRAFT', 'COMPLETED', 'FAILED', 'CANCELLED'].includes(status)
  }),
)
const cfSwing02SlotPlanStoppingActive = computed(() => props.isPlanStopping)
const cfSwing02SlotHeaderCloseDisabled = computed(() => cfSwing02SlotPlanStoppingActive.value)
const cfSwing02SlotShouldShowHeaderCloseButtons = computed(() => {
  if (props.isPlanTerminal) return false
  if (cfSwing02SlotPlanStatus.value !== 'RUNNING' && !props.isPlanStopping) return false
  if (!isEntryEnded.value) return false
  if (cfSwing02SlotManualCloseMode.value) return false
  if (isSlotFullyClosed.value) return false
  const remainingQty = Number(slotStats.value?.remainingQty || 0)
  return remainingQty > 1e-8 || cfSwing02SlotHasRuntimeTask.value
})

const cfSwing02SlotGetEntryTaskFromSlot = (slot) => {
  const tasks = slot?.tasks || []
  let entry = tasks.find((t) => t?.params?.is_entry_order && !t?.isPlaceholder)
  if (entry) return entry

  const candidates = tasks.filter((t) => !t?.isPlaceholder && !t?.params?._is_automated)
  if (candidates.length === 0) return null

  return [...candidates].sort((a, b) =>
    (a.creation_time || '').localeCompare(b.creation_time || ''),
  )[0]
}

const cfSwing02SlotIsEntryEndedForSlot = (slot, task) => {
  const endedFromState = slot?.realtime_state?.entry_ended
  const endedByState =
    typeof endedFromState === 'boolean' ? endedFromState : cfSwing02SlotAsBool(endedFromState)
  const endedByTask = ENTRY_TERMINAL_STATUSES.includes(cfSwing02SlotGetTaskStatusLocal(task))
  return endedByState || endedByTask
}

const cfSwing02SlotGetEntryFilledForSlot = (slot, task) => {
  const filledQtyFromState = parseFloat(slot?.realtime_state?.entry_filled)
  const filledQtyFromTask = cfSwing02SlotGetTaskFilledQtyLocal(task)
  const filledQty = Math.max(
    0,
    Number.isFinite(filledQtyFromState) ? filledQtyFromState : 0,
    Number.isFinite(filledQtyFromTask) ? filledQtyFromTask : 0,
  )

  if (!cfSwing02SlotIsByQuoteOrderModeLocal()) return filledQty

  const avgPrice = cfSwing02SlotGetEntryAvgPriceForSlot(slot, task)
  if (avgPrice > 0 && filledQty > 0) return filledQty * avgPrice

  const s = task?.realtime_stats || {}
  const quoteFallbackCandidates = [
    slot?.realtime_state?.entry_filled_value,
    s.real_filled_value,
    s.filled_value,
    task?.params?.amount,
  ]
  for (const value of quoteFallbackCandidates) {
    const n = parseFloat(value)
    if (Number.isFinite(n) && n > 0) return n
  }

  return 0
}

const cfSwing02SlotGetLocalRemainingQtyForSlot = (slot, task) => {
  const realtimeState = slot?.realtime_state || {}
  const entryFilledFromState = parseFloat(realtimeState.entry_filled)
  const entryFilledFromTask = cfSwing02SlotGetTaskFilledQtyLocal(task)
  const entryQty = Math.max(
    0,
    Number.isFinite(entryFilledFromState) ? entryFilledFromState : 0,
    Number.isFinite(entryFilledFromTask) ? entryFilledFromTask : 0,
  )
  if (!(entryQty > 0)) return 0

  const tasks = Array.isArray(slot?.tasks) ? slot.tasks : []
  const entryTaskId = String(task?.task_id || '').trim()
  let localClosedQty = 0
  tasks.forEach((currentTask) => {
    if (!currentTask || currentTask.isPlaceholder) return
    if (String(currentTask.task_id || '').trim() === entryTaskId) return
    if (cfSwing02SlotAsBool(currentTask.params?.is_entry_order)) return
    if (cfSwing02SlotGetTaskStatusLocal(currentTask) !== 'COMPLETED') return

    const filledQty = cfSwing02SlotGetTaskFilledQtyLocal(currentTask)
    if (filledQty > 0) localClosedQty += filledQty
  })

  const safeClosedQty = Math.min(localClosedQty, entryQty)
  return Math.max(0, entryQty - safeClosedQty)
}

const cfSwing02SlotGetEntryBudgetOccupiedForSlot = (slot, task) => {
  const rs = slot?.realtime_state || {}
  const netQtyFromState = parseFloat(rs.net_qty)
  let netQty = Number.isFinite(netQtyFromState) ? Math.max(0, netQtyFromState) : NaN

  const localRemainingQty = cfSwing02SlotGetLocalRemainingQtyForSlot(slot, task)
  if (!Number.isFinite(netQty)) {
    netQty = localRemainingQty
  } else if (netQty <= 1e-8 && localRemainingQty > 1e-8) {
    netQty = localRemainingQty
  }

  if (netQty <= 1e-8) return 0
  if (!cfSwing02SlotIsByQuoteOrderModeLocal()) return netQty

  const avgPriceCandidates = [
    rs.avg_price,
    task?.realtime_stats?.avg_fill_price,
    task?.realtime_stats?.filled_price,
    task?.realtime_stats?.avg_price,
    task?.realtime_stats?.last_filled_price,
    task?.avg_price,
    task?.filled_avg_price,
  ]
  let avgPrice = 0
  for (const value of avgPriceCandidates) {
    const n = parseFloat(value)
    if (Number.isFinite(n) && n > 0) {
      avgPrice = n
      break
    }
  }
  if (avgPrice > 0 && netQty > 0) return netQty * avgPrice

  // 兜底：若价格缺失，回落到旧逻辑（可能不够精确，但不至于归零）
  return cfSwing02SlotGetEntryFilledForSlot(slot, task)
}

const cfSwing02SlotGetEntryPlannedAmountForTask = (task) => {
  if (!task) return 0
  const params = task.params || {}
  const strategy = String(task.strategy_name || params.strategy_name || '').toLowerCase()

  if (strategy === 'wick') {
    const s1Enabled = cfSwing02SlotAsBool(params.s1_enable)
    const s2Enabled = cfSwing02SlotAsBool(params.s2_enable)
    const s1Amount = parseFloat(params.s1_amount || 0)
    const s2Amount = parseFloat(params.s2_amount || 0)

    let wickPlanned = 0
    if (s1Enabled && Number.isFinite(s1Amount) && s1Amount > 0) wickPlanned += s1Amount
    if (s2Enabled && Number.isFinite(s2Amount) && s2Amount > 0) wickPlanned += s2Amount

    if (wickPlanned > 0) return wickPlanned
  }

  const planned = parseFloat(params.amount || task.amount || 0)
  if (!Number.isFinite(planned)) return 0

  const taskOrderMode = String(params.orderMode || params.order_mode || '').toUpperCase()
  const planOrderMode = cfSwing02SlotGetOrderModeLocal()
  if (strategy === 'manual_entry' && taskOrderMode && taskOrderMode !== planOrderMode) {
    const entryPrice = cfSwing02SlotGetEntryAvgPriceForSlot(null, task)
    if (entryPrice > 0) {
      if (planOrderMode === 'BY_QUOTE' && taskOrderMode === 'BY_BASE') return planned * entryPrice
      if (planOrderMode === 'BY_BASE' && taskOrderMode === 'BY_QUOTE') return planned / entryPrice
    }
  }

  return planned
}

const cfSwing02SlotGetEntryBudgetConsumed = () => {
  const slots =
    Array.isArray(props.allSlotsState) && props.allSlotsState.length > 0
      ? props.allSlotsState
      : [props.slotData]

  const consumedFromSlots = slots.reduce((sum, slot) => {
    const entry = cfSwing02SlotGetEntryTaskFromSlot(slot)

    if (cfSwing02SlotIsEntryEndedForSlot(slot, entry)) {
      const occupied = cfSwing02SlotGetEntryBudgetOccupiedForSlot(slot, entry)
      return sum + Math.max(0, Number.isFinite(occupied) ? occupied : 0)
    }

    if (!entry) return sum

    const planned = cfSwing02SlotGetEntryPlannedAmountForTask(entry)
    if (Number.isFinite(planned) && planned > 0) {
      return sum + planned
    }

    // 兜底：若任务详情瞬时缺失，至少按已成交占用，避免额度瞬时归零
    const fallbackFilled = cfSwing02SlotGetEntryFilledForSlot(slot, entry)
    if (Number.isFinite(fallbackFilled) && fallbackFilled > 0) {
      return sum + fallbackFilled
    }

    return sum
  }, 0)

  // 面板统计值只反映已建仓占用；slot 聚合值还包含“未终态 entry 的预占额度”。
  // 这里取较大值，避免未成交 entry 把计划剩余额度错误显示为满额。
  const stats = props.planRealtimeStats || {}
  const consumedFromPlanStats = cfSwing02SlotIsByQuoteOrderModeLocal()
    ? parseFloat(stats.investedAmount)
    : parseFloat(stats.investedQty)
  if (Number.isFinite(consumedFromPlanStats) && consumedFromPlanStats >= 0) {
    return Math.max(consumedFromPlanStats, consumedFromSlots)
  }

  return consumedFromSlots
}

const cfSwing02SlotGetCfLimitInfo = ({ isEntry, isAutoStrategy, editingTaskId = null }) => {
  if (isEntry) {
    const totalPlanAmount = parseFloat(props.planParams?.totalAmount || 0)
    const consumedEntryBudget = cfSwing02SlotGetEntryBudgetConsumed()
    const planOrderMode = cfSwing02SlotGetOrderModeLocal()
    const unit =
      planOrderMode === 'BY_QUOTE'
        ? 'U'
        : props.planParams?.symbol?.split('/')[0] ||
          tGlobal('plan.plan_slot_cfswing02.text.coin_name')

    const total = Number.isFinite(totalPlanAmount) ? totalPlanAmount : 0
    const consumedValue = Number.isFinite(consumedEntryBudget) ? consumedEntryBudget : 0

    return {
      type: 'ENTRY',
      label: tGlobal('plan.plan_slot_cfswing02.label.plan_remaining_balance'),
      total,
      remaining: Math.max(0, total - consumedValue),
      unit,
      warnThreshold: 0.0001,
    }
  }

  let limitQty = 0
  let displayTotal = 0
  const rs = props.slotData.realtime_state || {}
  const tasks = props.slotData.tasks || []

  if (isAutoStrategy) {
    const net = parseFloat(rs.net_qty || 0)
    if (Number.isFinite(net) && net > 0) {
      displayTotal = net
      limitQty = net
    } else {
      let entryFilled = parseFloat(rs.entry_filled || 0)
      if (!(Number.isFinite(entryFilled) && entryFilled > 0)) {
        entryFilled = cfSwing02SlotGetTaskFilledQtyLocal(entryTask.value)
      }
      if (!(Number.isFinite(entryFilled) && entryFilled > 0)) {
        entryFilled = parseFloat(props.slotData.amount || 0)
      }
      displayTotal = Number.isFinite(entryFilled) ? entryFilled : 0
      limitQty = displayTotal
    }
  } else {
    const net = parseFloat(rs.net_qty || 0)
    if (Number.isFinite(net)) {
      displayTotal = Math.max(0, net)
    } else {
      let slotEntryFilled = cfSwing02SlotGetTaskFilledQtyLocal(entryTask.value)
      let slotExitsFilled = 0
      tasks.forEach((t) => {
        if (
          !t ||
          t.task_id === entryTask.value?.task_id ||
          t.isPlaceholder ||
          t.params?.is_entry_order
        )
          return
        slotExitsFilled += cfSwing02SlotGetTaskFilledQtyLocal(t)
      })
      displayTotal = Math.max(0, slotEntryFilled - slotExitsFilled)
    }

    let pendingManualQty = 0
    const activeStatuses = [
      'EX_WAITING',
      'WAITING_DISPATCH',
      'PENDING',
      'WAITING',
      'RUNNING',
      'SETTLING',
      'PAUSED',
    ]
    tasks.forEach((t) => {
      if (
        !t ||
        t.isPlaceholder ||
        t.task_id === editingTaskId ||
        t.params?.is_entry_order ||
        t.params?._is_automated
      )
        return
      const status = cfSwing02SlotGetTaskStatusLocal(t)
      if (!activeStatuses.includes(status)) return

      let totalPlan = 0
      if (t.strategy_name === 'wick') {
        const s1 = parseFloat(t.params?.s1_amount || 0)
        if (cfSwing02SlotAsBool(t.params?.s1_enable)) totalPlan += s1
      } else {
        totalPlan = parseFloat(t.params?.amount || 0)
      }
      const filledManual = cfSwing02SlotGetTaskFilledQtyLocal(t)
      pendingManualQty += Math.max(
        0,
        (Number.isFinite(totalPlan) ? totalPlan : 0) -
          (Number.isFinite(filledManual) ? filledManual : 0),
      )
    })

    limitQty = Math.max(0, displayTotal - pendingManualQty)
  }

  const sym = props.planParams?.symbol || ''
  const unit = sym.split('/')[0] || tGlobal('plan.plan_slot_cfswing02.text.coin_name')
  return {
    type: 'EXIT',
    label: tGlobal('plan.plan_slot_cfswing02.label.available_positions_remaining'),
    total: parseFloat((Number.isFinite(displayTotal) ? displayTotal : 0).toFixed(6)),
    remaining: parseFloat((Number.isFinite(limitQty) ? limitQty : 0).toFixed(6)),
    unit,
    warnThreshold: 0.0001,
  }
}

const cfSwing02SlotBuildCfWickConstraints = ({ isEntry, limitInfo }) => {
  const isLongPlan = props.planParams?.direction === 'OPEN_LONG'
  const maxAmt = limitInfo?.remaining
  if (isEntry) {
    return {
      forceS1Enable: false,
      forceS2Enable: true,
      lockS1: true,
      lockS2: true,
      lockS2Sub: true,
      forceScenario: isLongPlan ? 'DIP' : 'PUMP',
      lockScenario: true,
      maxAmount: maxAmt,
    }
  }
  return {
    forceS1Enable: true,
    forceS2Enable: false,
    lockS1: true,
    lockS2: true,
    lockS1Sub: true,
    forceScenario: isLongPlan ? 'PUMP' : 'DIP',
    lockScenario: true,
    maxAmount: maxAmt,
    forceAmount: maxAmt,
    highlightAmount: true,
  }
}

const cfSwing02SlotBuildCfSlotMeta = ({ taskIndex = 0, taskData = null, forceType = null }) => {
  const strategyName = forceType === 'ENTRY' ? 'entry' : taskData?.strategy_name || ''
  const normalizedStrategyName = String(strategyName || '').toLowerCase()
  const taskParams = taskData?.params || {}
  const actionFromTask = String(taskParams.action || taskData?.action || '').toUpperCase()
  const trayKindFromTask = taskParams?.[TRAY_FIELD.kind] ?? taskData?.[TRAY_FIELD.kind]
  const trayIndexFromTaskRaw = taskParams?.[TRAY_FIELD.taskIndex] ?? taskData?.[TRAY_FIELD.taskIndex]
  const trayIndexFromTask = Number.parseInt(trayIndexFromTaskRaw, 10)
  const isLongPlan = props.planParams?.direction === 'OPEN_LONG'
  const planSymbolRaw = String(props.planParams?.symbol || '')
    .trim()
    .toUpperCase()
  const planSymbolParts = planSymbolRaw.split('/')
  const symbolBase = (planSymbolParts[0] || '').trim()
  const symbolQuote = String(
    planSymbolParts[1] ||
      props.planParams?.quote_currency ||
      props.planParams?.quoteCurrency ||
      '',
  )
    .trim()
    .toUpperCase()
  const symbolDexType = String(
    props.planParams?.hyperliquidDexType || props.planParams?.hyperliquid_dex_type || '',
  )
    .trim()
    .toLowerCase()
  const isEntry =
    forceType === 'ENTRY' ||
    trayKindFromTask === CF02_TRAY_KIND.entry ||
    (Number.isFinite(trayIndexFromTask) && trayIndexFromTask === 0) ||
    !!taskData?.is_entry_order ||
    cfSwing02SlotAsBool(taskParams?.is_entry_order) ||
    (!taskData && taskIndex === 0) ||
    (!taskData?._is_automated && strategyName === 'entry' && !trayKindFromTask)
  const isAutoStrategy = cfSwing02SlotAsBool(taskData?._is_automated ?? taskParams._is_automated)
  const isTpByStrategy =
    !isEntry &&
    isAutoStrategy &&
    actionFromTask === 'CLOSE' &&
    (normalizedStrategyName === 'limit_in_exchange' || normalizedStrategyName === 'cond')
  const isSL =
    !isEntry &&
    (cfSwing02SlotIsAnyTrayKind(trayKindFromTask, [CF02_TRAY_KIND.sl]) ||
      String(taskParams?._cf_special_slot || '').toLowerCase() === 'sl')
  const isTP =
    !isEntry &&
    !isSL &&
    (cfSwing02SlotIsAnyTrayKind(trayKindFromTask, [CF02_TRAY_KIND.tp]) ||
      isTpByStrategy)
  const isBE = !isEntry && isAutoStrategy && strategyName === 'break_even'
  const isWick = !isEntry && normalizedStrategyName === 'wick'
  const isManualClose = !isEntry && !isSL && !isTP && !isBE
  const tpPreferredStrategy =
    normalizedStrategyName === 'cond' || cfSwing02SlotTpMode.value === 'cond'
      ? 'cond'
      : 'limit_in_exchange'
  const trayKind = isEntry
    ? CF02_TRAY_KIND.entry
    : isSL
      ? CF02_TRAY_KIND.sl
      : isTP
        ? CF02_TRAY_KIND.tp
        : isBE
          ? CF02_TRAY_KIND.be
          : CF02_TRAY_KIND.manual
  const trayIndex = isEntry
    ? 0
    : isSL
      ? 1
      : isTP
        ? 2
        : isBE
          ? 3
          : Number.parseInt(
              taskData?.params?.[TRAY_FIELD.taskIndex] ??
                taskData?.[TRAY_FIELD.taskIndex] ??
                taskIndex ??
                101,
              10,
            )

  const allowedStrategies = isEntry
    ? ['chase', 'limit_in_exchange', 'ladder', 'cond', 'twap', 'twbp', 'trail', 'btd', 'signal', 'wick', 'manual_entry']
    : isSL
      ? ['cond']
      : isTP
        ? ['limit_in_exchange', 'cond']
        : isBE
          ? ['break_even']
          : isWick
            ? ['wick']
            : [
                'chase',
                'limit_in_exchange',
                'cond',
                'break_even',
                'twap',
                'twbp',
                'trail',
                'btd',
                'signal',
                'wick',
                'manual_exit',
              ]

  const readOnlyFields = []
  if (isEntry) {
    readOnlyFields.push('marketType', 'futuresAction', 'symbol', 'futuresSide', 'orderMode')
  } else if (isSL) {
    readOnlyFields.push(
      'marketType',
      'futuresAction',
      'symbol',
      'futuresSide',
      'orderMode',
      'amount',
      'triggerPriceRef',
      'triggerPrice',
      'triggerCondition',
      'orderType',
      'orderPrice',
      'timeInForce',
    )
  } else if (isTP) {
    readOnlyFields.push(
      'marketType',
      'futuresAction',
      'symbol',
      'futuresSide',
      'orderMode',
      'amount',
      'triggerPrice',
      'triggerCondition',
    )
    if (tpPreferredStrategy === 'cond') {
      readOnlyFields.push('triggerPriceRef', 'orderType', 'orderPrice', 'timeInForce')
    } else {
      readOnlyFields.push('limitPrice', 'timeInForce', 'limitExecutionMode')
    }
  } else if (isBE) {
    readOnlyFields.push('symbol', 'closeSide', 'amountType', 'amount', 'triggerType')
  } else if (isManualClose) {
    readOnlyFields.push(
      'marketType',
      'futuresAction',
      'symbol',
      'futuresSide',
      'orderMode',
      'closeSide',
    )
  }

  const limitInfo = cfSwing02SlotGetCfLimitInfo({
    isEntry,
    isAutoStrategy,
    editingTaskId: taskData?.task_id || null,
  })

  const totalDigits = limitInfo.type === 'ENTRY' ? 2 : 4
  const entryPrice = Number.isFinite(avgEntryPriceForAlias.value)
    ? avgEntryPriceForAlias.value
    : parseFloat(taskData?.entryPrice || 0)
  const tpTriggerPriceRaw = cfSwing02SlotResolveTpTriggerPrice(entryPrice)
  const tpTriggerPrice = tpTriggerPriceRaw > 0 ? parseFloat(tpTriggerPriceRaw.toPrecision(6)) : 0
  const slTriggerPriceRaw = cfSwing02SlotResolveSlTriggerPrice(entryPrice)
  const slTriggerPrice = slTriggerPriceRaw > 0 ? parseFloat(slTriggerPriceRaw.toPrecision(6)) : 0
  const autoTpPrice = tpTriggerPrice > 0 ? tpTriggerPrice : undefined
  const preferredStrategy = isEntry
    ? 'chase'
    : isSL
      ? 'cond'
      : isTP
        ? tpPreferredStrategy
        : isBE
          ? 'break_even'
          : isWick
            ? 'wick'
            : 'chase'
  const taskStrategyName = String(taskData?.strategy_name || '')
    .trim()
    .toLowerCase()
  const resolvedPreferredStrategy = allowedStrategies.includes(taskStrategyName)
    ? taskStrategyName
    : resolvePlanSubTaskDefaultConfigPage({
        planScopeKey: props.planType,
        trayKind,
        allowedStrategies,
        fallbackStrategy: preferredStrategy,
      })
  const configTitle = isEntry
    ? tGlobal('plan.plan_slot_cfswing02.tooltip.is_entry', { p0: props.slotData.index })
    : isSL
      ? tGlobal('plan.plan_slot_cfswing02.tooltip.is_sl', { p0: props.slotData.index })
      : isTP
        ? tGlobal('plan.plan_slot_cfswing02.tooltip.is_tp', { p0: props.slotData.index })
        : isBE
          ? tGlobal('plan.plan_slot_cfswing02.tooltip.is_be', { p0: props.slotData.index })
          : isWick
            ? tGlobal('plan.plan_slot_cfswing02.text.is_wick', { p0: props.slotData.index })
            : tGlobal('plan.plan_slot_cfswing02.text.chicken_feet_position_param0_manual_closing', {
                p0: props.slotData.index,
              })

  return {
    marketType: 'FUTURES',
    strategy_name: resolvedPreferredStrategy,
    futuresAction: isEntry ? 'OPEN' : 'CLOSE',
    futuresSide: isEntry ? (isLongPlan ? 'BUY' : 'SELL') : isLongPlan ? 'SELL' : 'BUY',
    orderMode: isEntry ? cfSwing02SlotGetOrderModeLocal() || 'BY_QUOTE' : 'BY_BASE',
    symbol: symbolBase,
    quote_currency: symbolQuote,
    ...(symbolDexType
      ? {
          hyperliquidDexType: symbolDexType,
          hyperliquid_dex_type: symbolDexType,
        }
      : {}),
    closeSide: isLongPlan ? 'LONG' : 'SHORT',
    beCloseSide: isLongPlan ? 'LONG' : 'SHORT',
    ...(isBE
      ? {
          beExecutionType: props.planParams?.beExecutionMethod || 'MARKET_MONITOR',
          bePremiumType: props.planParams?.bePremiumType || 'DEFAULT_USDT',
          bePremiumRate: props.planParams?.bePremiumRate ?? 0.05,
          beTriggerType: 'ROI',
          beAmountType: 'COIN',
        }
      : {}),
    ...(isSL
      ? {
          side: isLongPlan ? 'SELL' : 'BUY',
          triggerPriceRef: 'MARK',
          triggerPrice: slTriggerPrice,
          triggerCondition: isLongPlan ? '<=' : '>=',
          orderType: 'MARKET',
          orderPrice: 0,
          timeInForce: 'GTC',
          limitExecutionMode: 'LIMIT',
          _cf_special_slot: 'sl',
        }
      : {}),
    ...(isTP && tpPreferredStrategy === 'cond'
      ? {
          side: isLongPlan ? 'SELL' : 'BUY',
          triggerPriceRef: 'LAST',
          triggerPrice: tpTriggerPrice,
          triggerCondition: isLongPlan ? '>=' : '<=',
          orderType: 'MARKET',
          orderPrice: 0,
          timeInForce: 'GTC',
          limitExecutionMode: 'LIMIT',
        }
      : {}),
    ...(isTP && tpPreferredStrategy !== 'cond'
      ? {
          limitPrice: autoTpPrice || 0,
          timeInForce: 'GTC',
          limitExecutionMode: 'LIMIT',
          triggerPrice: 0,
          triggerCondition: isLongPlan ? '>=' : '<=',
        }
      : {}),
    ...(limitInfo?.type === 'EXIT'
      ? {
          amount: limitInfo.remaining,
        }
      : {}),
    ...(isManualClose && Number.isFinite(entryPrice) && entryPrice > 0
      ? {
          _manualEntryAvgPrice: entryPrice,
        }
      : {}),
    _configTitle: configTitle,
    _headerMeta: {
      mode: 'LIMIT',
      rows: [
        {
          label: limitInfo.label,
          value: Number.isFinite(limitInfo.remaining)
            ? Number(limitInfo.remaining.toFixed(totalDigits))
            : 0,
          total: Number.isFinite(limitInfo.total)
            ? Number(limitInfo.total.toFixed(totalDigits))
            : 0,
          unit: limitInfo.unit,
          warn: limitInfo.remaining < (limitInfo.warnThreshold || 0),
        },
      ],
    },
    _preferredStrategy: resolvedPreferredStrategy,
    _limitInfo: limitInfo,
    _allowedStrategies: allowedStrategies,
    _readOnlyFields: [...readOnlyFields, 'instant'],
    instant: false,
    _allowManualEntry: isEntry,
    _allowManualExit: isManualClose,
    _wickConstraints: cfSwing02SlotBuildCfWickConstraints({ isEntry, limitInfo }),
    _trayMeta: {
      [TRAY_FIELD.slotIndex]: props.slotData.index,
      [TRAY_FIELD.taskIndex]: trayIndex,
      [TRAY_FIELD.kind]: trayKind,
    },
    [TRAY_FIELD.slotIndex]: props.slotData.index,
    [TRAY_FIELD.taskIndex]: trayIndex,
    [TRAY_FIELD.kind]: trayKind,
  }
}

const cfSwing02SlotHandleLock = () => {
  if (isSlotFullyClosed.value) return
  emit('lock-toggle', { slotIndex: props.slotData.index })
}

const cfSwing02SlotHandleAutoCloseOrdersToggle = () => {
  if (isAutoCloseOrdersToggleDisabled.value) return
  if (props.slotData.isLocked) {
    triggerUnlockHint()
    return
  }
  emit('toggle-auto-close-orders', {
    slotIndex: props.slotData.index,
    nextPaused: !isAutoCloseOrdersPaused.value,
  })
}

const cfSwing02SlotHandleMassClose = (mode) => {
  if (!cfSwing02SlotShouldShowHeaderCloseButtons.value) return
  if (cfSwing02SlotHeaderCloseDisabled.value) return
  emit('slot-mass-close', {
    slotIndex: props.slotData.index,
    mode,
  })
}

const cfSwing02SlotHandleAddTask = () => {
  if (props.isPlanTerminal) return
  if (!isEntryEnded.value) return
  emit('add-task', {
    slotIndex: props.slotData.index,
    trayKind: CF02_TRAY_KIND.manual,
    placeholderStrategy: 'placeholder',
    minTaskIndex: 101,
    bootstrapCount: 1,
  })
}

const cfSwing02SlotHandleBodyClick = (task, taskIndex) => {
  if (props.isPlanTerminal) return
  if (props.isOptimisticPlan) return
  if (props.isSeqDisabled) return
  if (isTrayFilledTask(task)) return
  if (props.slotData.isLocked) {
    triggerUnlockHint()
    return
  }

  const passedIndex = Number.parseInt(taskIndex, 10)
  const realIndex = Number.isFinite(passedIndex) && passedIndex >= 0
    ? passedIndex
    : cfSwing02SlotGetRealTaskIndex(task)

  if (task.isPlaceholder) {
    // 传递 taskData 以便 App.vue 能识别是 alert 还是 chase 等默认值
    emit('configure-slot', {
      slotIndex: props.slotData.index,
      taskIndex: realIndex,
      taskData: task,
      slotMeta: cfSwing02SlotBuildCfSlotMeta({ taskIndex: realIndex, taskData: task }),
    })
  }
}

/* 修改开始：重构 cfSwing02SlotHandleRemoveTask，增加 DRAFT 阶段的重置逻辑 */
const cfSwing02SlotHandleRemoveTask = async (task) => {
  if (props.isPlanTerminal) return
  if (isTrayFilledTask(task)) return
  if (props.slotData.isLocked) {
    triggerUnlockHint()
    return
  }

  const taskId = task?.task_id
  const realIndex = props.slotData.tasks.findIndex((t) => t === task || t.task_id === taskId)

  if (realIndex !== -1 || taskId) {
    emit('remove-task', {
      slotIndex: props.slotData.index,
      taskIndex: realIndex,
      taskId,
    })
  }
}

const cfSwing02SlotHandleRemoveSlot = () => {
  if (props.isPlanTerminal) return
  if (props.slotData.isLocked) {
    triggerUnlockHint()
    return
  }
  emit('remove-slot', { slotIndex: props.slotData.index })
}

const cfSwing02SlotHandleEntrySubSlotClick = async () => {
  if (props.isPlanTerminal) return
  if (props.isOptimisticPlan) return
  if (isTrayFilledTask(cfSwing02SlotEntryTrayPlaceholder.value)) return
  if (props.slotData.isLocked) {
    triggerUnlockHint()
    return
  }
  if (props.isSeqDisabled) return
  if (!paramLocked.value) {
    const committed = await cfSwing02SlotCommitParamPayload(false)
    if (!committed) return
  }
  emit('configure-slot', {
    slotIndex: props.slotData.index,
    taskIndex: 0,
    slotMeta: cfSwing02SlotBuildCfSlotMeta({ taskIndex: 0, forceType: 'ENTRY' }),
  })
}

// ============================
// CFswing02 子卡槽展开状态记忆（SL / TP / BE）
// 目标：补发导致 task_id 变化后，仍继承同卡槽的展开/折叠状态
// ============================
const CFSWING02_SUBSLOT_TYPES = ['sl', 'tp', 'be']

const cfSwing02SlotSubSlotExpandStorageKey = computed(() => {
  const slotIndex = props.slotData?.index
  const planKey = String(props.planId || props.planType || '').trim()
  if (!planKey || slotIndex === undefined || slotIndex === null) return ''
  return `cfswing02_subslot_expand:${planKey}:slot:${slotIndex}`
})

const cfSwing02SlotNormalizeSubSlotExpandState = (raw) => {
  const base = { sl: false, tp: false, be: false }
  if (!raw || typeof raw !== 'object') return base
  return {
    sl: !!raw.sl,
    tp: !!raw.tp,
    be: !!raw.be,
  }
}

const cfSwing02SlotSubSlotExpandState = ref(cfSwing02SlotNormalizeSubSlotExpandState(null))

const cfSwing02SlotReadSubSlotExpandState = (storageKey) => {
  if (!storageKey) return null
  try {
    const raw = localStorage.getItem(storageKey)
    if (!raw) return null
    const parsed = JSON.parse(raw)
    return cfSwing02SlotNormalizeSubSlotExpandState(parsed)
  } catch {
    return null
  }
}

const cfSwing02SlotPersistSubSlotExpandState = (storageKey, state) => {
  if (!storageKey) return
  try {
    localStorage.setItem(
      storageKey,
      JSON.stringify(cfSwing02SlotNormalizeSubSlotExpandState(state)),
    )
  } catch {
    //
  }
}

const cfSwing02SlotNormalizeSubSlotType = (slotType) => {
  const normalized = String(slotType || '')
    .trim()
    .toLowerCase()
  return CFSWING02_SUBSLOT_TYPES.includes(normalized) ? normalized : ''
}

const cfSwing02SlotGetSubSlotTaskId = (slotType) => {
  const normalized = cfSwing02SlotNormalizeSubSlotType(slotType)
  if (normalized === 'sl') return String(slTask.value?.task_id || '').trim()
  if (normalized === 'tp') return String(tpTask.value?.task_id || '').trim()
  if (normalized === 'be') return String(beTask.value?.task_id || '').trim()
  return ''
}

const cfSwing02SlotHasRealTaskId = (taskId) => {
  const normalized = String(taskId || '').trim()
  if (!normalized) return false
  const tasks = props.slotData.tasks || []
  return tasks.some((t) => String(t?.task_id || '').trim() === normalized)
}

const cfSwing02SlotSetSubSlotExpandState = (slotType, expanded) => {
  const normalized = cfSwing02SlotNormalizeSubSlotType(slotType)
  if (!normalized) return
  const nextState = {
    ...cfSwing02SlotSubSlotExpandState.value,
    [normalized]: !!expanded,
  }
  cfSwing02SlotSubSlotExpandState.value = nextState
  cfSwing02SlotPersistSubSlotExpandState(cfSwing02SlotSubSlotExpandStorageKey.value, nextState)
}

const cfSwing02SlotApplySubSlotExpandToTask = (slotType, taskId, retries = 5) => {
  const normalizedType = cfSwing02SlotNormalizeSubSlotType(slotType)
  const normalizedTaskId = String(taskId || '').trim()
  if (!normalizedType || !normalizedTaskId) return
  if (cfSwing02SlotGetSubSlotTaskId(normalizedType) !== normalizedTaskId) return

  const shouldExpand = !!cfSwing02SlotSubSlotExpandState.value[normalizedType]
  setTaskExpanded(normalizedTaskId, shouldExpand)

  if (retries <= 0) return
  const isApplied = expandedTaskIds.value.has(normalizedTaskId) === shouldExpand
  if (isApplied) return

  setTimeout(() => {
    cfSwing02SlotApplySubSlotExpandToTask(normalizedType, normalizedTaskId, retries - 1)
  }, 30)
}

const cfSwing02SlotHandleSubSlotToggleExpand = (slotType, taskId) => {
  const normalizedTaskId = String(taskId || '').trim()
  if (!normalizedTaskId) return
  // 仅真实任务参与记忆，避免占位态污染偏好。
  if (!cfSwing02SlotHasRealTaskId(normalizedTaskId)) return

  toggleTaskExpand(normalizedTaskId)
  nextTick(() => {
    const expanded = expandedTaskIds.value.has(normalizedTaskId)
    cfSwing02SlotSetSubSlotExpandState(slotType, expanded)
  })
}

watch(
  () => cfSwing02SlotSubSlotExpandStorageKey.value,
  (newKey, oldKey) => {
    const stored = cfSwing02SlotReadSubSlotExpandState(newKey)
    if (stored) {
      cfSwing02SlotSubSlotExpandState.value = stored
    } else if (oldKey && newKey) {
      cfSwing02SlotPersistSubSlotExpandState(newKey, cfSwing02SlotSubSlotExpandState.value)
    } else {
      // 首次无持久化时，从当前可见任务推断一次初值
      const inferred = {
        ...cfSwing02SlotSubSlotExpandState.value,
      }
      CFSWING02_SUBSLOT_TYPES.forEach((slotType) => {
        const id = cfSwing02SlotGetSubSlotTaskId(slotType)
        if (!id) return
        inferred[slotType] = expandedTaskIds.value.has(id)
      })
      cfSwing02SlotSubSlotExpandState.value = cfSwing02SlotNormalizeSubSlotExpandState(inferred)
    }

    nextTick(() => {
      CFSWING02_SUBSLOT_TYPES.forEach((slotType) => {
        const id = cfSwing02SlotGetSubSlotTaskId(slotType)
        if (!id) return
        cfSwing02SlotApplySubSlotExpandToTask(slotType, id)
      })
    })
  },
  { immediate: true },
)

const cfSwing02SlotWatchSubSlotTaskIdChange = (slotType, taskIdGetter) => {
  watch(
    () => String(taskIdGetter() || '').trim(),
    (newId, oldId) => {
      if (!isCfSwing02.value) return
      const normalizedNewId = String(newId || '').trim()
      const normalizedOldId = String(oldId || '').trim()
      if (!normalizedNewId || normalizedNewId === normalizedOldId) return
      cfSwing02SlotApplySubSlotExpandToTask(slotType, normalizedNewId)
    },
    { immediate: true },
  )
}

cfSwing02SlotWatchSubSlotTaskIdChange('sl', () => slTask.value?.task_id)
cfSwing02SlotWatchSubSlotTaskIdChange('tp', () => tpTask.value?.task_id)
cfSwing02SlotWatchSubSlotTaskIdChange('be', () => beTask.value?.task_id)

watch(
  () => entryTask.value?.status,
  (newStatus) => {
    // 仅针对 鸡爪策略 (CFswing02)
    if (!isCfSwing02.value) return
    if (props.isPlanTerminal) return

    // 只有当建仓单进入结束态时，才允许后续卡槽/手动平仓区逻辑
    if (!ENTRY_TERMINAL_STATUSES.includes(newStatus)) return
    if (hasSeededInitialManualPlaceholder.value) return

    const tasks = props.slotData.tasks || []
    const hasManualExit = tasks.some(
      (t) =>
        !t.isPlaceholder &&
        t.task_id !== entryTask.value?.task_id &&
        cfSwing02SlotIsManualAreaTask(t) &&
        !t.params?._is_automated,
    )
    const hasManualPlaceholder = tasks.some(
      (t) => t.isPlaceholder && cfSwing02SlotIsManualAreaTask(t),
    )

    if (hasManualExit || hasManualPlaceholder) {
      hasSeededInitialManualPlaceholder.value = true
      cfSwing02SlotWriteSeedFlag(true)
      return
    }

    // 仅首次补齐一个手动平仓空槽，后续允许用户删到 0 个。
    setTimeout(() => {
      emit('add-task', {
        slotIndex: props.slotData.index,
        trayKind: CF02_TRAY_KIND.manual,
        placeholderStrategy: 'placeholder',
        minTaskIndex: 101,
        bootstrapCount: 1,
      })
      hasSeededInitialManualPlaceholder.value = true
      cfSwing02SlotWriteSeedFlag(true)
    }, 200)
  },
  { immediate: true },
)

watch(
  [() => props.planId, () => props.slotData.index],
  () => {
    hasSeededInitialManualPlaceholder.value = cfSwing02SlotReadSeedFlag()
    hasAutoAliasInjected.value = false
    hasAutoCloseAliasInjected.value = false
    hasAutoCollapsedAfterClose.value = false
    isManualAreaVisible.value = false
    cfSwing02SlotClearAutoCollapseAfterCloseTimer()
    cfSwing02SlotClearManualAreaRevealTimer()
  },
  { immediate: true },
)

watch(
  [() => isSlotFullyClosed.value, () => props.slotData.isLocked],
  ([closed, locked]) => {
    if (!closed || props.isPlanTerminal) return
    if (!locked) {
      emit('lock-toggle', {
        slotIndex: props.slotData.index,
        forceLocked: true,
        silent: true,
      })
    }
  },
  { immediate: true },
)

watch(
  () => isEntryEnded.value,
  (ended) => {
    cfSwing02SlotClearManualAreaRevealTimer()
    if (!ended) {
      isManualAreaVisible.value = false
      return
    }

    manualAreaRevealTimer = setTimeout(() => {
      manualAreaRevealTimer = null
      if (!isEntryEnded.value) return
      isManualAreaVisible.value = true
    }, 500)
  },
  { immediate: true },
)

watch(
  () => props.slotData.title,
  (title) => {
    if (String(title || '').trim()) {
      hasAutoAliasInjected.value = true
    }
  },
  { immediate: true },
)

watch(
  [() => isEntryAliasReady.value, () => entryAliasText.value, isPlanSlotAutoAliasEnabled],
  ([ready, aliasText, enabled]) => {
    if (!enabled) return
    if (!ready) return
    if (hasAutoAliasInjected.value) return
    if (String(props.slotData.title || '').trim()) return
    if (!String(aliasText || '').trim()) return
    hasAutoAliasInjected.value = true
    emit('update-slot-title', {
      slotIndex: props.slotData.index,
      title: aliasText,
      autoGenerated: true,
    })
  },
  { immediate: true },
)

watch(
  [() => isSlotFullyClosed.value, isPlanSlotAutoAliasEnabled],
  ([closed, enabled]) => {
    if (!enabled) return
    if (!closed) {
      hasAutoCloseAliasInjected.value = false
      cfSwing02SlotClearAutoCollapseAfterCloseTimer()
      return
    }
    if (hasAutoCloseAliasInjected.value) return
    if (String(props.slotData.title || '').trim() && props.slotData.title_auto !== true) return

    const nextCloseAliasText = closeAliasText.value
    hasAutoAliasInjected.value = true
    hasAutoCloseAliasInjected.value = true
    if (String(props.slotData.title || '').trim() === nextCloseAliasText) return
    emit('update-slot-title', {
      slotIndex: props.slotData.index,
      title: nextCloseAliasText,
      autoGenerated: true,
    })
  },
  { immediate: true },
)

watch(
  () => isSlotFullyClosed.value,
  (closed) => {
    if (!closed) {
      cfSwing02SlotClearAutoCollapseAfterCloseTimer()
      return
    }
    if (hasAutoCollapsedAfterClose.value) return

    cfSwing02SlotClearAutoCollapseAfterCloseTimer()
    autoCollapseAfterCloseTimer = setTimeout(() => {
      autoCollapseAfterCloseTimer = null
      hasAutoCollapsedAfterClose.value = true
      if (!isSlotFullyClosed.value) return
      if (isExpanded.value) {
        toggleExpand()
      }
    }, 30000)
  },
  { immediate: true },
)

// 判断是否为视觉上的“空槽位”（无任务或仅有占位符）
useCfSwingMergeAutoAlias(() => ({
  slot: props.slotData,
  entryId: entryTask.value?.task_id,
  ready: isEntryAliasReady.value,
  enabled: isPlanSlotAutoAliasEnabled.value,
  aliasText: isSlotFullyClosed.value ? closeAliasText.value : entryAliasText.value,
}), emit)

const isSlotEmpty = computed(() => {
  if (!props.slotData.tasks || props.slotData.tasks.length === 0) return true
  // 只要有一个是非 placeholder 的实任务，就不算空
  return props.slotData.tasks.every((t) => t.isPlaceholder)
})
</script>

<template>
  <PlanSlotBase
    :class="{ 'linked-highlight-gold': isControlTargetHighlighted }"
    :isLocked="slotData.isLocked"
    :isExpanded="isExpanded"
    :isPlanTerminal="isPlanTerminal"
    :statsPanelVisible="isCfSwing02 && isStatsPanelOpen"
    :aliasEnabled="true"
    :aliasTitle="slotData.title || ''"
    :aliasSlotIndex="slotData.index"
    @toggle-expand="toggleExpand"
    @update-slot-title="emit('update-slot-title', $event)"
  >
    <template #header-left>
      <PlanSlotDispatchButton :plan-id="planId" :slot-data="slotData"
        :disabled="isPlanStopping || isPlanTerminal || isOptimisticPlan || Boolean(activeContext)" />
      <span class="slot-index">{{ slotLabel }}</span>
    </template>
    <template #header-right>
      <span v-if="slotData.title" class="slot-title-tag">{{ slotData.title }}</span>
      <button
        v-if="cfSwing02SlotShouldShowHeaderCloseButtons"
        class="slot-header-chip-btn"
        :class="{
          'is-active': cfSwing02SlotManualCloseMode === 'CHASE',
          'is-hover-sync': cfSwing02SlotHeaderHoverCloseMode === 'CHASE',
        }"
        :title="$t('plan.plan_slot_cfswing02.tooltip.slot_chase_close')"
        :disabled="cfSwing02SlotHeaderCloseDisabled"
        @click.stop="cfSwing02SlotHandleMassClose('CHASE')"
      >
        {{ $t('plan.plan_slot_cfswing02.text.slot_chase_close') }}
      </button>
      <button
        v-if="cfSwing02SlotShouldShowHeaderCloseButtons"
        class="slot-header-chip-btn"
        :class="{
          'is-active': cfSwing02SlotManualCloseMode === 'MARKET',
          'is-hover-sync': cfSwing02SlotHeaderHoverCloseMode === 'MARKET',
        }"
        :title="$t('plan.plan_slot_cfswing02.tooltip.slot_market_close')"
        :disabled="cfSwing02SlotHeaderCloseDisabled"
        @click.stop="cfSwing02SlotHandleMassClose('MARKET')"
      >
        {{ $t('plan.plan_slot_cfswing02.text.slot_market_close') }}
      </button>
    </template>

    <template #action-stats-toggle>
      <button
        v-if="isCfSwing02"
        class="slot-action-btn stats-toggle-btn"
        :class="{ active: isStatsPanelOpen }"
        @click.stop="isStatsPanelOpen = !isStatsPanelOpen"
        :title="$t('plan.plan_slot_cfswing02.tooltip.view_position_statistics')"
      >
        <SlotIconStatsToggle />
      </button>
    </template>

    <template #action-auto-close-toggle>
      <button
        v-if="isCfSwing02"
        class="slot-action-btn auto-close-orders-toggle-btn"
        :class="{ active: isAutoCloseOrdersPaused }"
        :disabled="isAutoCloseOrdersToggleDisabled"
        @click.stop="cfSwing02SlotHandleAutoCloseOrdersToggle"
        :title="
          isAutoCloseOrdersPaused
            ? $t('plan.plan_slot_cfswing02.tooltip.resume_auto_close_orders')
            : $t('plan.plan_slot_cfswing02.tooltip.pause_auto_close_orders')
        "
      >
        <svg
          class="slot-auto-close-icon"
          viewBox="0 0 16 16"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
          aria-hidden="true"
          focusable="false"
        >
          <path class="slot-auto-close-body" d="M8 1.7V3.3" />
          <path
            class="slot-auto-close-body"
            d="M4.25 4.1H11.75C12.94 4.1 13.9 5.06 13.9 6.25V10.05C13.9 11.24 12.94 12.2 11.75 12.2H4.25C3.06 12.2 2.1 11.24 2.1 10.05V6.25C2.1 5.06 3.06 4.1 4.25 4.1Z"
          />
          <circle class="slot-auto-close-eye" cx="5.8" cy="8.15" r="1.12" />
          <circle class="slot-auto-close-eye" cx="10.2" cy="8.15" r="1.12" />
          <line
            v-if="isAutoCloseOrdersPaused"
            class="slot-auto-close-slash"
            x1="2.55"
            y1="12.85"
            x2="13.45"
            y2="3.15"
          />
        </svg>
      </button>
    </template>

    <template #action-lock>
      <button
        v-if="isCfSwing02"
        class="slot-action-btn slot-action-btn--lock lock-btn"
        :title="
          isSlotFullyClosed
            ? $t('plan.plan_slot_cfswing02.text.is_slot_fully_closed')
            : $t('plan.plan_slot_cfswing02.text.lock_slash_unlock_position')
        "
        @click.stop="cfSwing02SlotHandleLock"
      >
        <SlotIconLock :locked="slotData.isLocked" />
        <div v-if="showUnlockHint" class="slot-unlock-hint-bubble">
          {{ $t('plan.plan_slot_cfswing02.text.unlock_position_first') }}
        </div>
      </button>
    </template>

    <template #action-add>
      <button
        v-if="isCfSwing02 && isEntryEnded && !isPlanTerminal"
        class="slot-action-btn slot-action-btn--add add-btn"
        @click.stop="cfSwing02SlotHandleAddTask"
        :title="$t('plan.plan_slot_cfswing02.tooltip.add_task')"
      >
        <SlotIconAdd />
      </button>
    </template>

    <template #action-remove-slot>
      <button
        v-if="isCfSwing02 && isSlotEmpty && !entryTask && props.isLast"
        class="slot-action-btn slot-action-btn--remove remove-slot-btn"
        @click.stop="cfSwing02SlotHandleRemoveSlot"
      >
        <SlotIconRemove />
      </button>
    </template>

    <template #stats-panel>
      <div class="stat-grid-row">
        <div class="stat-item">
          <span class="stat-label">{{
            $t('plan.plan_slot_cfswing02.text.position_closing_progress')
          }}</span>
          <span class="stat-value">{{ slotStats.progressStr }}</span>
        </div>
        <div class="stat-item">
          <span class="stat-label"
            >{{ $t('plan.plan_slot_cfswing02.text.realized_profit_loss') }}
            <span class="eye-icon" @click="showRealizedPnl = !showRealizedPnl">👁</span></span
          >
          <span
            class="stat-value"
            :class="{
              'text-green': slotStats.realizedPnl > 0,
              'text-red': slotStats.realizedPnl < 0,
            }"
          >
            {{ showRealizedPnl ? slotStats.realizedPnl.toFixed(2) + ' U' : '***' }}
          </span>
        </div>
      </div>
      <div class="stat-grid-row">
        <div class="stat-item stat-item-paired">
          <div class="stat-mini-item">
            <span class="stat-label">{{ slotStats.avgLabel }}</span>
            <span class="stat-value">{{
              slotStats.avgEntry > 0 ? slotStats.avgEntry.toFixed(2) : '--'
            }}</span>
          </div>
          <div class="stat-mini-item stat-mini-item-cost">
            <span class="stat-label">{{ $t('plan.plan_slot_cfswing02.text.entry_cost') }}</span>
            <span class="stat-value">{{ slotCostDisplayText }}</span>
          </div>
        </div>
        <div class="stat-item">
          <span class="stat-label"
            >{{ $t('plan.plan_slot_cfswing02.text.unrealized_profit_loss') }}
            <span class="eye-icon" @click="showUnrealizedPnl = !showUnrealizedPnl">👁</span></span
          >
          <span class="stat-value">
            {{ showUnrealizedPnl ? slotStats.unrealizedPnl.toFixed(2) + ' U' : '***' }}
          </span>
        </div>
      </div>
    </template>
    <!-- CFswing02 SubSlots -->
    <div v-if="isCfSwing02" class="cf-subslot-container">
      <div class="subslot-rows">
        <div class="subslot-row">
          <div class="side-badge entry">ENTRY</div>
          <div class="content-area">
            <template v-if="entryTask">
              <TaskCard
                :task="entryTask"
                :class="getTaskClasses(entryTask)"
                :isExpanded="expandedTaskIds.has(entryTask.task_id)"
                :allTasks="activeContext ? {} : {}"
                :isSubSlot="true"
                :allowDelete="false"
                :force-cancelling-active="cfSwing02SlotPlanStoppingActive"
                @toggle-expand="toggleTaskExpand"
                @cancel-task="handleTaskCancel"
                @delete-entry="cfSwing02SlotHandleRemoveTask"
              >
                <template #header-right-actions>
                  <TaskCardAction_TwapForceFillRemaining :task="entryTask" />
                </template>
              </TaskCard>
            </template>
            <div
              v-else
              class="empty-slot-hint sub-empty"
              :class="[
                {
                  'disabled-placeholder':
                    isSeqDisabled ||
                    isOptimisticPlan ||
                    isTrayFilledTask(cfSwing02SlotEntryTrayPlaceholder),
                },
                { 'editing-glow': isEditingTask(0) },
              ]"
              :title="
                isTrayFilledTask(cfSwing02SlotEntryTrayPlaceholder)
                  ? cfSwing02SlotEntryPlaceholderText
                  : isOptimisticPlan
                  ? $t('plan.plan_slot_scaled.text.wait_backend_create_then_configure')
                  : ''
              "
              :style="isOptimisticPlan || isTrayFilledTask(cfSwing02SlotEntryTrayPlaceholder) ? 'pointer-events: none;' : ''"
              :data-tray-debug="getTrayDebugTextFromIndex(0)"
              @click="cfSwing02SlotHandleEntrySubSlotClick"
            >
              <span>{{ cfSwing02SlotEntryPlaceholderText }}</span>
            </div>
          </div>
        </div>

        <div v-if="!isSlotFullyClosed" class="subslot-param-row">
          <div class="subslot-param-shell" :class="{ 'is-param-locked': paramLocked }">
            <div class="subslot-param-grid">
              <div class="subslot-param-item grow-5">
                <div class="subslot-param-inline">
                  <span class="subslot-param-label">{{ cfSwing02SlotFirstParamLabelText }}</span>
                  <div class="subslot-primary-wrap">
                    <input
                      v-model="paramSlPrice"
                      class="subslot-param-input"
                      :class="{ 'subslot-param-input--with-inner': cfSwing02SlotShowPrimaryPercentSuffix }"
                      :readonly="paramLocked"
                      :placeholder="slPlaceholderText"
                      type="text"
                      inputmode="decimal"
                      autocomplete="off"
                      @keydown="cfSwing02SlotPreventInvalidNumericKey"
                      @input="cfSwing02SlotHandleParamInput('primary', $event)"
                    />
                    <span
                      v-if="cfSwing02SlotShowPrimaryPercentSuffix"
                      class="subslot-primary-inner"
                      >%</span
                    >
                  </div>
                </div>
              </div>
              <div class="subslot-param-item grow-5">
                <div class="subslot-param-inline">
                  <span class="subslot-param-label">{{
                    $t('plan.plan_slot_cfswing02.text.rr_ratio')
                  }}</span>
                  <div class="subslot-rr-wrap">
                    <div class="subslot-rr-combo">
                      <div class="subslot-rr-input-wrap">
                        <input
                          v-model="paramRrRatio"
                          class="subslot-param-input subslot-param-input--rr"
                          :readonly="paramLocked"
                          type="text"
                          inputmode="decimal"
                          autocomplete="off"
                          :placeholder="rrPlaceholderText"
                          @keydown="cfSwing02SlotPreventInvalidNumericKey"
                          @keydown.tab="cfSwing02SlotApplyDefaultRrByTab"
                          @input="cfSwing02SlotHandleParamInput('rr', $event)"
                        />
                        <span v-if="showRrSuffix" class="subslot-rr-inner">:1</span>
                      </div>
                      <div class="subslot-rr-stepper">
                        <button
                          type="button"
                          class="subslot-rr-step-btn"
                          :disabled="paramLocked"
                          @click="cfSwing02SlotAdjustRr(rrStep)"
                        >
                          +
                        </button>
                        <button
                          type="button"
                          class="subslot-rr-step-btn"
                          :disabled="paramLocked"
                          @click="cfSwing02SlotAdjustRr(-rrStep)"
                        >
                          <span class="subslot-rr-minus-text">-</span>
                        </button>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
              <div class="subslot-param-item grow-5">
                <div class="subslot-param-inline">
                  <span class="subslot-param-label">{{
                    $t('plan.plan_slot_cfswing02.text.be_risk_ratio')
                  }}</span>
                  <input
                    v-model="paramBeRiskRatio"
                    class="subslot-param-input"
                    :readonly="paramLocked"
                    :placeholder="bePlaceholderText"
                    type="text"
                    inputmode="decimal"
                    autocomplete="off"
                    @keydown="cfSwing02SlotPreventInvalidNumericKey"
                    @input="cfSwing02SlotHandleParamInput('be', $event)"
                  />
                </div>
              </div>
              <div class="subslot-param-item grow-1 lock-cell">
                <button
                  type="button"
                  class="subslot-param-lock-btn lock-hint-anchor"
                  :class="{ locked: paramLocked }"
                  :title="
                    paramLocked
                      ? $t('plan.plan_slot_cfswing02.tooltip.unlock_param_row')
                      : $t('plan.plan_slot_cfswing02.tooltip.lock_param_row')
                  "
                  @click="cfSwing02SlotToggleParamLock"
                >
                  <span v-if="cfSwing02SlotShouldShowParamLockHint" class="exclamation-icon">!</span>
                  <svg
                    v-if="paramLocked"
                    class="subslot-lock-icon"
                    viewBox="0 0 24 24"
                    fill="none"
                    xmlns="http://www.w3.org/2000/svg"
                  >
                    <rect
                      x="5"
                      y="11"
                      width="14"
                      height="10"
                      rx="2.5"
                      stroke="currentColor"
                      stroke-width="1.8"
                    />
                    <path
                      d="M8 11V8.3C8 6.1 9.8 4.3 12 4.3C14.2 4.3 16 6.1 16 8.3V11"
                      stroke="currentColor"
                      stroke-width="1.8"
                      stroke-linecap="round"
                    />
                  </svg>
                  <svg
                    v-else
                    class="subslot-lock-icon"
                    viewBox="0 0 24 24"
                    fill="none"
                    xmlns="http://www.w3.org/2000/svg"
                  >
                    <rect
                      x="5"
                      y="11"
                      width="14"
                      height="10"
                      rx="2.5"
                      stroke="currentColor"
                      stroke-width="1.8"
                    />
                    <path
                      d="M16 11V8.3C16 6.1 14.2 4.3 12 4.3C10.7 4.3 9.6 4.9 8.9 5.9"
                      stroke="currentColor"
                      stroke-width="1.8"
                      stroke-linecap="round"
                    />
                  </svg>
                </button>
              </div>
            </div>
          </div>
        </div>

        <template v-if="cfSwing02SlotIsTpBaselineMode">
          <div class="subslot-row" v-if="cfSwing02SlotShouldShowTpTray">
            <div class="side-badge tp">TP</div>
            <div class="content-area">
              <template v-if="tpTask">
                <TaskCard
                  :task="tpTask"
                  :class="getTaskClasses(tpTask)"
                  :isExpanded="expandedTaskIds.has(tpTask.task_id)"
                  :isSubSlot="true"
                  :force-cancelling-active="cfSwing02SlotPlanStoppingActive"
                  @toggle-expand="(taskId) => cfSwing02SlotHandleSubSlotToggleExpand('tp', taskId)"
                  @cancel-task="handleTaskCancel"
                  @delete-entry="cfSwing02SlotHandleRemoveTask"
                >
                  <template #header-right-actions>
                    <TaskCardAction_TwapForceFillRemaining :task="tpTask" />
                  </template>
                </TaskCard>
              </template>
              <CfSwingAutoOrderReplenishButton
                v-else
                :plan-id="planId"
                :slot-index="Number(slotData.index)"
                :tray-index="2"
                strategy="tp"
                :placeholder="cfSwing02SlotTpTrayPlaceholder"
                :disabled="cfSwing02SlotDisableAutoOrderReplenish"
              />
            </div>
          </div>

          <div class="subslot-row" v-if="cfSwing02SlotShouldShowSlTray">
            <div class="side-badge sl">SL</div>
            <div class="content-area">
              <template v-if="slTask">
                <TaskCard
                  :task="slTask"
                  :class="getTaskClasses(slTask)"
                  :isExpanded="expandedTaskIds.has(slTask.task_id)"
                  :isSubSlot="true"
                  :force-cancelling-active="cfSwing02SlotPlanStoppingActive"
                  @toggle-expand="(taskId) => cfSwing02SlotHandleSubSlotToggleExpand('sl', taskId)"
                  @cancel-task="handleTaskCancel"
                  @delete-entry="cfSwing02SlotHandleRemoveTask"
                >
                  <template #header-right-actions>
                    <TaskCardAction_TwapForceFillRemaining :task="slTask" />
                  </template>
                </TaskCard>
              </template>
              <CfSwingAutoOrderReplenishButton
                v-else
                :plan-id="planId"
                :slot-index="Number(slotData.index)"
                :tray-index="1"
                strategy="sl"
                :placeholder="cfSwing02SlotSlTrayPlaceholder"
                :disabled="cfSwing02SlotDisableAutoOrderReplenish"
              />
            </div>
          </div>
        </template>

        <template v-else>
          <div class="subslot-row" v-if="cfSwing02SlotShouldShowSlTray">
            <div class="side-badge sl">SL</div>
            <div class="content-area">
              <template v-if="slTask">
                <TaskCard
                  :task="slTask"
                  :class="getTaskClasses(slTask)"
                  :isExpanded="expandedTaskIds.has(slTask.task_id)"
                  :isSubSlot="true"
                  :force-cancelling-active="cfSwing02SlotPlanStoppingActive"
                  @toggle-expand="(taskId) => cfSwing02SlotHandleSubSlotToggleExpand('sl', taskId)"
                  @cancel-task="handleTaskCancel"
                  @delete-entry="cfSwing02SlotHandleRemoveTask"
                >
                  <template #header-right-actions>
                    <TaskCardAction_TwapForceFillRemaining :task="slTask" />
                  </template>
                </TaskCard>
              </template>
              <CfSwingAutoOrderReplenishButton
                v-else
                :plan-id="planId"
                :slot-index="Number(slotData.index)"
                :tray-index="1"
                strategy="sl"
                :placeholder="cfSwing02SlotSlTrayPlaceholder"
                :disabled="cfSwing02SlotDisableAutoOrderReplenish"
              />
            </div>
          </div>

          <div class="subslot-row" v-if="cfSwing02SlotShouldShowTpTray">
            <div class="side-badge tp">TP</div>
            <div class="content-area">
              <template v-if="tpTask">
                <TaskCard
                  :task="tpTask"
                  :class="getTaskClasses(tpTask)"
                  :isExpanded="expandedTaskIds.has(tpTask.task_id)"
                  :isSubSlot="true"
                  :force-cancelling-active="cfSwing02SlotPlanStoppingActive"
                  @toggle-expand="(taskId) => cfSwing02SlotHandleSubSlotToggleExpand('tp', taskId)"
                  @cancel-task="handleTaskCancel"
                  @delete-entry="cfSwing02SlotHandleRemoveTask"
                >
                  <template #header-right-actions>
                    <TaskCardAction_TwapForceFillRemaining :task="tpTask" />
                  </template>
                </TaskCard>
              </template>
              <CfSwingAutoOrderReplenishButton
                v-else
                :plan-id="planId"
                :slot-index="Number(slotData.index)"
                :tray-index="2"
                strategy="tp"
                :placeholder="cfSwing02SlotTpTrayPlaceholder"
                :disabled="cfSwing02SlotDisableAutoOrderReplenish"
              />
            </div>
          </div>
        </template>

        <div class="subslot-row" v-if="cfSwing02SlotShouldShowBeTray">
          <div class="side-badge be">BE</div>
          <div class="content-area">
            <template v-if="beTask">
              <TaskCard
                :task="beTask"
                :class="getTaskClasses(beTask)"
                :isExpanded="expandedTaskIds.has(beTask.task_id)"
                :isSubSlot="true"
                :force-cancelling-active="cfSwing02SlotPlanStoppingActive"
                @toggle-expand="(taskId) => cfSwing02SlotHandleSubSlotToggleExpand('be', taskId)"
                @cancel-task="handleTaskCancel"
                @delete-entry="cfSwing02SlotHandleRemoveTask"
              >
                <template #header-right-actions>
                  <TaskCardAction_TwapForceFillRemaining :task="beTask" />
                </template>
              </TaskCard>
            </template>
            <CfSwingAutoOrderReplenishButton
              v-else
              :plan-id="planId"
              :slot-index="Number(slotData.index)"
              :tray-index="3"
              strategy="break_even"
              :placeholder="cfSwing02SlotBeTrayPlaceholder"
              :disabled="cfSwing02SlotDisableAutoOrderReplenish"
            />
          </div>
        </div>
      </div>
    </div>

    <!-- Manual Tasks Area (CFswing02) -->
    <div v-if="isManualAreaVisible && sortedAllTasks.length > 0" class="manual-tasks-area">
      <template v-for="(task, i) in sortedAllTasks" :key="task._ui_key || task.task_id || i">
        <!-- 修改开始：增加外层容器以支持色带 -->
        <div class="manual-task-row">
          <!-- 内容区域 (如果有色带，添加 has-ribbon 类以增加左内边距) -->
          <div class="manual-task-content">
            <div
              v-if="task.isPlaceholder"
              class="empty-slot-hint"
              :class="{
                'editing-glow': cfSwing02SlotIsEditingManualPlaceholder(task),
                'disabled-placeholder': isOptimisticPlan || isTrayFilledTask(task),
              }"
              :title="
                isTrayFilledTask(task)
                  ? getTrayPlaceholderDisplayText(task, manualPlaceholderText)
                  : isOptimisticPlan
                  ? $t('plan.plan_slot_scaled.text.wait_backend_create_then_configure')
                  : ''
              "
              :style="isOptimisticPlan || isTrayFilledTask(task) ? 'pointer-events: none;' : ''"
              :data-tray-debug="cfSwing02SlotGetTrayDebugText(task)"
              @click="cfSwing02SlotHandleBodyClick(task, cfSwing02SlotGetRealTaskIndex(task))"
            >
              <span>{{ getTrayPlaceholderDisplayText(task, manualPlaceholderText) }}</span>

              <button
                v-if="!isTrayFilledTask(task)"
                class="remove-placeholder-btn"
                @click.stop="cfSwing02SlotHandleRemoveTask(task)"
              >
                <svg
                  xmlns="http://www.w3.org/2000/svg"
                  width="12"
                  height="12"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="2"
                >
                  <polyline points="3 6 5 6 21 6"></polyline>
                  <path
                    d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"
                  ></path>
                </svg>
              </button>
            </div>
            <TaskCard
              v-else
              :task="task"
              :class="getTaskClasses(task)"
              :isExpanded="expandedTaskIds.has(task.task_id)"
              :allowDelete="false"
              :isSubSlot="true"
              :isCpmAlertTask="false"
              :force-cancelling-active="cfSwing02SlotPlanStoppingActive"
              @toggle-expand="toggleTaskExpand"
              @cancel-task="handleTaskCancel"
              @delete-entry="cfSwing02SlotHandleRemoveTask"
            >
              <template #header-right-actions>
                <TaskCardAction_TwapForceFillRemaining :task="task" />
              </template>
            </TaskCard>
          </div>
        </div>
      </template>
    </div>
  </PlanSlotBase>
</template>

<style scoped>
@import '@/components/plans/base/plancard.css';

.stat-item-paired {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  min-width: 0;
}

.stat-mini-item {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.stat-mini-item-cost {
  margin-left: auto;
  justify-content: flex-end;
}

.side-badge.sl {
  background-color: var(--accent-red);
  opacity: 0.8;
}

.subslot-param-row {
  display: flex;
  align-items: stretch;
  gap: 6px;
  margin: 0;
  padding: 0;
}

.subslot-param-shell {
  --param-gap-outer: 9px;
  --param-gap-inner: calc(var(--param-gap-outer) / 3);
  --param-input-shrink: 4px;
  width: 100%;
  display: flex;
  align-items: center;
  box-sizing: border-box;
  height: 40px;
  min-height: 40px;
  padding: 0 8px;
  border: 1px dashed var(--plan-border-color, var(--border-color));
  border-radius: 4px;
  background-color: var(--bg-body);
  cursor: default;
}

.subslot-param-shell:hover {
  border-color: var(--plan-border-color, var(--border-color));
}

.subslot-param-grid {
  display: grid;
  grid-template-columns: minmax(0, 6fr) minmax(0, 6fr) minmax(0, 6fr) auto;
  gap: var(--param-gap-outer);
  height: 100%;
  align-items: center;
}

.subslot-param-item {
  min-width: 0;
}

.subslot-param-inline {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  align-items: center;
  column-gap: var(--param-gap-inner);
  min-width: 0;
}

.subslot-param-label {
  display: inline-block;
  margin: 0;
  font-size: 11px;
  color: var(--text-primary, #1e2329);
  white-space: nowrap;
}

.subslot-param-input {
  width: 100%;
  height: 26px;
  min-height: 26px;
  border-radius: 6px;
  border: 1px solid var(--border-color, #3b4453);
  background: var(--bg-input, #f6f8fa);
  color: var(--text-primary, #1e2329);
  padding: 1px 8px 2px;
  line-height: 21px;
  box-sizing: border-box;
}

.subslot-param-inline > .subslot-param-input:not(.subslot-param-input--rr) {
  width: calc(100% - var(--param-input-shrink));
  max-width: 100%;
  justify-self: start;
}

.subslot-primary-wrap {
  position: relative;
  min-width: 0;
  width: calc(100% - var(--param-input-shrink));
  max-width: 100%;
  justify-self: start;
}

.subslot-primary-wrap .subslot-param-input {
  width: 100%;
}

.subslot-param-input--with-inner {
  padding-right: 20px;
}

.subslot-primary-inner {
  position: absolute;
  top: 50%;
  right: 8px;
  transform: translateY(-50%);
  font-size: 12px;
  color: var(--text-tertiary, #8c95a1);
  pointer-events: none;
  user-select: none;
}

.subslot-rr-wrap {
  min-width: 0;
  width: 100%;
}

.subslot-rr-combo {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 13px;
  width: calc(100% - var(--param-input-shrink));
  max-width: 100%;
  justify-self: start;
  height: 26px;
  min-height: 26px;
  border-radius: 6px;
  border: 1px solid var(--border-color, #3b4453);
  overflow: hidden;
  background: var(--bg-input, #f6f8fa);
  box-sizing: border-box;
}

.subslot-rr-input-wrap {
  position: relative;
  min-width: 0;
}

.subslot-param-input--rr {
  height: 100%;
  min-height: 100%;
  border: none;
  border-radius: 0;
  background: transparent;
  padding: 1px 26px 2px 8px;
  line-height: 21px;
}

.subslot-param-input--rr:focus {
  outline: none;
}

.subslot-rr-inner {
  position: absolute;
  top: 50%;
  right: 8px;
  transform: translateY(-50%);
  font-size: 12px;
  color: var(--text-tertiary, #8c95a1);
  pointer-events: none;
  user-select: none;
}

.subslot-rr-stepper {
  display: grid;
  grid-template-rows: repeat(2, minmax(0, 1fr));
  width: 13px;
  height: 100%;
  border-left: 1px solid var(--border-color, #3b4453);
  background: var(--bg-segment, #eff2f5);
}

.subslot-rr-step-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 100%;
  height: 100%;
  border: none;
  background: transparent;
  color: var(--text-secondary, #b9c1cc);
  cursor: pointer;
  line-height: 1;
  font-size: 12px;
  padding: 0;
}

.subslot-rr-step-btn:focus,
.subslot-rr-step-btn:focus-visible {
  outline: none;
  box-shadow: none;
}

.subslot-rr-step-btn + .subslot-rr-step-btn {
  border-top: 1px solid var(--border-color, #3b4453);
}

.subslot-rr-step-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.subslot-rr-minus-text {
  display: inline-block;
  transform: translateY(-1px);
}

.lock-cell {
  position: relative;
  display: grid;
  place-items: center;
  width: 14px;
  min-width: 14px;
  margin: 0 0 0 calc(var(--param-input-shrink) * -1);
}

.subslot-param-lock-btn {
  width: 14px;
  height: 26px;
  min-height: 26px;
  border: none;
  background: transparent;
  color: var(--text-secondary, #b9c1cc);
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  line-height: 0;
  padding: 0;
  transition:
    color 0.2s ease,
    opacity 0.2s ease;
}

.subslot-param-lock-btn:hover {
  color: var(--text-primary, #d8dee9);
}

.subslot-param-lock-btn.locked {
  color: var(--accent-blue, #4ea1ff);
}

.subslot-lock-icon {
  width: 14px;
  height: 14px;
  display: block;
  transform: none;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.subslot-param-shell.is-param-locked {
  background-color: var(--bg-segment, #eff2f5);
}

.subslot-param-shell.is-param-locked .subslot-param-label {
  color: var(--text-tertiary, #8c95a1);
}

.subslot-param-shell.is-param-locked .subslot-param-input,
.subslot-param-shell.is-param-locked .subslot-rr-combo {
  background: var(--bg-segment, #eff2f5);
  color: var(--text-secondary, #707a8a);
  border-color: var(--border-color, #ebeef1);
  cursor: default;
  pointer-events: none;
}

.subslot-param-shell.is-param-locked .subslot-rr-stepper {
  background: var(--bg-segment, #eff2f5);
  border-left-color: var(--border-color, #ebeef1);
}

.subslot-param-shell.is-param-locked .subslot-rr-step-btn {
  pointer-events: none;
  cursor: default;
}

.subslot-param-shell.is-param-locked .subslot-param-input:focus,
.subslot-param-shell.is-param-locked .subslot-param-input--rr:focus {
  outline: none;
  border-color: var(--border-color, #ebeef1);
  box-shadow: none;
}
</style>
