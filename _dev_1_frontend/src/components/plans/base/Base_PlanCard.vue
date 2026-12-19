<script>
import { tGlobal } from '@/i18n'
import { computed, ref, watch } from 'vue'
import { getProcessStatusLabel } from '@/utils/processStatusLabel'
import { useCancellingStatus } from '@/composables/tasks/useCancellingStatus'
import { getDisplayPlanReferenceId, getDisplayRecordId, shouldShowPlanId } from '@/utils/recordId'

const PNL_VIS_REALIZED_KEY = 'trade_pnl_vis_realized'
const PNL_VIS_UNREALIZED_KEY = 'trade_pnl_vis_unrealized'

const resolvePnlVisibilityStorageKeys = (scopeKey = '') => {
  const scope = String(scopeKey || '').trim()
  if (!scope) {
    return {
      realizedKey: PNL_VIS_REALIZED_KEY,
      unrealizedKey: PNL_VIS_UNREALIZED_KEY,
    }
  }
  return {
    realizedKey: `${PNL_VIS_REALIZED_KEY}:${scope}`,
    unrealizedKey: `${PNL_VIS_UNREALIZED_KEY}:${scope}`,
  }
}

const getStatusFallback = () => ({
  text: tGlobal('plan.base_plan_card.text.mistake'),
  class: 'failed',
})
const PLAN_TERMINAL_STATUSES = new Set(['COMPLETED', 'CANCELLED', 'FAILED', 'PARTIAL'])
const { isPlanCancelling, clearPlanCancelling } = useCancellingStatus()
const getRawPlanStatus = (plan, remote) => remote ? remote.status : plan?.status || 'DRAFT'

const getCurrentPlanStatus = (plan, globalTasks, isOptimisticPlan = false) => {
  if (isOptimisticPlan) {
    if (plan?._optimistic_pending_cancel) {
      return { text: getProcessStatusLabel('SETTLING'), class: 'settling', isStopping: true }
    }
    return { text: getProcessStatusLabel('LOADING'), class: 'loading' }
  }
  if (!plan) return { text: tGlobal('plan.base_plan_card.text.to_be_configured'), class: 'draft' }
  const remote = globalTasks?.[plan.plan_id]
  const currentStatus = getRawPlanStatus(plan, remote)
  const normalizedStatus = String(currentStatus || '').toUpperCase()

  if (
    !PLAN_TERMINAL_STATUSES.has(normalizedStatus) &&
    (isPlanCancelling(plan.plan_id) || (remote || plan)._plan_terminalizing)
  ) {
    return {
      text: getProcessStatusLabel('SETTLING'),
      class: 'settling',
      isStopping: true,
    }
  }

  return {
    text: getProcessStatusLabel(currentStatus) || currentStatus,
    class: String(currentStatus).toLowerCase(),
  }
}

export const usePlanRuntimeStateFromBase = (props) => {
  watch(
    [
      () => props.plan?.plan_id,
      () => {
        const planId = props.plan?.plan_id
        if (!planId || props.isOptimisticPlan || !isPlanCancelling(planId)) return false
        const status = getRawPlanStatus(props.plan, props.globalTasks?.[planId])
        return PLAN_TERMINAL_STATUSES.has(String(status || '').toUpperCase())
      },
    ],
    ([planId, shouldClear]) => {
      if (shouldClear) clearPlanCancelling(planId)
    },
    { immediate: true },
  )

  const planStatus = computed(() => {
    try {
      return getCurrentPlanStatus(props.plan, props.globalTasks, props.isOptimisticPlan)
    } catch {
      return getStatusFallback()
    }
  })

  const isPlanReallyOver = computed(() => {
    const s = planStatus.value.class
    return ['completed', 'cancelled', 'failed', 'partial'].includes(s)
  })

  const isPlanTerminal = computed(() => isPlanReallyOver.value)
  const isPlanStopping = computed(() => Boolean(planStatus.value.isStopping))

  const currencyUnitDisplay = computed(() => {
    if (props.plan?.params?.orderMode === 'BY_QUOTE') return 'U'
    const sym = props.plan?.params?.symbol
    if (sym) return sym.split('/')[0]
    return tGlobal('plan.base_plan_card.text.currency')
  })

  return {
    planStatus,
    isPlanReallyOver,
    isPlanTerminal,
    isPlanStopping,
    currencyUnitDisplay,
  }
}

export const usePnlVisibilityFromBase = (options = {}) => {
  const {
    defaultRealizedVisible = false,
    defaultUnrealizedVisible = false,
    storageScopeKey = '',
  } = options || {}
  const { realizedKey, unrealizedKey } = resolvePnlVisibilityStorageKeys(storageScopeKey)
  const isRealizedPnlVisible = ref(defaultRealizedVisible)
  const isUnrealizedPnlVisible = ref(defaultUnrealizedVisible)

  try {
    if (typeof localStorage !== 'undefined') {
      const realizedRaw = localStorage.getItem(realizedKey)
      const unrealizedRaw = localStorage.getItem(unrealizedKey)
      isRealizedPnlVisible.value =
        realizedRaw === null ? defaultRealizedVisible : realizedRaw === 'true'
      isUnrealizedPnlVisible.value =
        unrealizedRaw === null ? defaultUnrealizedVisible : unrealizedRaw === 'true'
    }
  } catch {
    // ignore localStorage read failures
  }

  watch(isRealizedPnlVisible, (val) => {
    try {
      if (typeof localStorage !== 'undefined') {
        localStorage.setItem(realizedKey, String(val))
      }
    } catch {
      // ignore localStorage write failures
    }
  })

  watch(isUnrealizedPnlVisible, (val) => {
    try {
      if (typeof localStorage !== 'undefined') {
        localStorage.setItem(unrealizedKey, String(val))
      }
    } catch {
      // ignore localStorage write failures
    }
  })

  return {
    isRealizedPnlVisible,
    isUnrealizedPnlVisible,
  }
}
</script>

<script setup>
import { ref as vueRef, nextTick, onMounted, onUnmounted } from 'vue'
import api from '@/services/api/client'
import {
  OPTIMISTIC_PLAN_ACTION_READY_EVENT,
  usePlanStore,
} from '@/composables/plan/usePlanStore'
import { TRADING_CARD_VIEW_MODE_TILE } from '@/composables/user/useTradingCardLayoutSettings'
import { getCompactTradingCardTypeLabel } from '@/components/shared/tradingCardCompactTypeLabel'
import CopyIcon from '@/components/shared/CopyIcon.vue'
import TradingCardThumbnailIcon from '@/components/shared/TradingCardThumbnailIcon.vue'
import FloatingTooltip from '@/components/shared/FloatingTooltip.vue'
import FeedModeTooltipContent from '@/components/shared/FeedModeTooltipContent.vue'
import EntityLogButton from '@/components/debug/entityLogs/EntityLogButton.vue'
import { resolvePlanTypeDisplayLabel } from '@/composables/user/useTradingPanelTabCustomNames'
import {
  DEFAULT_PLAN_FEED_MODE,
  FEED_MODE_THRIFTY,
  FEED_MODE_PRECISION,
  FEED_MODE_SAVER,
  normalizeFeedMode,
} from '@/utils/feedMode'

// ============================================================
// Props
// ============================================================
const props = defineProps({
  planDirectionClass: { type: [String, Array, Object], default: '' },
  defaultExpanded: { type: Boolean, default: true },
  planId: { type: String, default: '' },
  exchangeId: { type: String, default: '' },
  planFeedMode: { type: String, default: '' },
  planFeedModeLocked: { type: Boolean, default: false },
  planFeedWsLastLocked: { type: Boolean, default: false },
  planFeedSource: { type: String, default: '' },
  isPlanDraft: { type: Boolean, default: false },
  isOptimisticPlan: { type: Boolean, default: false },
  title: { type: String, default: '' },
  taskStatsSlots: { type: Array, default: null },
  status: { type: Object, default: () => ({ text: '', class: '' }) },
  showSettingsBtn: { type: Boolean, default: true },
  settingsBtnTitle: {
    type: String,
    default: tGlobal('plan.base_plan_card.tooltip.configuration_policy_details'),
  },
  settingsBtnDisabled: { type: Boolean, default: false },
  settingsBtnClass: { type: [String, Array, Object], default: '' },
  showInfoIcon: { type: Boolean, default: true },
  showPinBtn: { type: Boolean, default: true },
  isPinned: { type: Boolean, default: false },
  showAliasBtn: { type: Boolean, default: true },
  alias: { type: String, default: '' },
  aliasSegments: { type: Array, default: () => [] },
  aliasPlaceholder: {
    type: String,
    default: tGlobal('plan.base_plan_card.placeholder.enter_alias'),
  },
  aliasMaxLength: { type: Number, default: 32 },
  showStartBtn: { type: Boolean, default: false },
  startBtnLabel: { type: String, default: tGlobal('plan.base_plan_card.button.launch_strategy') },
  startBtnDisabled: { type: Boolean, default: false },
  startBtnTitle: { type: String, default: '' },
  lightPlanIdValue: { type: Boolean, default: false },
  showDeleteBtn: { type: Boolean, default: false },
  deleteBtnLabel: { type: String, default: tGlobal('plan.base_plan_card.tooltip.delete_record') },
  deleteBtnDisabled: { type: Boolean, default: false },
  showCopyBtn: { type: Boolean, default: false },
  copyBtnTitle: {
    type: String,
    default: tGlobal('plan.base_plan_card.tooltip.copy_this_plan'),
  },
  copyDrawerBtnTitle: {
    type: String,
    default: tGlobal('plan.base_plan_card.tooltip.copy_this_plan'),
  },
  showCancelBtn: { type: Boolean, default: false },
  cancelBtnLabel: { type: String, default: tGlobal('plan.base_plan_card.button.cancel_plans') },
  cancelBtnDisabled: { type: Boolean, default: false },
  cardLayoutMode: { type: String, default: '' },
  thumbnailRows: { type: Array, default: () => [] },
  isFiveTileColumns: { type: Boolean, default: false },
})

const PLAN_SUPPORTED_EXCHANGES = new Set([
  'binance',
  'okx',
  'bybit',
  'bitget',
  'gate',
  'hyperliquid',
])
const PLAN_EXCHANGE_TITLE_MAP = {
  binance: 'Binance',
  okx: 'OKX',
  bybit: 'Bybit',
  bitget: 'Bitget',
  gate: 'Gate',
  hyperliquid: 'Hyperliquid',
}
const START_BUTTON_HIDE_MS = 10000
const startButtonHiddenUntilMap = new Map()
const basePlanCardSvgToDataUri = (svg) =>
  `url("data:image/svg+xml,${encodeURIComponent(
    svg
      .replaceAll('currentColor', '#000000')
      .replace(/>\s+</g, '><')
      .trim(),
  )}")`
const PLAN_EXCHANGE_LOGO_SVG_MAP = {
  binance: `
    <svg viewBox="0 0 126.611 126.611" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
      <polygon fill="currentColor" points="38.171,53.203 62.759,28.616 87.36,53.216 101.667,38.909 62.759,0 23.864,38.896" />
      <rect x="3.644" y="53.188" transform="matrix(0.7071 0.7071 -0.7071 0.7071 48.7933 8.8106)" fill="currentColor" width="20.233" height="20.234" />
      <polygon fill="currentColor" points="38.171,73.408 62.759,97.995 87.359,73.396 101.674,87.695 101.667,87.703 62.759,126.611 23.863,87.716 23.843,87.696" />
      <rect x="101.64" y="53.189" transform="matrix(-0.7071 0.7071 -0.7071 -0.7071 235.5457 29.0503)" fill="currentColor" width="20.234" height="20.233" />
      <polygon fill="currentColor" points="77.271,63.298 77.277,63.298 62.759,48.78 52.03,59.509 52.029,59.509 50.797,60.742 48.254,63.285 48.254,63.285 48.234,63.305 48.254,63.326 62.759,77.831 77.277,63.313 77.284,63.305" />
    </svg>
  `,
  okx: `
    <svg viewBox="0 0 300 300" xmlns="http://www.w3.org/2000/svg" preserveAspectRatio="xMidYMid meet" aria-hidden="true">
      <g transform="translate(0,300) scale(0.1,-0.1)" fill="currentColor" stroke="none">
        <path d="M682 2328 c-19 -19 -17 -521 2 -537 9 -8 91 -11 277 -9 l264 3 0 275 0 275 -265 3 c-198 2 -269 -1 -278 -10z" />
        <path d="M1802 2328 c-19 -19 -17 -521 2 -537 9 -8 91 -11 277 -9 l264 3 0 275 0 275 -265 3 c-198 2 -269 -1 -278 -10z" />
        <path d="M1242 1768 c-17 -17 -17 -507 1 -531 11 -16 37 -17 277 -15 l265 3 0 275 0 275 -265 3 c-198 2 -269 -1 -278 -10z" />
        <path d="M682 1208 c-17 -17 -17 -519 0 -536 14 -14 514 -17 536 -4 9 7 12 69 10 278 l-3 269 -265 3 c-198 2 -269 -1 -278 -10z" />
        <path d="M1802 1208 c-16 -16 -17 -500 -2 -529 10 -18 24 -19 268 -19 141 0 263 4 270 8 9 7 12 69 10 278 l-3 269 -265 3 c-198 2 -269 -1 -278 -10z" />
      </g>
    </svg>
  `,
  bybit: `
    <svg viewBox="0 0 866 650" xmlns="http://www.w3.org/2000/svg" preserveAspectRatio="xMidYMid meet" aria-hidden="true">
      <g transform="translate(0,650) scale(0.1,-0.1)" fill="currentColor" stroke="none">
        <path d="M1040 3006 l0 -846 418 0 c332 0 430 3 480 15 184 43 313 170 352 346 20 88 9 231 -23 301 -30 68 -92 137 -153 173 l-45 26 38 28 c138 100 196 256 159 429 -38 179 -151 294 -341 348 -51 15 -124 18 -472 22 l-413 4 0 -846z m763 533 c56 -15 112 -70 127 -124 27 -95 -10 -183 -95 -225 -48 -24 -60 -25 -252 -28 l-203 -3 0 195 0 196 193 0 c105 0 209 -5 230 -11z m50 -698 c69 -33 101 -85 105 -170 5 -108 -47 -183 -147 -211 -20 -5 -125 -10 -233 -10 l-198 0 0 203 c0 112 3 207 8 211 4 4 99 6 212 4 192 -3 208 -5 253 -27z" />
        <path d="M2480 3846 c0 -2 58 -114 128 -247 71 -134 188 -357 260 -495 l132 -251 0 -347 0 -346 170 0 170 0 0 346 0 347 182 346 c100 190 217 413 260 495 43 81 78 150 78 152 0 2 -82 4 -183 4 l-183 0 -149 -317 c-81 -175 -154 -329 -161 -343 -12 -24 -15 -18 -83 125 -40 83 -113 237 -164 342 l-92 193 -182 0 c-101 0 -183 -2 -183 -4z" />
        <path d="M4100 3006 l0 -846 413 0 c381 0 420 2 492 20 141 36 242 115 300 234 65 133 69 300 9 423 -30 62 -100 135 -156 164 l-39 20 48 32 c101 68 163 191 163 322 0 226 -131 394 -352 452 -52 13 -136 17 -470 20 l-408 5 0 -846z m791 517 c68 -35 99 -84 99 -161 0 -68 -19 -111 -65 -150 -53 -43 -107 -52 -310 -52 l-175 0 0 195 0 195 198 0 c197 0 199 0 253 -27z m9 -679 c25 -12 58 -35 73 -53 78 -93 50 -251 -55 -311 -42 -24 -50 -25 -260 -28 l-218 -3 0 211 0 212 208 -4 c184 -3 212 -6 252 -24z" />
        <rect x="5725" y="2660" width="333" height="1780" />
        <path d="M6370 3700 l0 -150 225 0 225 0 0 -695 0 -695 170 0 170 0 0 695 0 695 230 0 231 0 -3 148 -3 147 -622 3 -623 2 0 -150z" />
      </g>
    </svg>
  `,
  bitget: `
    <svg viewBox="0 0 225 225" xmlns="http://www.w3.org/2000/svg" preserveAspectRatio="xMidYMid meet" aria-hidden="true">
      <g transform="translate(0,225) scale(0.1,-0.1)" fill="currentColor" stroke="none">
        <path d="M627 1682 c-244 -245 -287 -292 -287 -317 0 -24 35 -64 222 -252 l222 -223 211 0 210 0 -233 233 c-127 127 -232 236 -232 240 0 4 136 142 303 307 l302 299 -215 1 -215 0 -288 -288z" />
        <path d="M1280 1125 l235 -235 -305 -305 -305 -305 215 0 215 0 288 288 c244 245 287 292 287 317 0 24 -35 64 -222 252 l-222 223 -211 0 -210 0 235 -235z" />
      </g>
    </svg>
  `,
  gate: `
    <svg viewBox="0 0 225 225" xmlns="http://www.w3.org/2000/svg" preserveAspectRatio="xMidYMid meet" aria-hidden="true">
      <g transform="translate(0,225) scale(0.1,-0.1)" fill="currentColor" stroke="none">
        <path d="M993 2239 c-243 -28 -472 -138 -651 -313 -450 -437 -450 -1165 0 -1602 284 -277 682 -383 1068 -284 382 97 702 418 800 799 16 64 40 221 40 269 0 9 -57 12 -249 12 l-250 0 -6 -47 c-22 -163 -76 -275 -185 -384 -192 -193 -465 -239 -709 -118 -180 89 -305 259 -338 461 -14 86 -14 104 0 189 23 136 78 242 176 339 109 109 221 163 384 185 l47 6 0 250 0 249 -27 -1 c-16 -1 -60 -5 -100 -10z" />
        <rect x="1110" y="1130" width="640" height="640" />
      </g>
    </svg>
  `,
  hyperliquid: `
    <svg viewBox="0 0 225 225" xmlns="http://www.w3.org/2000/svg" preserveAspectRatio="xMidYMid meet" aria-hidden="true">
      <g transform="translate(0,225) scale(0.1,-0.1)" fill="currentColor" stroke="none">
        <path d="M1613 1873 c-55 -19 -137 -93 -185 -167 -20 -32 -63 -108 -94 -170 -98 -192 -157 -261 -262 -309 -62 -27 -166 -29 -242 -3 -58 20 -136 91 -262 237 -117 136 -258 159 -370 61 -135 -120 -170 -505 -69 -781 67 -183 162 -260 288 -231 66 14 134 73 209 181 85 120 138 175 206 208 53 27 72 31 137 30 154 -1 239 -64 356 -264 126 -215 177 -274 275 -326 68 -36 166 -33 245 5 246 120 395 552 330 956 -58 352 -242 592 -455 589 -36 0 -84 -7 -107 -16z" />
      </g>
    </svg>
  `,
}

const emit = defineEmits([
  'open-settings',
  'toggle-pin',
  'update-feed-mode',
  'update-alias',
  'start-plan',
  'copy-plan',
  'delete-plan',
  'cancel-plan',
])
const { markOptimisticPlanPendingAction, localPlans } = usePlanStore()
const resolveLogDetails = () => ({
  alias: props.alias,
  typeLabel: resolvePlanTypeDisplayLabel(localPlans.value.find((plan) => plan.plan_id === props.planId)?.type),
})

const PLAN_CARD_EXPAND_BUCKET_KEY = 'trade_plan_card_expand_state'

const basePlanCardResolveExpandStorageKey = () => {
  const planId = String(props.planId || '').trim()
  if (!planId) return ''
  return `plan_card_expand:${planId}`
}

const basePlanCardReadExpandBucket = () => {
  try {
    const raw = localStorage.getItem(PLAN_CARD_EXPAND_BUCKET_KEY)
    if (!raw) return {}
    const parsed = JSON.parse(raw)
    return parsed && typeof parsed === 'object' ? parsed : {}
  } catch {
    return {}
  }
}

const basePlanCardWriteExpandBucket = (data) => {
  try {
    localStorage.setItem(PLAN_CARD_EXPAND_BUCKET_KEY, JSON.stringify(data))
  } catch {
    //
  }
}

const basePlanCardReadExpanded = (storageKey) => {
  if (!storageKey) return null
  const bucket = basePlanCardReadExpandBucket()
  if (!(storageKey in bucket)) return null
  return !!bucket[storageKey]
}

const basePlanCardPersistExpanded = (storageKey, expanded) => {
  if (!storageKey) return
  const bucket = basePlanCardReadExpandBucket()
  bucket[storageKey] = !!expanded
  basePlanCardWriteExpandBucket(bucket)
}

const basePlanCardInitialKey = basePlanCardResolveExpandStorageKey()
const basePlanCardInitialExpanded = basePlanCardReadExpanded(basePlanCardInitialKey)
const isExpanded = vueRef(basePlanCardInitialExpanded ?? props.defaultExpanded)
const showAliasInput = vueRef(false)
const aliasInputValue = vueRef('')
const aliasInputRef = vueRef(null)
const statusActionGroupRef = vueRef(null)
const startHideTimerRef = vueRef(null)
const startHideVersionRef = vueRef(0)
let statusActionCloseTimer = null
const STATUS_ACTION_CLOSE_DELAY = 140
const PLAN_FEED_MODE_TERMINAL_CLASSES = new Set(['completed', 'cancelled', 'failed', 'partial'])
const normalizePlanExchangeId = (value) => {
  const normalized = String(value || '')
    .trim()
    .toLowerCase()
  if (!normalized) return ''
  if (normalized === 'gateio') return 'gate'
  return PLAN_SUPPORTED_EXCHANGES.has(normalized) ? normalized : ''
}
const planExchangeId = computed(() => normalizePlanExchangeId(props.exchangeId))
const planExchangeTitle = computed(() => PLAN_EXCHANGE_TITLE_MAP[planExchangeId.value] || '')
const planExchangeLogoMaskStyle = computed(() => {
  const svg = PLAN_EXCHANGE_LOGO_SVG_MAP[planExchangeId.value]
  if (!svg) return null
  return {
    '--plan-exchange-logo-mask': basePlanCardSvgToDataUri(svg),
  }
})
const normalizedPlanIdRef = computed(() => String(props.planId || '').trim())
const clearStartHideTimer = () => {
  if (startHideTimerRef.value) {
    clearTimeout(startHideTimerRef.value)
    startHideTimerRef.value = null
  }
}
const scheduleStartHideRefresh = () => {
  clearStartHideTimer()
  const planId = normalizedPlanIdRef.value
  if (!planId) return
  const hiddenUntil = Number(startButtonHiddenUntilMap.get(planId) || 0)
  const remaining = hiddenUntil - Date.now()
  if (!(remaining > 0)) {
    startButtonHiddenUntilMap.delete(planId)
    startHideVersionRef.value += 1
    return
  }
  startHideTimerRef.value = setTimeout(() => {
    startButtonHiddenUntilMap.delete(planId)
    startHideVersionRef.value += 1
    startHideTimerRef.value = null
  }, remaining)
}
const isStartButtonTemporarilyHidden = computed(() => {
  startHideVersionRef.value
  const planId = normalizedPlanIdRef.value
  if (!planId) return false
  const hiddenUntil = Number(startButtonHiddenUntilMap.get(planId) || 0)
  return hiddenUntil > Date.now()
})
const isEffectivePlanStopping = computed(() => Boolean(props.status?.isStopping))
const effectiveShowStartBtn = computed(
  () => props.showStartBtn && !isStartButtonTemporarilyHidden.value && !isEffectivePlanStopping.value,
)
const effectiveShowCancelBtn = computed(() => props.showCancelBtn)
const shouldShowDrawerCopyButton = computed(() => props.showCopyBtn)
const planDrawerCopyButtonCount = computed(() => (shouldShowDrawerCopyButton.value ? 1 : 0))
const handleStartPlanClick = () => {
  const planId = normalizedPlanIdRef.value
  if (planId) {
    startButtonHiddenUntilMap.set(planId, Date.now() + START_BUTTON_HIDE_MS)
    startHideVersionRef.value += 1
    scheduleStartHideRefresh()
  }
  if (props.isOptimisticPlan) {
    markOptimisticPlanPendingAction(planId, 'start')
    return
  }
  emit('start-plan')
}

const handleOptimisticPlanActionReady = (event) => {
  const detail = event?.detail || {}
  if (String(detail.planId || '').trim() !== normalizedPlanIdRef.value) return
  if (String(detail.action || '').trim() !== 'start') return
  const planId = normalizedPlanIdRef.value
  if (planId) {
    startButtonHiddenUntilMap.set(planId, Date.now() + START_BUTTON_HIDE_MS)
    startHideVersionRef.value += 1
    scheduleStartHideRefresh()
  }
  emit('start-plan')
}

const resolvePlanFeedMode = () =>
  props.planFeedModeLocked || props.planFeedWsLastLocked
    ? FEED_MODE_PRECISION
    : normalizeFeedMode(props.planFeedMode, DEFAULT_PLAN_FEED_MODE)
const planFeedModeState = vueRef(resolvePlanFeedMode())
const isPlanFeedModeSaving = vueRef(false)

const typeTagTaskStats = computed(() => {
  if (!Array.isArray(props.taskStatsSlots)) return null

  return props.taskStatsSlots.reduce(
    (summary, slot) => {
      const tasks = Array.isArray(slot?.tasks) ? slot.tasks : []
      tasks.forEach((task) => {
        if (!task || task.isPlaceholder) return
        const status = String(task.status || '').toUpperCase()
        if (PLAN_TERMINAL_STATUSES.has(status)) {
          summary.ended += 1
          return
        }
        summary.active += 1
      })
      return summary
    },
    { active: 0, ended: 0 },
  )
})

const typeTagTooltip = computed(() => {
  if (!typeTagTaskStats.value) return ''
  return [
    tGlobal('plan.base_plan_card.tooltip.active_subtask_count_param0', {
      p0: typeTagTaskStats.value.active,
    }),
    tGlobal('plan.base_plan_card.tooltip.ended_subtask_count_param0', {
      p0: typeTagTaskStats.value.ended,
    }),
  ].join('\n')
})

const canShowPlanFeedModeControl = computed(() => !!String(props.planId || '').trim())
const isPlanFeedModeReadonly = computed(() =>
  PLAN_FEED_MODE_TERMINAL_CLASSES.has(String(props.status?.class || '').toLowerCase()),
)
const isPlanDraftMode = computed(
  () => !!props.isPlanDraft || String(props.status?.class || '').toLowerCase() === 'draft',
)
const canTogglePlanFeedMode = computed(
  () =>
    canShowPlanFeedModeControl.value &&
    !isPlanFeedModeReadonly.value &&
    !props.planFeedModeLocked &&
    !props.planFeedWsLastLocked &&
    !isPlanFeedModeSaving.value,
)
const displayPlanId = computed(() =>
  shouldShowPlanId(props.planId) ? getDisplayRecordId(props.planId) : '',
)
const displayPlanReferenceId = computed(() => getDisplayPlanReferenceId(props.planId))
const effectivePlanStatus = computed(() => props.status)
const isThumbnail = computed(
  () => props.cardLayoutMode === TRADING_CARD_VIEW_MODE_TILE && !isExpanded.value,
)
const displayPlanTitle = computed(() =>
  isThumbnail.value && props.isFiveTileColumns
    ? getCompactTradingCardTypeLabel(props.title)
    : props.title,
)
const normalizedThumbnailRows = computed(() =>
  (Array.isArray(props.thumbnailRows) ? props.thumbnailRows : [])
    .filter((row) => row && typeof row === 'object')
    .slice(0, 3),
)

const planActualFeedSource = computed(() => {
  const code = String(props.planFeedSource || '')
    .trim()
    .toUpperCase()
  if (code === 'W') return tGlobal('ui.app.text.feed_data_source_websocket')
  if (code === 'RF') return tGlobal('ui.app.text.feed_data_source_rest_api_fast')
  if (code === 'RS') return tGlobal('ui.app.text.feed_data_source_rest_api_slow')
  if (code === 'R') return tGlobal('ui.app.text.feed_data_source_rest_api_fast')
  return tGlobal('ui.app.text.feed_data_source_unknown')
})

const planFeedModeTitle = computed(() => {
  let intentText = tGlobal('ui.app.text.feed_intent_precision')
  if (planFeedModeState.value === FEED_MODE_THRIFTY) {
    intentText = tGlobal('ui.app.text.feed_intent_thrifty')
  } else if (planFeedModeState.value === FEED_MODE_SAVER) {
    intentText = tGlobal('ui.app.text.feed_intent_saver')
  }
  return (
    tGlobal('ui.app.text.feed_data_intent_line', { p0: intentText }) +
    '\n' +
    tGlobal('ui.app.text.feed_data_source_line', { p0: planActualFeedSource.value })
  )
})

watch(
  () => [props.planId, props.planFeedMode, props.planFeedModeLocked, props.planFeedWsLastLocked],
  () => {
    planFeedModeState.value = resolvePlanFeedMode()
  },
  { immediate: true },
)

const getPlanFeedStrokeColor = (layerIndex) => {
  const activeLayerCount = planFeedModeState.value === FEED_MODE_PRECISION ? 4 : 2
  return layerIndex <= activeLayerCount ? 'var(--accent-gold)' : 'rgba(255, 255, 255, 0.95)'
}

const applyPlanFeedMode = (mode) => {
  const normalizedMode = normalizeFeedMode(mode, DEFAULT_PLAN_FEED_MODE)
  planFeedModeState.value = normalizedMode
  emit('update-feed-mode', normalizedMode)
}

const handleTogglePlanFeedMode = async (e) => {
  e.stopPropagation()
  if (!canTogglePlanFeedMode.value) return
  const planId = String(props.planId || '').trim()
  if (!planId) return

  const previousMode = planFeedModeState.value
  const nextMode =
    planFeedModeState.value === FEED_MODE_PRECISION ? FEED_MODE_SAVER : FEED_MODE_PRECISION
  applyPlanFeedMode(nextMode)

  if (isPlanDraftMode.value) return

  isPlanFeedModeSaving.value = true
  try {
    await api.patch(`/plans/${planId}/params`, { feedMode: nextMode })
  } catch (err) {
    applyPlanFeedMode(previousMode)
    console.error(tGlobal('ui.app.text.set_feed_intent_failed'), err)
  } finally {
    isPlanFeedModeSaving.value = false
  }
}

const toggleExpand = () => {
  isExpanded.value = !isExpanded.value
  basePlanCardPersistExpanded(basePlanCardResolveExpandStorageKey(), isExpanded.value)
}

watch(
  () => basePlanCardResolveExpandStorageKey(),
  (newKey, oldKey) => {
    if (newKey === oldKey) return
    const nextStored = basePlanCardReadExpanded(newKey)
    if (nextStored === null && oldKey && newKey) {
      basePlanCardPersistExpanded(newKey, isExpanded.value)
      return
    }
    isExpanded.value = nextStored ?? props.defaultExpanded
  },
)

watch(
  normalizedPlanIdRef,
  () => {
    scheduleStartHideRefresh()
  },
  { immediate: true },
)

const handlePinClick = (e) => {
  e.stopPropagation()
  emit('toggle-pin')
}

const handleCopyPlanClick = (e) => {
  e.stopPropagation()
  emit('copy-plan')
}

const handleAliasClick = (e) => {
  e.stopPropagation()
  clearStatusActionCloseTimer()
  showAliasInput.value = true
  aliasInputValue.value = props.alias || ''
  nextTick(() => {
    if (aliasInputRef.value) aliasInputRef.value.focus()
  })
}

const saveAlias = () => {
  emit('update-alias', aliasInputValue.value)
  showAliasInput.value = false
}

const closeAliasInput = () => {
  showAliasInput.value = false
  aliasInputValue.value = props.alias || ''
}

const clearStatusActionCloseTimer = () => {
  if (!statusActionCloseTimer) return
  clearTimeout(statusActionCloseTimer)
  statusActionCloseTimer = null
}

const scheduleStatusActionCleanup = () => {
  clearStatusActionCloseTimer()
  statusActionCloseTimer = setTimeout(() => {
    const groupEl = statusActionGroupRef.value
    if (!groupEl) {
      closeAliasInput()
      return
    }
    const activeEl = typeof document !== 'undefined' ? document.activeElement : null
    const isHovered = groupEl.matches(':hover')
    const isFocusedInside = !!activeEl && groupEl.contains(activeEl)
    if (!isHovered && !isFocusedInside) {
      closeAliasInput()
    }
  }, STATUS_ACTION_CLOSE_DELAY)
}

const handleStatusActionGroupEnter = () => {
  clearStatusActionCloseTimer()
}

const handleStatusActionGroupLeave = () => {
  scheduleStatusActionCleanup()
}

const handleStatusActionGroupFocusOut = (e) => {
  const currentTarget = e.currentTarget
  const nextTarget = e.relatedTarget
  if (currentTarget && nextTarget && currentTarget.contains(nextTarget)) return
  scheduleStatusActionCleanup()
}

onMounted(() => {
  window.addEventListener(OPTIMISTIC_PLAN_ACTION_READY_EVENT, handleOptimisticPlanActionReady)
})

onUnmounted(() => {
  window.removeEventListener(OPTIMISTIC_PLAN_ACTION_READY_EVENT, handleOptimisticPlanActionReady)
  clearStatusActionCloseTimer()
  clearStartHideTimer()
})
</script>

<template>
  <!-- ==========================================================
       通用卡片外壳
  =========================================================== -->
  <div
    class="plan-card"
    :class="[
      planDirectionClass,
      {
        collapsed: !isExpanded,
        'has-alias-popup': showAliasInput,
        'is-thumbnail': isThumbnail,
        'is-five-tile-columns': isThumbnail && isFiveTileColumns,
        'is-expanded': isExpanded,
      },
    ]"
  >
    <div class="plan-header trading-card-header" :class="{ 'is-thumbnail': isThumbnail }" @click="toggleExpand">
      <slot name="header" :isExpanded="isExpanded" :toggleExpand="toggleExpand">
        <div class="ph-left">
          <button
            v-if="showSettingsBtn && !isThumbnail"
            class="icon-btn gear-btn"
            :class="settingsBtnClass"
            :disabled="settingsBtnDisabled"
            :title="settingsBtnTitle"
            @click.stop="emit('open-settings')"
          >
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
              <circle cx="12" cy="12" r="3"></circle>
              <path
                d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z"
              ></path>
            </svg>
            <slot name="gear-extra" :isExpanded="isExpanded" :toggleExpand="toggleExpand" />
          </button>

          <div class="plan-type-group">
            <span
              v-if="planExchangeLogoMaskStyle"
              class="plan-header-exchange-logo"
              :class="`is-${planExchangeId}`"
              :title="planExchangeTitle"
              :style="planExchangeLogoMaskStyle"
            ></span>
            <div class="strat-tag-box" :title="typeTagTooltip || undefined">
              <span class="plan-title">{{ displayPlanTitle }}</span>
            </div>
          </div>

          <div
            v-if="canShowPlanFeedModeControl && !isThumbnail"
            ref="statusActionGroupRef"
            class="status-action-group"
            :class="{ 'has-alias-popup': showAliasInput }"
            :style="{ '--status-drawer-extra-width': `${planDrawerCopyButtonCount * 17 + 20}px` }"
            @mouseenter="handleStatusActionGroupEnter"
            @mouseleave="handleStatusActionGroupLeave"
            @focusin="handleStatusActionGroupEnter"
            @focusout="handleStatusActionGroupFocusOut"
          >
            <span class="tag status" :class="effectivePlanStatus.class">{{ effectivePlanStatus.text }}</span>
            <div class="status-action-drawer">
              <div
                v-if="showPinBtn && !isPinned"
                class="tool-icon-btn pin-btn"
                :class="{ active: isPinned }"
                @click="handlePinClick"
                :title="
                  isPinned
                    ? $t('plan.base_plan_card.text.is_pinned')
                    : $t('plan.base_plan_card.text.pin_to_top')
                "
              >
                <svg
                  xmlns="http://www.w3.org/2000/svg"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.8"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                >
                  <g transform="rotate(45 12 12)">
                    <path d="M16 3H8v2h1v6l-2 2v2h10v-2l-2-2V5h1V3z" />
                    <line x1="12" y1="15" x2="12" y2="22" />
                  </g>
                </svg>
              </div>
              <FloatingTooltip
                trigger-class="feed-mode-tooltip-trigger"
                tooltip-class="feed-mode-floating-tooltip"
              >
              <button
                class="tool-icon-btn feed-mode-btn"
                :class="{ disabled: !canTogglePlanFeedMode }"
                :aria-label="planFeedModeTitle"
                :aria-disabled="!canTogglePlanFeedMode ? 'true' : 'false'"
                @click.stop="handleTogglePlanFeedMode"
              >
                <svg
                  xmlns="http://www.w3.org/2000/svg"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke-width="2.3"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                  aria-hidden="true"
                >
                  <path d="M12 18h.01" stroke-width="3" :stroke="getPlanFeedStrokeColor(1)"></path>
                  <path d="M9 15a4 4 0 0 1 6 0" :stroke="getPlanFeedStrokeColor(2)"></path>
                  <path d="M6 12a8.5 8.5 0 0 1 12 0" :stroke="getPlanFeedStrokeColor(3)"></path>
                  <path d="M3 9a13 13 0 0 1 18 0" :stroke="getPlanFeedStrokeColor(4)"></path>
                </svg>
              </button>
                <template #content>
                  <FeedModeTooltipContent :text="planFeedModeTitle" :ws-last-locked="planFeedWsLastLocked" />
                </template>
              </FloatingTooltip>

              <div v-if="showAliasBtn" class="tool-emoji-wrapper">
                <div
                  class="tool-icon-btn alias-btn"
                  @click="handleAliasClick"
                  :title="$t('plan.base_plan_card.tooltip.set_alias')"
                >
                  <svg
                    xmlns="http://www.w3.org/2000/svg"
                    viewBox="0 0 29 29"
                    fill="none"
                    stroke="currentColor"
                    stroke-width="1.8"
                    stroke-linecap="round"
                    stroke-linejoin="round"
                  >
                    <path
                      d="M20.59 13.41l-7.17 7.17a2 2 0 0 1-2.83 0L2 12V2h10l8.59 8.59a2 2 0 0 1 0 2.82z"
                    ></path>
                    <line x1="7" y1="7" x2="7.01" y2="7"></line>
                  </svg>
                </div>

                <div
                  v-if="showAliasInput"
                  class="alias-popup"
                  @click.stop
                  @keydown.esc.stop="closeAliasInput"
                >
                  <input
                    ref="aliasInputRef"
                    type="text"
                    v-model="aliasInputValue"
                    :placeholder="aliasPlaceholder"
                    :maxlength="aliasMaxLength"
                    class="alias-input"
                    @keydown.enter.stop="saveAlias"
                  />
                  <button class="alias-confirm-btn" @click="saveAlias">OK</button>
                </div>
              </div>
              <button
                v-if="shouldShowDrawerCopyButton"
                class="tool-icon-btn copy-plan-btn"
                :title="copyDrawerBtnTitle"
                @click="handleCopyPlanClick"
              >
                <CopyIcon />
              </button>
              <EntityLogButton kind="plan" :record-id="planId" :resolve-details="resolveLogDetails" />
            </div>
          </div>
          <span v-else class="tag status" :class="effectivePlanStatus.class">{{ effectivePlanStatus.text }}</span>

          <FloatingTooltip
            v-if="showInfoIcon"
            trigger-tag="div"
            trigger-class="info-icon-wrapper"
            placement="right"
            align="center"
            tooltip-class="base-plan-card-floating-tooltip"
          >
            <svg viewBox="0 0 24 24" width="14" height="14" class="info-icon">
              <circle cx="12" cy="12" r="10" fill="#B7BDC6" stroke="none"></circle>
              <line
                x1="12"
                y1="16"
                x2="12"
                y2="12"
                stroke="var(--bg-header)"
                stroke-width="2"
                stroke-linecap="round"
              ></line>
              <line
                x1="12"
                y1="8"
                x2="12"
                y2="8"
                stroke="var(--bg-header)"
                stroke-width="3"
                stroke-linecap="round"
              ></line>
            </svg>
            <template #content>
              <div class="tt-row tt-row-fixed-id">
                <span class="tt-row-fixed-id-label">{{ $t('plan.base_plan_card.tooltip.fixed_header_id_label') }}</span>
                <span class="tt-row-fixed-id-value">{{ displayPlanReferenceId || '--' }}</span>
              </div>
              <slot name="tooltip-content" :isExpanded="isExpanded" :toggleExpand="toggleExpand" />
            </template>
          </FloatingTooltip>

          <div
            v-if="showPinBtn && isPinned && canShowPlanFeedModeControl && !isThumbnail"
            class="tool-icon-btn pin-btn pin-btn-persistent"
            :class="{ active: isPinned }"
            @click="handlePinClick"
            :title="
              isPinned
                ? $t('plan.base_plan_card.text.is_pinned')
                : $t('plan.base_plan_card.text.pin_to_top')
            "
          >
            <svg
              xmlns="http://www.w3.org/2000/svg"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="1.8"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <g transform="rotate(45 12 12)">
                <path d="M16 3H8v2h1v6l-2 2v2h10v-2l-2-2V5h1V3z" />
                <line x1="12" y1="15" x2="12" y2="22" />
              </g>
            </svg>
          </div>

          <slot
            v-if="!isThumbnail"
            name="left-extra"
            :isExpanded="isExpanded"
            :toggleExpand="toggleExpand"
          />
        </div>
        <div class="ph-right trading-card-header-actions" style="--trading-card-header-action-gap: 4px">
          <span v-if="isOptimisticPlan && !isThumbnail" class="plan-id fake-plan-identity-text">
            <span class="plan-id-value">{{ $t('plan.base_plan_card.text.fake') }}</span>
          </span>
          <span v-else-if="alias && !isThumbnail" class="alias-text" :title="displayPlanId ? 'ID: ' + displayPlanId : ''">
            <template v-if="Array.isArray(aliasSegments) && aliasSegments.length">
              <span
                v-for="(segment, index) in aliasSegments"
                :key="`${segment.text || ''}-${index}`"
                :class="segment.className || ''"
              >{{ segment.text }}</span>
            </template>
            <template v-else>
              {{ alias }}
            </template>
          </span>
          <span v-else-if="displayPlanId && !isThumbnail" class="plan-id">
            <span class="plan-id-prefix">ID: </span>
            <span class="plan-id-value" :class="{ 'is-light': lightPlanIdValue }">{{ displayPlanId }}</span>
          </span>

          <slot
            v-if="!isThumbnail"
            name="extra-controls"
            :isExpanded="isExpanded"
            :toggleExpand="toggleExpand"
          />

          <div
            v-if="effectiveShowStartBtn && !isThumbnail"
            class="start-btn-wrapper"
            :title="startBtnTitle"
          >
            <button
              class="start-btn"
              @click.stop="handleStartPlanClick"
              :disabled="startBtnDisabled"
              :style="
                startBtnDisabled ? 'opacity: 0.3; cursor: not-allowed; pointer-events: none;' : ''
              "
            >
              {{ startBtnLabel }}
            </button>
          </div>

          <slot
            v-if="!isThumbnail"
            name="extra-controls-after-start"
            :isExpanded="isExpanded"
            :toggleExpand="toggleExpand"
          />

          <button
            v-if="showDeleteBtn && !isThumbnail"
            class="stop-btn delete-btn"
            @click.stop="emit('delete-plan')"
            :disabled="deleteBtnDisabled"
            :style="deleteBtnDisabled ? 'opacity: 0.3; cursor: not-allowed' : ''"
          >
            {{ deleteBtnLabel }}
          </button>

          <button
            v-if="effectiveShowCancelBtn && !isThumbnail"
            class="stop-btn"
            @click.stop="emit('cancel-plan')"
            :disabled="cancelBtnDisabled || isEffectivePlanStopping"
            :style="
              cancelBtnDisabled || isEffectivePlanStopping
                ? 'opacity: 0.3; cursor: not-allowed'
                : ''
            "
          >
            {{ cancelBtnLabel }}
          </button>

          <slot
            v-if="!isThumbnail"
            name="extra-controls-after-cancel"
            :isExpanded="isExpanded"
            :toggleExpand="toggleExpand"
          />

          <slot
            v-if="!isThumbnail"
            name="header-right"
            :isExpanded="isExpanded"
            :toggleExpand="toggleExpand"
          />
        </div>
      </slot>
    </div>
    <div v-if="isThumbnail" class="plan-thumbnail-info">
      <div
        v-for="(row, index) in normalizedThumbnailRows"
        :key="`${row.labelKey || 'row'}-${index}`"
        class="plan-thumbnail-info__row"
      >
        <TradingCardThumbnailIcon
          v-if="row.iconName"
          :name="row.iconName"
          :title="row.labelKey ? $t(row.labelKey) : row.label"
        />
        <strong v-else>{{ row.labelKey ? $t(row.labelKey) : row.label }}</strong>
        <span
          class="plan-thumbnail-info__value"
          :class="{ 'has-subtext': row.subtext }"
        >
          <span class="plan-thumbnail-info__main">
            <template v-if="Array.isArray(row.segments) && row.segments.length">
              <span
                v-for="(segment, segmentIndex) in row.segments"
                :key="`segment-${segmentIndex}`"
                class="plan-thumbnail-info__segment"
                :class="segment.className || ''"
              >
                {{ segment.text }}
              </span>
            </template>
            <template v-else>{{ row.value || '--' }}</template>
          </span>
          <span v-if="row.subtext" class="plan-thumbnail-info__subtext">
            {{ row.subtext }}
          </span>
        </span>
      </div>
    </div>
    <slot v-else :isExpanded="isExpanded" :toggleExpand="toggleExpand" />
  </div>
</template>

<style scoped>
@import '@/components/plans/base/plancard.css';
.plan-card :deep(.disabled-gear) {
  opacity: 0.3;
  cursor: not-allowed;
  pointer-events: none;
}

.plan-card {
  border: 1px solid var(--plan-border-color, var(--border-color));
  border-radius: 8px;
  background-color: var(--bg-header);
  overflow: visible;
  position: relative;
  margin-bottom: var(--plan-card-gap, 8px);
}
.plan-card.linked-highlight-cyan {
  border-color: #22d3ee !important;
  box-shadow:
    0 0 0 1px #22d3ee,
    0 0 10px rgba(34, 211, 238, 0.72);
  animation: pulse-linked-highlight-cyan 1.5s infinite ease-in-out;
  z-index: 20;
}

@keyframes pulse-linked-highlight-cyan {
  0% {
    box-shadow:
      0 0 0 1px #22d3ee,
      0 0 6px rgba(34, 211, 238, 0.64);
  }
  50% {
    box-shadow:
      0 0 0 1px #22d3ee,
      0 0 14px rgba(34, 211, 238, 0.9);
  }
  100% {
    box-shadow:
      0 0 0 1px #22d3ee,
      0 0 6px rgba(34, 211, 238, 0.64);
  }
}
.plan-card.has-alias-popup {
  z-index: 30;
}

.plan-card.is-long-plan::before {
  content: '';
  position: absolute;
  top: -1px;
  bottom: -1px;
  left: -1px;
  width: 4px;
  background-color: var(--accent-green);
  border-radius: 8px 0 0 8px;
  z-index: 1;
}

.plan-card.is-short-plan::before {
  content: '';
  position: absolute;
  top: -1px;
  bottom: -1px;
  left: -1px;
  width: 4px;
  background-color: var(--accent-red);
  border-radius: 8px 0 0 8px;
  z-index: 1;
}

.plan-card :deep(.cf-swing-panel),
.plan-card :deep(.cpm-panel) {
  background-color: var(--bg-body);
  padding: 12px 16px;
  display: flex;
  flex-direction: column;
  gap: 0px;
  border-bottom: 1px solid var(--plan-border-color, var(--border-color));
}

.plan-card :deep(.panel-row) {
  display: flex;
  justify-content: space-between;
  gap: 24px;
}

.plan-card :deep(.panel-item) {
  flex: 1;
  display: flex;
  align-items: center;
  font-size: 11px;
  white-space: nowrap;
}

.plan-card :deep(.panel-item .label) {
  color: var(--text-secondary);
  margin-right: 0;
}

.plan-card :deep(.panel-item .value) {
  color: var(--text-primary);
  font-weight: 500;
  font-family: var(--font-code-example);
  margin-left: 0;
}

.plan-card :deep(.panel-item .value.sub-label) {
  font-size: 9px;
  color: var(--text-tertiary);
  font-family: inherit;
  font-weight: normal;
  font-style: italic;
  opacity: 0.8;
}

.plan-card :deep(.dot-spacer) {
  flex: 1;
  border-bottom: 2px dotted var(--text-tertiary);
  opacity: 0.2;
  margin: 0 8px;
  height: 0;
  align-self: center;
}

.plan-card :deep(.eye-btn) {
  color: var(--text-tertiary);
  cursor: pointer;
  padding: 0 2px;
  margin-left: 4px;
}

.plan-card :deep(.eye-btn:hover) {
  color: var(--text-secondary);
}

.plan-card :deep(.accent-gold) {
  color: var(--accent-gold) !important;
  font-weight: 600;
}

.plan-card :deep(.text-green) {
  color: var(--accent-green);
  font-weight: 600;
}

.plan-card :deep(.text-red) {
  color: var(--accent-red);
  font-weight: 600;
}

.plan-card :deep(.plan-header) {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 5px 8px 5px 5px;
  cursor: pointer;
  border-bottom: 1px solid var(--plan-border-color, var(--border-color));
  user-select: none;
  border-top-left-radius: 8px;
  border-top-right-radius: 8px;
}

.plan-card.collapsed :deep(.plan-header) {
  border-bottom: none;
  border-bottom-left-radius: 8px;
  border-bottom-right-radius: 8px;
}

.plan-card :deep(.ph-left) {
  display: flex;
  align-items: center;
  gap: 8px;
}

.plan-card :deep(.plan-type-group) {
  display: flex;
  align-items: center;
  gap: 4.5px;
  flex: 0 0 auto;
  min-width: 0;
}

.plan-card :deep(.gear-btn) {
  color: var(--text-secondary);
  transition: all 0.2s;
  flex-shrink: 0;
  margin-right: -2px;
  position: relative;
}

.plan-card :deep(.gear-btn:hover) {
  color: var(--accent-gold);
  transform: rotate(30deg);
}

.plan-card :deep(.warn-config-glow) {
  animation: pulse-red-glow 1.5s infinite ease-in-out;
  border-color: var(--accent-red) !important;
}

@keyframes pulse-red-glow {
  0% {
    box-shadow: 0 0 3px rgba(246, 70, 93, 0.4);
  }
  50% {
    box-shadow: 0 0 8px rgba(246, 70, 93, 0.8);
  }
  100% {
    box-shadow: 0 0 3px rgba(246, 70, 93, 0.4);
  }
}

.plan-card :deep(.pending-config-glow) {
  animation: pulse-pending-glow 1.5s infinite ease-in-out;
  border-color: var(--text-tertiary) !important;
}

@keyframes pulse-pending-glow {
  0% {
    box-shadow: 0 0 3px rgba(183, 189, 198, 0.2);
  }
  50% {
    box-shadow: 0 0 8px rgba(183, 189, 198, 0.5);
  }
  100% {
    box-shadow: 0 0 3px rgba(183, 189, 198, 0.2);
  }
}

.plan-card :deep(.strat-tag-box) {
  background-color: var(--bg-segment);
  border: 1px solid var(--plan-border-color, var(--border-color));
  border-radius: 3px;
  padding: 2px 6px;
  box-sizing: border-box;
  display: flex;
  align-items: center;
  height: 20px;
}

.plan-card :deep(.plan-header-exchange-logo) {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: 0 0 auto;
  width: var(--task-logo-box-width, 18px);
  height: var(--task-logo-box-height, 18px);
  margin-top: var(--task-logo-offset-top, 0px);
  margin-left: calc(var(--task-logo-inline-tighten, -4px) + var(--task-logo-offset-left, 0px));
  margin-right: calc(var(--task-logo-inline-tighten, -4px) + var(--task-logo-offset-right, 0px));
  opacity: 0.96;
  background:
    linear-gradient(
      135deg,
      rgba(255, 255, 255, 0.96) 0%,
      rgba(214, 220, 228, 0.94) 24%,
      rgba(168, 176, 187, 0.9) 52%,
      rgba(116, 124, 136, 0.86) 76%,
      rgba(228, 233, 240, 0.9) 100%
    );
  -webkit-mask-image: var(--plan-exchange-logo-mask);
  mask-image: var(--plan-exchange-logo-mask);
  -webkit-mask-repeat: no-repeat;
  mask-repeat: no-repeat;
  -webkit-mask-position: center;
  mask-position: center;
  -webkit-mask-size: var(--task-logo-mask-size, contain);
  mask-size: var(--task-logo-mask-size, contain);
  filter:
    drop-shadow(0 0 0.55px rgba(255, 255, 255, 0.55))
    drop-shadow(0 1px 1px rgba(0, 0, 0, 0.58))
    drop-shadow(0 0 8px rgba(255, 255, 255, 0.08));
}

.plan-card :deep(.plan-header-exchange-logo.is-binance) {
  --task-logo-offset-top: -0.5px;
  --task-logo-offset-left: 0.5px;
  --task-logo-offset-right: 0px;
  --task-logo-mask-size: 77% auto;
}

.plan-card :deep(.plan-header-exchange-logo.is-bybit) {
  --task-logo-box-width: 20px;
  --task-logo-offset-top: -1px;
  --task-logo-offset-left: -0.5px;
  --task-logo-offset-right: -0.5px;
  --task-logo-mask-size: 100% auto;
}

.plan-card :deep(.plan-header-exchange-logo.is-bitget) {
  --task-logo-box-width: 19px;
  --task-logo-offset-top: -0.5px;
  --task-logo-offset-left: 0px;
  --task-logo-offset-right: 0px;
  --task-logo-mask-size: 93% auto;
}

.plan-card :deep(.plan-header-exchange-logo.is-okx) {
  --task-logo-box-width: 20px;
  --task-logo-offset-top: -0.5px;
  --task-logo-offset-left: -0.5px;
  --task-logo-offset-right: -0.5px;
  --task-logo-mask-size: 92% auto;
}

.plan-card :deep(.plan-header-exchange-logo.is-gate) {
  --task-logo-offset-top: 0px;
  --task-logo-offset-left: -0.5px;
  --task-logo-offset-right: 0px;
  --task-logo-mask-size: 73% auto;
}

.plan-card :deep(.plan-header-exchange-logo.is-hyperliquid) {
  --task-logo-offset-top: -0.5px;
  --task-logo-offset-left: -0.5px;
  --task-logo-offset-right: 0px;
  --task-logo-mask-size: 80% auto;
}

.plan-card :deep(.plan-title) {
  font-weight: 700;
  font-size: 10px;
  line-height: 1;
  color: var(--text-primary);
  white-space: nowrap;
  letter-spacing: 0.5px;
}

.plan-card :deep(.plan-id) {
  font-size: 11px;
  color: var(--text-tertiary);
  font-family: monospace;
  margin-right: 0px;
}

.plan-card :deep(.plan-id-prefix) {
  color: var(--text-tertiary);
}

.plan-card :deep(.plan-id-value) {
  color: var(--text-tertiary);
}

.plan-card :deep(.plan-id-value.is-light) {
  color: var(--text-primary);
}

.plan-card :deep(.tag) {
  font-size: 10px;
  padding: 2px 6px;
  border-radius: 3px;
  font-weight: 700;
  text-transform: uppercase;
  opacity: 0.9;
}

.plan-card :deep(.tag.status) {
  display: inline-flex;
  align-items: center;
  box-sizing: border-box;
  height: 18px;
  line-height: 1;
}

.plan-card :deep(.status.running) {
  background: var(--accent-green);
  color: #fff;
}

.plan-card :deep(.status.settling) {
  background: var(--accent-gold);
  color: #1e2329;
}

.plan-card :deep(.status.completed) {
  background: #3b82f6;
  color: #fff;
}

.plan-card :deep(.status.failed) {
  background: var(--accent-red);
  color: #fff;
}

.plan-card :deep(.status.partial) {
  background: #8b5cf6;
  color: #fff;
}

.plan-card :deep(.status.cancelled) {
  background: #f97316;
  color: #fff;
  border: none;
}

.plan-card :deep(.status.waiting) {
  background: #4b5563;
  color: #fff;
}

.plan-card :deep(.status.pending) {
  background: #455a64;
  color: #fff;
}

.plan-card :deep(.status.paused) {
  background: var(--status-paused-bg);
  color: var(--status-paused-color);
}

.plan-card :deep(.status.loading) {
  background: #607d8b;
  color: #fff;
  animation: pulse-opacity 1.5s infinite;
}

.plan-card :deep(.status.waiting_dispatch) {
  background-color: transparent;
  color: var(--text-tertiary);
  border: 1px solid var(--text-tertiary);
  font-weight: normal;
  opacity: 0.8;
}

.plan-card :deep(.status.draft) {
  background: rgba(255, 255, 255, 0.08);
  color: var(--text-primary);
  border: 1px solid var(--text-tertiary);
  font-weight: 600;
}

.plan-card :deep(.status.waiting_config) {
  background-color: transparent;
  color: var(--text-tertiary);
  border: 1px dashed var(--text-tertiary);
  font-weight: normal;
  opacity: 0.7;
}

@keyframes pulse-opacity {
  0% {
    opacity: 0.6;
  }
  50% {
    opacity: 1;
  }
  100% {
    opacity: 0.6;
  }
}

.plan-card :deep(.ph-right) {
  display: flex;
  gap: 4px;
  align-items: center;
}

.plan-card :deep(.ph-right > .alias-text),
.plan-card :deep(.ph-right > .plan-id) {
  margin-right: 0;
}

.plan-card :deep(.info-icon-wrapper) {
  position: relative;
  display: flex;
  align-items: center;
  cursor: help;
  height: 14px;
  margin-left: 0px;
  transition: margin-left 0.14s ease;
  z-index: 1;
}

.plan-card :deep(.info-icon-wrapper:hover),
.plan-card :deep(.info-icon-wrapper:focus-within) {
  z-index: 2602;
}

.plan-card :deep(.status-action-group + .info-icon-wrapper),
.plan-card :deep(.tag.status + .info-icon-wrapper) {
  margin-left: 2.5px;
}

.plan-card :deep(.status-action-group:hover + .info-icon-wrapper),
.plan-card :deep(.status-action-group:focus-within + .info-icon-wrapper),
.plan-card :deep(.status-action-group.has-alias-popup + .info-icon-wrapper) {
  margin-left: 1.5px;
}

.plan-card :deep(.info-icon:hover) {
  opacity: 0.8;
}

:global(body .floating-tooltip.base-plan-card-floating-tooltip) {
  padding: 4px 8px;
  color: var(--tooltip-text-primary);
  font-size: 11px;
  white-space: nowrap;
}

:global(.base-plan-card-floating-tooltip .tt-row) {
  margin-bottom: 2px;
}

:global(.base-plan-card-floating-tooltip .tt-row-fixed-id) {
  display: grid;
  grid-template-columns: auto minmax(52px, 1fr);
  align-items: center;
  column-gap: 12px;
  min-width: 160px;
}

:global(.base-plan-card-floating-tooltip .tt-row-fixed-id-value) {
  text-align: right;
}

:global(.base-plan-card-floating-tooltip .tt-divider) {
  height: 1px;
  background-color: var(--tooltip-border);
  margin: 4px 0;
  opacity: 0.5;
}

.plan-card :deep(.plan-body) {
  padding: 8px 8px;
  background-color: var(--bg-body);
  position: relative;
  border-bottom-left-radius: 8px;
  border-bottom-right-radius: 8px;
}

.plan-card :deep(.slots-wrapper) {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.plan-card :deep(.plan-progress-bar) {
  height: 3px;
  background: transparent;
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  z-index: 10;
}

.plan-card :deep(.pp-fill) {
  height: 100%;
  background-color: var(--accent-gold);
  width: 0%;
  transition: width 0.3s;
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.2);
}

.plan-card :deep(.icon-btn) {
  background: none;
  border: none;
  cursor: pointer;
  padding: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--text-tertiary);
  transition: color 0.2s ease;
}

.plan-card :deep(.icon-btn:hover) {
  color: var(--text-primary);
}

.plan-card :deep(.stop-btn) {
  border: 1px solid var(--accent-red);
  color: var(--accent-red);
  background: none;
  border-radius: 4px;
  font-size: 11px;
  cursor: pointer;
  padding: 2px 8px;
  transition: all 0.2s;
  display: inline-flex;
  align-items: center;
}

.plan-card :deep(.stop-btn:hover) {
  background: var(--accent-red);
  color: #fff;
}

.plan-card :deep(.stop-btn:disabled),
.plan-card :deep(.stop-btn:disabled:hover) {
  border-color: var(--border-color);
  color: var(--text-tertiary);
  background: none;
  cursor: not-allowed;
  opacity: 0.45;
}

.plan-card :deep(.start-btn) {
  border: 1px solid var(--accent-green);
  color: var(--accent-green);
  background: none;
  border-radius: 4px;
  font-size: 11px;
  cursor: pointer;
  padding: 2px 8px;
  transition: all 0.2s;
  display: inline-flex;
  align-items: center;
}

.plan-card :deep(.start-btn:hover) {
  background: var(--accent-green);
  color: #fff;
}

.plan-card :deep(.start-btn:disabled) {
  border-color: var(--text-tertiary);
  color: var(--text-tertiary);
}

.plan-card :deep(.add-slot-btn) {
  color: var(--text-secondary);
  transition: all 0.2s;
  flex-shrink: 0;
  margin-right: 2px;
  position: relative;
}

.plan-card :deep(.add-slot-btn::after) {
  content: '';
  position: absolute;
  top: -10px;
  bottom: -10px;
  left: -10px;
  right: -10px;
  cursor: pointer;
}

.plan-card :deep(.add-slot-btn:hover) {
  color: var(--accent-gold);
  transform: rotate(90deg);
}

.plan-card :deep(.tool-emoji-wrapper) {
  position: relative;
  display: flex;
  align-items: center;
}

.plan-card :deep(.status-action-group) {
  display: flex;
  align-items: center;
  position: relative;
  margin-left: -4px;
  --status-gap-tag-to-pin: 10px;
  --status-gap-pin-to-feed: 8px;
  --status-gap-feed-to-alias: 10px;
  --status-gap-alias-to-copy: 7px;
  --status-drawer-max-width: calc(
    52px + var(--status-gap-tag-to-pin) + var(--status-gap-pin-to-feed) +
      var(--status-gap-feed-to-alias) + var(--status-gap-alias-to-copy) +
      var(--status-drawer-extra-width, 0px)
  );
}

.plan-card :deep(.status-action-group::after) {
  content: '';
  position: absolute;
  top: -8px;
  right: -18px;
  bottom: -8px;
  width: 24px;
}

.plan-card :deep(.plan-type-group + .tag.status) {
  margin-left: -4px;
}

.plan-card :deep(.status-action-drawer) {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  gap: 0;
  width: max-content;
  max-width: 0;
  padding-left: 0;
  opacity: 0;
  transform: translateX(-8px);
  overflow: hidden;
  pointer-events: none;
  transition:
    max-width 0.14s ease,
    padding-left 0.14s ease,
    opacity 0.14s ease,
    transform 0.14s ease;
}

.plan-card :deep(.status-action-group:hover .status-action-drawer),
.plan-card :deep(.status-action-group:focus-within .status-action-drawer) {
  max-width: var(--status-drawer-max-width);
  padding-left: var(--status-gap-tag-to-pin);
  opacity: 1;
  transform: translateX(0);
  overflow: visible;
  pointer-events: auto;
}
.plan-card :deep(.status-action-group.has-alias-popup) {
  z-index: 2400;
}
.plan-card :deep(.status-action-group.has-alias-popup .status-action-drawer) {
  z-index: 2401;
}
.plan-card :deep(.status-action-drawer .tool-icon-btn) {
  margin-left: 0;
  flex-shrink: 0;
}
.plan-card :deep(.status-action-drawer > .pin-btn + .feed-mode-tooltip-trigger) {
  margin-left: 10px;
}
.plan-card :deep(.status-action-drawer > .feed-mode-tooltip-trigger + .tool-emoji-wrapper) {
  margin-left: 10px;
}
.plan-card :deep(.status-action-drawer > .tool-emoji-wrapper + .copy-plan-btn) {
  margin-left: 7px;
}
.plan-card :deep(.pin-btn-persistent) {
  margin-left: 0;
}

.plan-card :deep(.tool-icon-btn) {
  width: 13px;
  height: 13px;
  margin-left: 2px;
  cursor: pointer;
  color: var(--text-tertiary);
  transition: all 0.2s ease;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  user-select: none;
  border: none;
  background: transparent;
  padding: 0;
  appearance: none;
}

.plan-card :deep(.tool-icon-btn svg) {
  width: 100%;
  height: 100%;
}

.plan-card :deep(.copy-plan-btn svg) {
  width: 11px;
  height: 11px;
  pointer-events: none;
}

.plan-card :deep(.copy-plan-btn) {
  position: relative;
  z-index: 1;
}

.plan-card :deep(.copy-plan-btn::after) {
  content: '';
  position: absolute;
  top: -8px;
  right: -8px;
  bottom: -8px;
  left: -8px;
}

.plan-card :deep(.status-action-drawer > .tool-emoji-wrapper + .copy-plan-btn) {
  z-index: 1;
}

.plan-card :deep(.tool-icon-btn:hover) {
  color: var(--text-primary);
  transform: scale(1.1);
}

.plan-card :deep(.tool-icon-btn.pin-btn.active) {
  color: var(--text-primary);
  filter: drop-shadow(0 0 2px rgba(255, 255, 255, 0.4));
}

.plan-card :deep(.feed-mode-btn) {
  position: relative;
  border: none;
  background: transparent;
  padding: 0;
  appearance: none;
}

.plan-card :deep(.feed-mode-btn svg) {
  transform: translateY(-0.01px);
}

.plan-card :deep(.feed-mode-btn::after) {
  content: '';
  position: absolute;
  top: -8px;
  right: -8px;
  bottom: -8px;
  left: -8px;
}

.plan-card :deep(.feed-mode-btn.disabled) {
  color: var(--text-tertiary);
  opacity: 0.45;
  cursor: not-allowed;
}

.plan-card :deep(.feed-mode-btn.disabled:hover) {
  color: var(--text-tertiary);
  transform: none;
}

.plan-card :deep(.alias-btn svg) {
  transform: translateY(1.5px);
}

.plan-card :deep(.alias-btn) {
  position: relative;
  width: 13px;
  height: 13px;
}

.plan-card :deep(.alias-btn::after) {
  content: '';
  position: absolute;
  top: -8px;
  right: -8px;
  bottom: -8px;
  left: -8px;
}

.plan-card :deep(.alias-popup) {
  position: absolute;
  top: 130%;
  left: 50%;
  transform: translateX(-50%);
  background-color: #2b3139;
  border: 1px solid var(--border-color);
  padding: 4px;
  border-radius: 4px;
  display: flex;
  align-items: center;
  gap: 4px;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.3);
  z-index: 2600;
  min-width: 190px;
}

.plan-card :deep(.alias-popup::after) {
  content: '';
  position: absolute;
  bottom: 100%;
  left: 50%;
  margin-left: -5px;
  border-width: 5px;
  border-style: solid;
  border-color: transparent transparent #2b3139 transparent;
}

.plan-card :deep(.alias-input) {
  background-color: #1e2329;
  border: 1px solid #474d57;
  color: var(--text-primary);
  font-size: 12px;
  padding: 2px 6px;
  border-radius: 2px;
  outline: none;
  width: 150px;
}

.plan-card :deep(.alias-text) {
  font-weight: 600;
  color: var(--text-primary);
  font-size: 11px;
  margin-right: 0px;
  letter-spacing: 0.5px;
  background: rgba(255, 255, 255, 0.05);
  padding: 1px 6px;
  border-radius: 4px;
  display: inline-flex;
  align-items: center;
  white-space: pre;
  height: 20px;
}

.plan-card :deep(.fake-plan-identity-text .plan-id-value) {
  color: var(--accent-gold);
}

.plan-card :deep(.pm-auto-alias-outcome--yes) {
  color: var(--accent-blue-base);
}

.plan-card :deep(.pm-auto-alias-outcome--no) {
  color: var(--accent-orange-base);
}

.plan-card :deep(.tree-start-btn) {
  border: 1px solid var(--accent-green);
  color: var(--accent-green);
  background: none;
  border-radius: 4px;
  font-size: 11px;
  cursor: pointer;
  padding: 2px 8px;
  transition: all 0.2s;
  margin-right: 0px;
  display: inline-flex;
  align-items: center;
}

.plan-card :deep(.tree-start-btn:hover) {
  background: var(--accent-green);
  color: #fff;
}

.plan-card :deep(.fill-btn) {
  border: 1px solid var(--accent-gold);
  color: var(--accent-gold);
  background: rgba(252, 213, 53, 0.1);
  border-radius: 4px;
  font-size: 11px;
  cursor: pointer;
  padding: 2px 8px;
  transition: all 0.2s;
  white-space: nowrap;
  display: inline-flex;
  align-items: center;
}

.plan-card :deep(.fill-btn:hover) {
  background: var(--accent-gold);
  color: #1e2329;
}

.plan-card :deep(.refresh-inline-btn) {
  position: relative !important;
  right: auto !important;
  top: auto !important;
  margin-left: 6px;
  height: 16px !important;
  width: 16px !important;
  display: inline-flex !important;
  align-items: center;
  justify-content: center;
  transform: translateY(2px);
  cursor: pointer;
  z-index: 10;
  color: var(--text-tertiary) !important;
}

.plan-card :deep(.refresh-inline-btn:hover) {
  color: var(--accent-gold) !important;
}

.plan-card :deep(.manual-refresh-icon) {
  margin-left: 6px;
  cursor: pointer;
  color: var(--text-tertiary);
  opacity: 0.7;
  transition: all 0.2s;
  transform: translateY(1px);
}

.plan-card :deep(.manual-refresh-icon:hover) {
  color: var(--accent-gold);
  opacity: 1;
  transform: translateY(1px) rotate(180deg);
}

.plan-card :deep(.start-btn-wrapper) {
  display: inline-flex;
  align-items: center;
  cursor: help;
}

.plan-card :deep(.pause-btn) {
  color: var(--text-secondary);
  transition: color 0.2s;
  background: transparent !important;
  border: none !important;
  width: 16px;
  height: 16px;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 0;
}

.plan-card :deep(.pause-btn:hover) {
  color: var(--accent-gold);
}

.plan-card :deep(.pause-btn.is-paused) {
  color: var(--text-secondary);
  animation: pulse-glow 1.5s infinite ease-in-out;
  background-color: transparent !important;
  box-shadow: none !important;
}

.plan-card :deep(.pause-btn.is-paused:hover) {
  color: var(--accent-gold);
}

.plan-card :deep(.gear-btn.disabled-gear) {
  cursor: help !important;
  opacity: 0.5;
  pointer-events: auto !important;
}

.plan-card :deep(.mass-close-btn) {
  background: transparent;
  border: 1px solid;
  padding: 2px 8px;
  font-size: 11px;
  border-radius: 4px;
  margin-right: 0px;
  cursor: pointer;
  transition: all 0.2s;
}

.plan-card :deep(.mass-close-btn:hover) {
  opacity: 0.8;
}

.plan-card :deep(.mass-close-btn.chase) {
  color: #ffd700;
  border-color: #ffd700;
}

.plan-card :deep(.mass-close-btn.chase:hover) {
  background: rgba(255, 215, 0, 0.1);
}

.plan-card :deep(.mass-close-btn.market) {
  color: #9370db;
  border-color: #9370db;
}

.plan-card :deep(.mass-close-btn.market:hover) {
  background: rgba(147, 112, 219, 0.1);
}
</style>
