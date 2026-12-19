<script setup>
import { computed, ref, watch } from 'vue'
import { tGlobal } from '@/i18n'
import api from '@/services/api/client'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import PlanCardBase from '../base/Base_PlanCard.vue'
import { useGridPlanCard, useGridPlanOrderRows } from './useGridPlanCard'
import { SlotIconCopy } from '../base/Base_PlanSlot.vue'
import { usePlanStore } from '@/composables/plan/usePlanStore'
import { useBaseData } from '@/composables/app/useBaseData'
import { useToast } from '@/composables/shared/useToast'
import { appendPlanTradingIdentityToPayload } from '@/composables/plan/planTradingIdentity'
import { fmtTime, formatPnlDisplay } from '@/components/plans/base/planDisplayFormatters'
import { FEED_MODE_PRECISION } from '@/utils/feedMode'
import { requiresHyperliquidPlanLastFeed } from './hyperliquidLastFeed'
import {
  formatPmCentsConfirmText,
  getPmCentSymbol,
} from '@/components/strategies/predictionMarket/pmShared'

const props = defineProps({
  plan: { type: Object, required: true },
  activeContext: { type: Object, default: null },
  globalTasks: { type: Object, default: () => ({}) },
  isPinned: { type: Boolean, default: false },
  planAlias: { type: String, default: '' },
  planAliasSegments: { type: Array, default: () => [] },
  allAliases: { type: Object, default: () => ({}) },
  availableAccounts: { type: Array, default: () => [] },
  isOptimisticPlan: { type: Boolean, default: false },
  thumbnailRows: { type: Array, default: () => [] },
  isFiveTileColumns: { type: Boolean, default: false },
})

const emit = defineEmits([
  'open-settings',
  'cancel-plan',
  'copy-plan',
  'delete-plan',
  'toggle-pin',
  'update-alias',
])

const { localPlans } = usePlanStore()
const { confirmConfig, actionConfirmConfig } = useBaseData()
const { addToast } = useToast()
const PLAN_CARD_GRID01_RUNTIME_BOOK_EXPANDED_STORAGE_KEY01 = 'plan_card_grid02_runtime_book_expanded'
const PLAN_CARD_GRID01_RETURN_RATE_VISIBILITY_STORAGE_KEY01 =
  'plan_card_grid02_return_rate_visibility'
const PLAN_CARD_GRID02_ORDER_MODE_HINT_DISMISSED_STORAGE_KEY_PREFIX01 =
  'plan_card_grid02_order_mode_hint_dismissed_v1'
const GRID02_CARD_ORDER_DISPLAY_NOMINAL01 = 'NOMINAL'
const GRID02_CARD_ORDER_DISPLAY_ACTUAL01 = 'ACTUAL'
const grid02CardOrderModeIconFrameStroke01 = 'rgba(150, 162, 182, 0.52)'
const grid02CardOrderModeIconNominalStroke01 = 'var(--text-primary)'
const grid02CardOrderModeIconActualStroke01 = 'var(--accent-gold)'

const grid02CardGetOrderModeHintScopeKey01 = () => {
  const planId01 = String(props.plan?.plan_id || '').trim()
  if (planId01) return planId01
  const fallbackType01 = String(props.plan?.type || 'plan_grid02').trim()
  const symbol01 = String(props.plan?.params?.symbol || '')
    .trim()
    .toUpperCase()
  return `${fallbackType01}:${symbol01 || 'DRAFT'}`
}

const grid02CardGetOrderModeHintStorageKey01 = () =>
  `${PLAN_CARD_GRID02_ORDER_MODE_HINT_DISMISSED_STORAGE_KEY_PREFIX01}:${grid02CardGetOrderModeHintScopeKey01()}`

const grid02CardReadOrderModeHintDismissed01 = () => {
  try {
    return (
      typeof localStorage !== 'undefined' &&
      localStorage.getItem(grid02CardGetOrderModeHintStorageKey01()) === '1'
    )
  } catch {
    return false
  }
}

const grid02CardWriteOrderModeHintDismissed01 = () => {
  try {
    if (typeof localStorage !== 'undefined') {
      localStorage.setItem(grid02CardGetOrderModeHintStorageKey01(), '1')
    }
  } catch {
    //
  }
}

const {
  isRealizedPnlVisible,
  isUnrealizedPnlVisible,
  isReturnRateVisible,
  remotePlan: grid01CardRemotePlanData01,
  params: grid01CardParams01,
  stats: grid01CardStats01,
  buildCopyPlanPayload: grid01CardBuildCopyPlanPayload01,
  handleFeedModeUpdate: grid01CardHandlePlanFeedModeUpdate01,
  planStatus: grid01CardDisplayStatus01,
  isPlanReallyOver,
  isPlanTerminal,
  statusClass: grid01CardStatusClass01,
  shouldShowRuntimeBook: grid01CardShouldShowRuntimeBook01,
  fallbackRecords: grid01CardFallbackRecords01,
  shouldShowFallbackOnly: grid01CardShouldShowFallbackOnly01,
  isRuntimeBookExpanded: grid01CardIsRuntimeBookExpanded01,
  progressText: grid01CardProgressText01,
  cancelLabel: grid01CardCancelBtnLabel01,
  pairedCountText: grid01CardPairedCountText01,
  returnRateText: grid01CardReturnRateText01,
} = useGridPlanCard(props, {
  planType: 'plan_both_grid02',
  draftScope: 'draft_grid02',
  returnRateKey: PLAN_CARD_GRID01_RETURN_RATE_VISIBILITY_STORAGE_KEY01,
  bookExpandedKey: PLAN_CARD_GRID01_RUNTIME_BOOK_EXPANDED_STORAGE_KEY01,
})

const grid01CardGetSelectedAccountId01 = () => localStorage.getItem('trade_selected_account') || ''

const grid01CardPlanTitle01 = computed(() => 'GRID02')

const grid01CardPlanDirectionClass01 = computed(() => {
  const gridType01 = String(grid01CardParams01.value.gridType || '').toUpperCase()
  if (gridType01 === 'LONG') return 'is-long-plan'
  if (gridType01 === 'SHORT') return 'is-short-plan'
  return 'is-neutral-plan'
})

const grid02CardNormalizeOutcomeText01 = (value01) =>
  String(value01 || '')
    .trim()
    .toUpperCase()

const grid02CardResolveOutcomeSideFromParams01 = (params01 = {}) =>
  grid02CardNormalizeOutcomeText01(
    params01.outcomeSide ||
      params01.outcome_side ||
      params01.outcome_label_raw ||
      params01.outcomeLabelRaw,
  )

const grid02CardResolveOutcomeLabelFromParams01 = (params01 = {}, side01 = '') => {
  const normalizedSide01 = grid02CardNormalizeOutcomeText01(side01)
  const labels01 = params01.outcome_labels || params01.outcomeLabels || {}
  let labelText01 = ''
  if (normalizedSide01 === 'YES') {
    labelText01 = labels01.yes || labels01.YES || labels01.left
  } else if (normalizedSide01 === 'NO') {
    labelText01 = labels01.no || labels01.NO || labels01.right
  }
  const normalizedLabel01 = String(labelText01 || '').trim()
  if (normalizedLabel01) return normalizedLabel01
  return normalizedSide01 ? normalizedSide01.toLowerCase() : ''
}

const grid02CardSelectedOutcomeLabelFromParams01 = (params01 = {}) => {
  const selectedLabel01 = String(
    params01.outcome_label_display || params01.outcomeLabelDisplay || '',
  ).trim()
  if (selectedLabel01) return selectedLabel01
  return grid02CardResolveOutcomeLabelFromParams01(
    params01,
    grid02CardResolveOutcomeSideFromParams01(params01),
  )
}

const grid02CardResolveOutcomeToneClass01 = (value01) => {
  const normalized01 = grid02CardNormalizeOutcomeText01(value01)
  if (normalized01 === 'YES') return 'grid02-card-outcome-token-yes01'
  if (normalized01 === 'NO') return 'grid02-card-outcome-token-no01'
  return ''
}

const grid01CardBaseCoin01 = computed(
  () =>
    grid02CardSelectedOutcomeLabelFromParams01(grid01CardParams01.value) ||
    tGlobal('plan.plan_grid02.text.share_unit'),
)

const grid01CardQuoteCoin01 = computed(() => {
  const rawQuote01 =
    grid01CardParams01.value.quoteCurrency ||
    grid01CardParams01.value.quote_currency ||
    grid01CardParams01.value.quote ||
    ''
  if (rawQuote01) return String(rawQuote01).trim().toUpperCase()

  const rawSymbol01 = String(grid01CardParams01.value.symbol || '').trim().toUpperCase()
  if (rawSymbol01.includes('/')) return rawSymbol01.split('/')[1]
  if (rawSymbol01.includes('-')) return rawSymbol01.split('-')[1]
  return 'USDC'
})

const grid01CardResolveDisplaySymbolFromParams01 = (params01 = {}) => {
  const marketLabel01 = String(
    params01.market_label_display ||
      params01.marketLabelDisplay ||
      params01.market_question ||
      params01.marketQuestion ||
      '',
  ).trim()
  const outcomeLabel01 = grid02CardSelectedOutcomeLabelFromParams01(params01)
  if (marketLabel01 && outcomeLabel01) return `${marketLabel01} [${outcomeLabel01}]`
  if (outcomeLabel01) return outcomeLabel01
  return String(params01.symbol || params01.tokenId || params01.token_id || '').trim().replace(/\//g, '-')
}

const grid01CardDisplaySymbol01 = computed(() =>
  grid01CardResolveDisplaySymbolFromParams01(grid01CardParams01.value),
)

const grid02CardDisplaySymbolParts01 = computed(() => {
  const symbolText01 = String(grid01CardDisplaySymbol01.value || '--')
  const outcomeText01 = String(grid01CardBaseCoin01.value || '').trim()
  if (!symbolText01 || !outcomeText01) {
    return { prefix01: symbolText01 || '--', outcome01: '', suffix01: '', outcomeClass01: '' }
  }

  const index01 = symbolText01.toLowerCase().lastIndexOf(outcomeText01.toLowerCase())
  if (index01 < 0) {
    return { prefix01: symbolText01, outcome01: '', suffix01: '', outcomeClass01: '' }
  }

  return {
    prefix01: symbolText01.slice(0, index01),
    outcome01: symbolText01.slice(index01, index01 + outcomeText01.length),
    suffix01: symbolText01.slice(index01 + outcomeText01.length),
    outcomeClass01: grid02CardResolveOutcomeToneClass01(
      grid02CardResolveOutcomeSideFromParams01(grid01CardParams01.value),
    ),
  }
})

const grid02CardTokenId01 = computed(() =>
  String(
    grid01CardParams01.value.selectedTokenId ||
      grid01CardParams01.value.selected_token_id ||
      grid01CardParams01.value.tokenId ||
      grid01CardParams01.value.token_id ||
      grid01CardParams01.value.symbol ||
      grid01CardRemotePlanData01.value?.token_id ||
      props.plan?.token_id ||
      '',
  ).trim(),
)

const grid02CardCopyTokenId01 = async () => {
  if (!grid02CardTokenId01.value || !navigator?.clipboard?.writeText) return
  try {
    await navigator.clipboard.writeText(grid02CardTokenId01.value)
  } catch (error01) {
    console.error('[PlanCard_Grid02] Failed to copy token id', error01)
  }
}

const grid01CardAccountText01 = computed(() => {
  const params01 = grid01CardParams01.value
  const accountText01 = String(params01.account_desc || params01.account || '').trim()
  return accountText01 || tGlobal('plan.plan_card_grid01.text.not_selected')
})

const grid01CardParseNumber01 = (value01) => {
  const parsed01 = Number.parseFloat(value01)
  return Number.isFinite(parsed01) ? parsed01 : 0
}

const grid01CardFormatNumber01 = (value01, precision01 = 2) => {
  if (!Number.isFinite(value01)) return '--'
  const safePrecision01 = Math.max(0, Math.min(8, precision01))
  const fixedText01 = Number(value01).toFixed(safePrecision01)
  if (safePrecision01 <= 0) return fixedText01
  return fixedText01.replace(/(\.\d*?[1-9])0+$/, '$1').replace(/\.0+$/, '')
}

const grid01CardFormatQuote01 = (value01, precision01 = 2) => {
  if (!Number.isFinite(value01)) return '--'
  return Number(value01).toFixed(precision01)
}

const grid02CardNormalizeAxisPrice01 = (value01) => {
  const numeric01 = Number.parseFloat(String(value01 ?? '').trim())
  if (!Number.isFinite(numeric01) || numeric01 <= 0) return 0
  return numeric01 > 1 ? numeric01 / 100 : numeric01
}

const grid01CardFormatPrice01 = (value01) =>
  formatPmCentsConfirmText(grid02CardNormalizeAxisPrice01(value01), {
    fallback: '--',
    allowZero: false,
  })

const grid02CardEscapeRegExp01 = (value01) =>
  String(value01 || '').replace(/[.*+?^${}()|[\]\\]/g, '\\$&')

const grid02CardFormatSpacedCentsText01 = (value01) => {
  const text01 = String(value01 || '').trim()
  const centSymbol01 = getPmCentSymbol()
  if (!text01 || !centSymbol01) return text01
  return text01.replace(
    new RegExp(`\\s*${grid02CardEscapeRegExp01(centSymbol01)}`, 'g'),
    ` ${centSymbol01}`,
  )
}

const grid02CardOrderBookCentsPrecision01 = computed(() => {
  const tickSize01 = grid01CardParseNumber01(grid01CardParams01.value.tickSize)
  const centsTick01 = tickSize01 * 100
  if (!(centsTick01 > 0)) return 1
  if (centsTick01 >= 1) return 0
  return Math.min(6, Math.max(0, Math.ceil(Math.abs(Math.log10(centsTick01)) - 1e-9)))
})

const grid02CardFormatNominalOrderPrice01 = (value01) => {
  const axisPrice01 = grid02CardNormalizeAxisPrice01(value01)
  if (!(axisPrice01 > 0)) return '--'
  const precision01 = grid02CardOrderBookCentsPrecision01.value
  const factor01 = 10 ** precision01
  const roundedCents01 = Math.round(axisPrice01 * 100 * factor01) / factor01
  return formatPmCentsConfirmText(roundedCents01 / 100, {
    fallback: '--',
    allowZero: false,
  })
}

const grid02CardFormatOrderBookPrice01 = (order01) =>
  grid02CardIsActualOrderDisplay01.value
    ? grid01CardFormatPrice01(order01?.price)
    : grid02CardFormatNominalOrderPrice01(order01?.price)

const grid02CardBuildOrderBookPriceParts01 = (order01) => {
  const priceText01 = grid02CardFormatOrderBookPrice01(order01)
  const suffix01 = getPmCentSymbol()
  if (!suffix01 || !priceText01.endsWith(suffix01)) {
    return { amount01: priceText01, suffix01: '' }
  }
  return {
    amount01: priceText01.slice(0, -suffix01.length).trim(),
    suffix01,
  }
}

const grid01CardFormatPriceRange01 = (params01 = {}) => {
  const lowerText01 = grid01CardFormatPrice01(params01.priceLower ?? params01.price_lower)
  const upperText01 = grid01CardFormatPrice01(params01.priceUpper ?? params01.price_upper)
  if (lowerText01 !== '--' && upperText01 !== '--') {
    return `${grid02CardFormatSpacedCentsText01(lowerText01)} ~ ${grid02CardFormatSpacedCentsText01(
      upperText01,
    )}`
  }

  const text01 = String(params01.priceRangeText || params01.price_range_text || '').trim()
  if (!text01) return `${lowerText01} ~ ${upperText01}`
  return grid02CardFormatSpacedCentsText01(text01).replace(/\s*~\s*/g, ' ~ ')
}

const grid02CardSpecificMarketName01 = computed(() => {
  const params01 = grid01CardParams01.value
  return (
    String(
      params01.event_title ||
        params01.eventTitle ||
        params01.market_question ||
        params01.marketQuestion ||
        params01.title ||
        params01.market_label_display ||
        params01.marketLabelDisplay ||
        '',
    ).trim() ||
    grid01CardDisplaySymbol01.value ||
    '--'
  )
})

const grid02CardResolveOppositeOutcomeSide01 = (side01) => {
  const normalized01 = grid02CardNormalizeOutcomeText01(side01)
  if (normalized01 === 'YES') return 'NO'
  if (normalized01 === 'NO') return 'YES'
  return ''
}

const grid02CardBuildOutcomeDirectionParts01 = (params01 = {}) => {
  const selectedSide01 = grid02CardResolveOutcomeSideFromParams01(params01)
  const selectedLabel01 = grid02CardSelectedOutcomeLabelFromParams01(params01)
  if (!selectedLabel01) return { value01: '--', parts01: [] }
  const toneClass01 = grid02CardResolveOutcomeToneClass01(selectedSide01)
  if (!toneClass01) return { value01: selectedLabel01, parts01: [] }
  return {
    value01: '',
    parts01: [{ text01: selectedLabel01, class01: toneClass01 }],
  }
}

const grid02CardBuildPerOrderQtyParts01 = (params01 = {}) => {
  const fallbackText01 = String(
    params01.perOrderQtyText || params01.per_order_qty_text || '',
  ).trim()
  const qtyValue01 = grid01CardParseNumber01(params01.perOrderQty ?? params01.per_order_qty)
  const qtyText01 = qtyValue01 > 0 ? grid01CardFormatNumber01(qtyValue01, 8) : ''
  const gridType01 = String(params01.gridType || params01.grid_type || '').toUpperCase()
  const selectedSide01 = grid02CardResolveOutcomeSideFromParams01(params01)

  if (gridType01 !== 'NEUTRAL' || !qtyText01 || !['YES', 'NO'].includes(selectedSide01)) {
    return {
      value01:
        fallbackText01 || (qtyText01 ? `${qtyText01} ${grid01CardBaseCoin01.value}` : '--'),
      parts01: [],
    }
  }

  const oppositeSide01 = grid02CardResolveOppositeOutcomeSide01(selectedSide01)
  return {
    value01: '',
    parts01: [
      { text01: qtyText01, class01: '' },
      { text01: ' ', class01: '' },
      {
        text01: grid02CardSelectedOutcomeLabelFromParams01(params01),
        class01: grid02CardResolveOutcomeToneClass01(selectedSide01),
      },
      { text01: ' / ', class01: 'grid02-card-tooltip-muted01' },
      {
        text01: grid02CardResolveOutcomeLabelFromParams01(params01, oppositeSide01),
        class01: grid02CardResolveOutcomeToneClass01(oppositeSide01),
      },
    ],
  }
}

const grid02CardFormatInitialShareQtyText01 = (value01) => {
  const text01 = String(value01 || '').trim()
  if (!text01) return ''
  const qtyValue01 = Number.parseFloat(text01)
  if (!Number.isFinite(qtyValue01) || qtyValue01 <= 0) return text01
  return `${grid01CardFormatNumber01(qtyValue01, 8)} ${tGlobal('ui.backend.text.unit_shares')}`
}

const grid01CardFormatTriggerSymbol01 = (value01) => {
  if (value01 === '>=') return '≥'
  if (value01 === '<=') return '≤'
  return String(value01 || '').trim()
}

const grid01CardResolvePriceTriggerText01 = (params01) => {
  const hasPriceTrigger01 =
    String(params01.triggerEnabledPrice || '').toLowerCase() === 'true' ||
    !!params01.triggerEnabledPrice ||
    grid01CardParseNumber01(params01.triggerPrice) > 0

  if (!hasPriceTrigger01) return tGlobal('plan.plan_grid02.text.create_behavior_none')

  return `${grid01CardFormatTriggerSymbol01(params01.triggerCondition)} ${grid01CardFormatPrice01(
    grid01CardParseNumber01(params01.triggerPrice),
  )}`
}

const grid01CardFormatPnl01 = (value01) => formatPnlDisplay(value01)

const grid01CardResolveGridTypeLabel01 = (gridType01) => {
  if (gridType01 === 'LONG') return tGlobal('plan.plan_grid02.text.long_grid')
  if (gridType01 === 'SHORT') return tGlobal('plan.plan_grid02.text.short_grid')
  return tGlobal('plan.plan_grid02.text.neutral_grid')
}

const grid01CardResolveDistributionLabel01 = (distribution01) => {
  if (distribution01 === 'GEOM') return tGlobal('plan.plan_grid02.text.geometric_grid')
  return tGlobal('plan.plan_grid02.text.arithmetic_grid')
}

const grid01CardResolveCreateBehaviorLabel01 = (behavior01) => {
  if (behavior01 === 'MARKET') return tGlobal('plan.plan_grid02.text.create_behavior_market')
  return tGlobal('plan.plan_grid02.text.create_behavior_none')
}

const grid01CardResolveTerminateBehaviorLabel01 = (behavior01) => {
  if (behavior01 === 'MARKET_CLOSE_ALL') {
    return tGlobal('plan.plan_grid02.text.terminate_behavior_market_close_all')
  }
  return tGlobal('plan.plan_grid02.text.terminate_behavior_keep_position')
}

const grid01CardResolveConditionLabel01 = (kind01, mode01, value01, gridType01) => {
  const normalizedMode01 = String(mode01 || '')
    .trim()
    .toUpperCase()
  const normalizedValue01 = String(value01 ?? '').trim()
  const normalizedGridType01 = String(gridType01 || '')
    .trim()
    .toUpperCase()
  if (normalizedMode01 === 'NONE') return tGlobal('plan.plan_grid02.text.create_behavior_none')
  if (!normalizedValue01) return tGlobal('plan.plan_grid02.text.create_behavior_none')

  let compareText01 = tGlobal('plan.plan_grid02.text.condition_compare_gte')
  if (normalizedMode01 === 'PRICE' && normalizedGridType01 === 'NEUTRAL') {
    compareText01 = tGlobal('plan.plan_grid02.text.condition_compare_cross')
  } else if (kind01 === 'SL') {
    compareText01 = tGlobal('plan.plan_grid02.text.condition_compare_lte')
    if (normalizedMode01 === 'PRICE' && normalizedGridType01 === 'SHORT') {
      compareText01 = tGlobal('plan.plan_grid02.text.condition_compare_gte')
    }
  } else if (normalizedMode01 === 'PRICE' && normalizedGridType01 === 'SHORT') {
    compareText01 = tGlobal('plan.plan_grid02.text.condition_compare_lte')
  }

  if (normalizedMode01 === 'PRICE') {
    return `${tGlobal(
      kind01 === 'TP' ? 'plan.plan_grid02.text.tp_mode_price' : 'plan.plan_grid02.text.sl_mode_price',
    )} ${compareText01} ${grid01CardFormatPrice01(normalizedValue01)}`
  }

  if (normalizedMode01 === 'PROFIT') {
    return `${tGlobal('plan.plan_grid02.text.tp_mode_profit_amount')} ${compareText01} ${normalizedValue01} ${grid01CardQuoteCoin01.value}`
  }

  if (normalizedMode01 === 'LOSS') {
    return `${tGlobal('plan.plan_grid02.text.sl_mode_loss_amount')} ${compareText01} -${normalizedValue01} ${grid01CardQuoteCoin01.value}`
  }

  return `${tGlobal('plan.plan_grid02.text.tp_mode_return_rate')} ${compareText01} ${kind01 === 'TP' ? '' : '-'}${normalizedValue01}%`
}

const grid01CardCurrentPriceValue01 = computed(() => {
  const statsPrice01 = grid01CardParseNumber01(grid01CardStats01.value.current_price)
  if (statsPrice01 > 0) return statsPrice01
  return 0
})

const grid01CardLowerPrice01 = computed(() => grid01CardParseNumber01(grid01CardParams01.value.priceLower))
const grid01CardUpperPrice01 = computed(() => grid01CardParseNumber01(grid01CardParams01.value.priceUpper))

const grid01CardPriceZoneText01 = computed(() => {
  const currentPrice01 = grid01CardCurrentPriceValue01.value
  if (currentPrice01 <= 0) return ''
  if (grid01CardLowerPrice01.value > 0 && currentPrice01 < grid01CardLowerPrice01.value) {
    return tGlobal('plan.plan_card_grid01.text.below_grid')
  }
  if (grid01CardUpperPrice01.value > 0 && currentPrice01 > grid01CardUpperPrice01.value) {
    return tGlobal('plan.plan_card_grid01.text.above_grid')
  }
  return ''
})

const grid02CardOrderDisplayMode01 = ref(GRID02_CARD_ORDER_DISPLAY_NOMINAL01)
const grid02CardOrderModeHintDismissed01 = ref(grid02CardReadOrderModeHintDismissed01())
const grid02CardSyncOrderModeHintDismissed01 = () => {
  grid02CardOrderModeHintDismissed01.value = grid02CardReadOrderModeHintDismissed01()
}
const grid02CardIsActualOrderDisplay01 = computed(
  () => grid02CardOrderDisplayMode01.value === GRID02_CARD_ORDER_DISPLAY_ACTUAL01,
)
const grid02CardOrderModeLeftArrowStroke01 = computed(() =>
  grid02CardIsActualOrderDisplay01.value
    ? grid02CardOrderModeIconActualStroke01
    : grid02CardOrderModeIconNominalStroke01,
)
const grid02CardOrderModeRightArrowStroke01 = computed(() =>
  grid02CardIsActualOrderDisplay01.value
    ? grid02CardOrderModeIconActualStroke01
    : grid02CardOrderModeIconNominalStroke01,
)
const grid02CardOrderModeTooltip01 = computed(() =>
  grid02CardIsActualOrderDisplay01.value
    ? tGlobal('plan.plan_card_grid01.tooltip.order_display_actual')
    : tGlobal('plan.plan_card_grid01.tooltip.order_display_nominal'),
)
const grid02CardDismissOrderModeHint01 = () => {
  if (grid02CardOrderModeHintDismissed01.value) return
  grid02CardOrderModeHintDismissed01.value = true
  grid02CardWriteOrderModeHintDismissed01()
}
const grid02CardToggleOrderDisplayMode01 = () => {
  grid02CardDismissOrderModeHint01()
  grid02CardOrderDisplayMode01.value = grid02CardIsActualOrderDisplay01.value
    ? GRID02_CARD_ORDER_DISPLAY_NOMINAL01
    : GRID02_CARD_ORDER_DISPLAY_ACTUAL01
}

watch(
  () => grid02CardGetOrderModeHintStorageKey01(),
  () => {
    grid02CardSyncOrderModeHintDismissed01()
  },
)

const grid02CardRawOrderItems01 = computed(() => {
  const normalizeOrders01 = (rawOrders01, nominalSide01) =>
    (Array.isArray(rawOrders01) ? rawOrders01 : [])
      .filter((order01) => order01 && typeof order01 === 'object')
      .map((order01) => ({
        ...order01,
        nominal_book_side01: nominalSide01,
      }))
  return [
    ...normalizeOrders01(grid01CardStats01.value.buy_orders, 'BUY'),
    ...normalizeOrders01(grid01CardStats01.value.sell_orders, 'SELL'),
  ]
})

const grid02CardResolveActualActionLabel01 = (side01) => {
  const normalizedSide01 = String(side01 || '').trim().toUpperCase()
  if (normalizedSide01 === 'SELL') return tGlobal('plan.plan_card_grid01.text.actual_sell')
  return tGlobal('plan.plan_card_grid01.text.actual_buy')
}

const grid02CardFormatActualOrderAction01 = (order01) => {
  const sideLabel01 = grid02CardResolveActualActionLabel01(order01?.actual_side)
  const outcomeText01 = String(order01?.actual_outcome || '').trim()
  return outcomeText01 ? `${sideLabel01} ${outcomeText01}` : sideLabel01
}

const grid02CardResolveDisplayOrder01 = (order01) => {
  if (grid02CardIsActualOrderDisplay01.value) {
    const actualSide01 = String(order01?.actual_side || order01?.nominal_book_side01 || '')
      .trim()
      .toUpperCase()
    const actualPrice01 =
      grid01CardParseNumber01(order01?.actual_price) ||
      grid01CardParseNumber01(order01?.effective_axis_price) ||
      grid01CardParseNumber01(order01?.price_value ?? order01?.price)
    return {
      ...order01,
      display_side01: actualSide01,
      action: grid02CardFormatActualOrderAction01(order01),
      price: actualPrice01,
    }
  }

  const nominalSide01 = String(order01?.nominal_side || order01?.nominal_book_side01 || '')
    .trim()
    .toUpperCase()
  return {
    ...order01,
    display_side01: nominalSide01,
    action: String(order01?.nominal_label || order01?.action || '--'),
    price: order01?.grid_price ?? order01?.price_value ?? order01?.price,
  }
}

const grid02CardSortOrders01 = (orders01, side01) =>
  orders01.sort((left01, right01) => {
    const leftPrice01 = grid01CardParseNumber01(left01.price)
    const rightPrice01 = grid01CardParseNumber01(right01.price)
    return side01 === 'BUY' ? rightPrice01 - leftPrice01 : leftPrice01 - rightPrice01
  })

const grid02CardSelectedOutcomeSide01 = computed(() => {
  const normalizedOutcome01 = grid02CardNormalizeOutcomeText01(
    grid01CardParams01.value.outcomeSide ||
      grid01CardParams01.value.outcome_side ||
      grid01CardBaseCoin01.value,
  )
  return ['YES', 'NO'].includes(normalizedOutcome01) ? normalizedOutcome01 : ''
})

const grid01CardBuyOrders01 = computed(() =>
  grid02CardSortOrders01(
    grid02CardRawOrderItems01.value
      .map((order01) => grid02CardResolveDisplayOrder01(order01))
      .filter((order01) => order01.display_side01 === 'BUY'),
    'BUY',
  ),
)

const grid01CardSellOrders01 = computed(() =>
  grid02CardSortOrders01(
    grid02CardRawOrderItems01.value
      .map((order01) => grid02CardResolveDisplayOrder01(order01))
      .filter((order01) => order01.display_side01 === 'SELL'),
    'SELL',
  ),
)

const {
  orderRows: grid01CardOrderRows01,
  thumbnailRows: grid02CardThumbnailRows01,
} = useGridPlanOrderRows(props, grid01CardBuyOrders01, grid01CardSellOrders01)

const grid02CardIsNeutralGrid01 = computed(
  () => String(grid01CardParams01.value.gridType || '').trim().toUpperCase() === 'NEUTRAL',
)

const grid02CardShouldSegmentActualOrders01 = computed(
  () =>
    grid02CardIsActualOrderDisplay01.value &&
    grid02CardIsNeutralGrid01.value &&
    Boolean(grid02CardSelectedOutcomeSide01.value),
)

const grid02CardFilterActualOrdersByOutcome01 = (orders01, outcome01) =>
  orders01.filter(
    (order01) => grid02CardNormalizeOutcomeText01(order01?.actual_outcome) === outcome01,
  )

const grid02CardFilterActualOrdersOutsideOutcome01 = (orders01, outcome01) =>
  orders01.filter(
    (order01) => grid02CardNormalizeOutcomeText01(order01?.actual_outcome) !== outcome01,
  )

const grid02CardBuildActualOrderSectionRows01 = (buyOrders01, sellOrders01, keyPrefix01) => {
  const rowCount01 = Math.max(buyOrders01.length, sellOrders01.length)
  return Array.from({ length: rowCount01 }, (_, index01) => ({
    index01: `${keyPrefix01}-${index01}`,
    buy01: buyOrders01[index01] || null,
    sell01: sellOrders01[index01] || null,
  }))
}

const grid02CardActualOrderSections01 = computed(() => {
  const topOutcome01 = grid02CardSelectedOutcomeSide01.value
  if (!topOutcome01) return []

  const buyTopOrders01 = grid02CardFilterActualOrdersByOutcome01(
    grid01CardBuyOrders01.value,
    topOutcome01,
  )
  const sellTopOrders01 = grid02CardFilterActualOrdersByOutcome01(
    grid01CardSellOrders01.value,
    topOutcome01,
  )
  const buyBottomOrders01 = grid02CardFilterActualOrdersOutsideOutcome01(
    grid01CardBuyOrders01.value,
    topOutcome01,
  )
  const sellBottomOrders01 = grid02CardFilterActualOrdersOutsideOutcome01(
    grid01CardSellOrders01.value,
    topOutcome01,
  )

  const sections01 = []
  const topRows01 = grid02CardBuildActualOrderSectionRows01(
    buyTopOrders01,
    sellTopOrders01,
    'top',
  )
  const bottomRows01 = grid02CardBuildActualOrderSectionRows01(
    buyBottomOrders01,
    sellBottomOrders01,
    'bottom',
  )

  if (topRows01.length) sections01.push({ key01: 'top', rows01: topRows01 })
  if (bottomRows01.length) sections01.push({ key01: 'bottom', rows01: bottomRows01 })
  if (sections01.length === 0) {
    sections01.push({
      key01: 'empty',
      rows01: [{ index01: 'empty-0', buy01: null, sell01: null }],
    })
  }
  return sections01
})

const grid02CardShouldShowOrderModeHint01 = computed(
  () => grid01CardShouldShowRuntimeBook01.value && !grid02CardOrderModeHintDismissed01.value,
)

const grid01CardUnrealizedPnlText01 = computed(() => {
  const unrealizedPnl01 = Number(grid01CardStats01.value.unpaired_pnl || 0)
  return `${grid01CardFormatPnl01(unrealizedPnl01)} ${grid01CardQuoteCoin01.value}`
})

const grid01CardRealizedProfitText01 = computed(() => {
  const realizedProfit01 = Number(grid01CardStats01.value.paired_profit || 0)
  return `${grid01CardFormatPnl01(realizedProfit01)} ${grid01CardQuoteCoin01.value}`
})

const grid02CardFormatPositionRatioText01 = (ratioPct01) =>
  ` (${grid01CardFormatNumber01(Math.abs(ratioPct01), 1)}%)`

const grid02CardCurrentLongPositionQty01 = computed(() => {
  const qty01 = Number(grid01CardStats01.value.current_long_position_qty || 0)
  return Number.isFinite(qty01) && qty01 > 0 ? qty01 : 0
})

const grid02CardCurrentShortPositionQty01 = computed(() => {
  const qty01 = Number(grid01CardStats01.value.current_short_position_qty || 0)
  return Number.isFinite(qty01) && qty01 > 0 ? qty01 : 0
})

const grid02CardCurrentLongPositionRatioPct01 = computed(() => {
  const ratioPct01 = Number(grid01CardStats01.value.current_long_position_ratio_pct || 0)
  return Number.isFinite(ratioPct01) ? ratioPct01 : 0
})

const grid02CardCurrentShortPositionRatioPct01 = computed(() => {
  const ratioPct01 = Number(grid01CardStats01.value.current_short_position_ratio_pct || 0)
  return Number.isFinite(ratioPct01) ? ratioPct01 : 0
})

const grid02CardCurrentTotalPositionQty01 = computed(() => {
  const qty01 = Number(grid01CardStats01.value.current_position_total_qty || 0)
  return Number.isFinite(qty01) && qty01 > 0 ? qty01 : 0
})

const grid02CardCurrentTotalPositionRatioPct01 = computed(() => {
  const ratioPct01 = Number(grid01CardStats01.value.current_position_total_ratio_pct || 0)
  return Number.isFinite(ratioPct01) ? ratioPct01 : 0
})

const grid02CardCurrentNominalPositionQtyText01 = computed(() => {
  const qtyText01 = grid01CardFormatNumber01(grid02CardCurrentTotalPositionQty01.value, 8)
  const ratioText01 = grid02CardFormatPositionRatioText01(
    grid02CardCurrentTotalPositionRatioPct01.value,
  )
  return `${qtyText01} ${tGlobal('ui.backend.text.unit_shares')}${ratioText01}`
})

const grid01CardCurrentPositionQtyText01 = computed(() => {
  const qty01 = Number(grid01CardStats01.value.current_position_qty || 0)
  const ratioPct01 = Number(grid01CardStats01.value.current_position_ratio_pct || 0)
  const ratioText01 = grid02CardFormatPositionRatioText01(ratioPct01)
  if (!Number.isFinite(qty01)) return `0 ${grid01CardBaseCoin01.value}${ratioText01}`

  const absQty01 = grid01CardFormatNumber01(Math.abs(qty01), 8)
  if (qty01 > 0) return `+${absQty01} ${grid01CardBaseCoin01.value}${ratioText01}`
  if (qty01 < 0) return `-${absQty01} ${grid01CardBaseCoin01.value}${ratioText01}`
  return `0 ${grid01CardBaseCoin01.value}${ratioText01}`
})

const grid02CardBuildActualPositionParts01 = () => {
  const params01 = grid01CardParams01.value
  const selectedSide01 = grid02CardResolveOutcomeSideFromParams01(params01)
  const oppositeSide01 = grid02CardResolveOppositeOutcomeSide01(selectedSide01)
  const selectedLabel01 = grid02CardSelectedOutcomeLabelFromParams01(params01)
  const oppositeLabel01 = grid02CardResolveOutcomeLabelFromParams01(params01, oppositeSide01)
  const longRatioText01 = grid02CardFormatPositionRatioText01(
    grid02CardCurrentLongPositionRatioPct01.value,
  )
  const shortRatioText01 = grid02CardFormatPositionRatioText01(
    grid02CardCurrentShortPositionRatioPct01.value,
  )

  return [
    {
      text01: grid01CardFormatNumber01(grid02CardCurrentLongPositionQty01.value, 8),
      class01: '',
    },
    { text01: ' ', class01: '' },
    {
      text01: selectedLabel01 || grid01CardBaseCoin01.value,
      class01: grid02CardResolveOutcomeToneClass01(selectedSide01),
    },
    { text01: longRatioText01, class01: '' },
    { text01: ' | ', class01: 'grid02-card-tooltip-muted01' },
    {
      text01: grid01CardFormatNumber01(grid02CardCurrentShortPositionQty01.value, 8),
      class01: '',
    },
    { text01: ' ', class01: '' },
    {
      text01: oppositeLabel01 || tGlobal('plan.plan_grid02.text.share_unit'),
      class01: grid02CardResolveOutcomeToneClass01(oppositeSide01),
    },
    { text01: shortRatioText01, class01: '' },
  ]
}

const grid02CardCurrentPositionDisplay01 = computed(() => {
  if (!grid02CardIsNeutralGrid01.value) {
    return { value01: grid01CardCurrentPositionQtyText01.value, parts01: [] }
  }

  if (grid02CardIsActualOrderDisplay01.value) {
    return { value01: '', parts01: grid02CardBuildActualPositionParts01() }
  }

  return { value01: grid02CardCurrentNominalPositionQtyText01.value, parts01: [] }
})

const grid02CardShouldShowPriceOffset01 = (recordOrOrder01) => {
  if (!recordOrOrder01 || typeof recordOrOrder01 !== 'object') return false
  return (
    Boolean(recordOrOrder01.show_price_offset) ||
    Boolean(recordOrOrder01.has_price_offset) ||
    grid01CardParseNumber01(recordOrOrder01.price_offset_cents) > 0
  )
}

const grid02CardFormatOffsetCentsText01 = (recordOrOrder01) => {
  const offsetCents01 = Math.abs(grid01CardParseNumber01(recordOrOrder01?.price_offset_cents))
  return grid01CardFormatNumber01(offsetCents01, 4)
}

const grid02CardFormatOffsetBracket01 = (recordOrOrder01) =>
  tGlobal('plan.plan_card_grid01.text.fallback_record_offset_cents_param0', {
    p0: grid02CardFormatOffsetCentsText01(recordOrOrder01),
  })

const grid02CardShouldShowOrderEffectivePrice01 = (order01) =>
  !grid02CardIsActualOrderDisplay01.value && grid02CardShouldShowPriceOffset01(order01)

const grid02CardFormatOrderEffectivePriceText01 = (order01) =>
  tGlobal('plan.plan_card_grid01.text.order_actual_price_param0', {
    p0: grid01CardFormatPrice01(order01?.effective_axis_price ?? order01?.price),
  })

const grid01CardFormatFallbackRecordText01 = (record01) => {
  const reasonText01 = String(record01?.reason || '--').trim() || '--'
  const qtyText01 = String(record01?.qty_text || '--').trim() || '--'
  const gridPrice01 = grid01CardFormatPrice01(record01?.grid_price_text ?? record01?.grid_price)
  const parts01 = [
    `[${reasonText01}]`,
    `[${tGlobal('plan.plan_card_grid01.text.fallback_record_grid_short')}: ${gridPrice01}(${qtyText01})]`,
  ]

  if (grid02CardIsActualOrderDisplay01.value) {
    const actualSideText01 = grid02CardResolveActualActionLabel01(record01?.actual_side)
    const actualOutcomeText01 = String(record01?.actual_outcome || '').trim()
    const actualActionText01 = actualOutcomeText01
      ? `${actualSideText01} ${actualOutcomeText01}`
      : actualSideText01
    const actualOrderPrice01 = grid01CardFormatPrice01(
      record01?.actual_order_price ?? record01?.actual_price_text ?? record01?.actual_price,
    )
    parts01.push(
      `[${tGlobal(
        'plan.plan_card_grid01.text.fallback_record_real_short',
      )}: ${actualActionText01} @ ${actualOrderPrice01}]`,
    )
  } else {
    const nominalActionText01 =
      String(record01?.nominal_label || record01?.action || '').trim() || '--'
    const effectiveAxisPrice01 = grid01CardFormatPrice01(
      record01?.effective_axis_price ?? record01?.actual_price_text ?? record01?.actual_price,
    )
    parts01.push(
      `[${tGlobal(
        'plan.plan_card_grid01.text.fallback_record_actual_short',
      )}: ${effectiveAxisPrice01}(${nominalActionText01})]`,
    )
  }

  if (grid02CardShouldShowPriceOffset01(record01)) {
    parts01.push(grid02CardFormatOffsetBracket01(record01))
  }

  return parts01.join(' ')
}

const grid01CardHeaderRows01 = computed(() => {
  const params01 = grid01CardParams01.value
  const gridType01 = String(params01.gridType || '').toUpperCase()
  const createBehavior01 = String(params01.createBehavior || '').toUpperCase()
  const outcomeDirectionDisplay01 = grid02CardBuildOutcomeDirectionParts01(params01)
  const perOrderQtyDisplay01 = grid02CardBuildPerOrderQtyParts01(params01)
  const initialQtyText01 =
    createBehavior01 === 'NONE'
      ? tGlobal('plan.plan_grid02.text.create_behavior_none')
      : grid02CardFormatInitialShareQtyText01(grid01CardStats01.value.create_initial_qty_text) ||
        tGlobal('plan.plan_card_grid01.text.calculated_at_startup')

  return [
    {
      label01: tGlobal('plan.plan_card_grid01.text.account_fixed'),
      value01: grid01CardAccountText01.value,
    },
    {
      label01: tGlobal('plan.plan_card_grid02.text.specific_market_name_fixed'),
      value01: grid02CardSpecificMarketName01.value,
      wrap01: true,
    },
    {
      label01: tGlobal('plan.plan_card_grid02.text.outcome_direction_fixed'),
      value01: outcomeDirectionDisplay01.value01,
      valueParts01: outcomeDirectionDisplay01.parts01,
    },
    {
      label01: tGlobal('plan.plan_card_grid01.text.grid_type_fixed'),
      value01: `${grid01CardResolveGridTypeLabel01(gridType01)} (${grid01CardResolveDistributionLabel01(
        String(params01.gridDistribution || '').toUpperCase(),
      )})`,
    },
    {
      label01: tGlobal('plan.plan_card_grid01.text.price_range_fixed'),
      value01: grid01CardFormatPriceRange01(params01),
    },
    {
      label01: tGlobal('plan.plan_card_grid01.text.grid_count_fixed'),
      value01: String(params01.gridCount ?? '--'),
    },
    {
      label01: tGlobal('plan.plan_card_grid01.text.per_order_quantity_fixed'),
      value01: perOrderQtyDisplay01.value01,
      valueParts01: perOrderQtyDisplay01.parts01,
    },
    {
      label01: tGlobal('plan.plan_card_grid01.text.per_grid_profit_fixed'),
      value01: params01.perGridProfitText || '--',
    },
    {
      label01: tGlobal('plan.plan_card_grid01.text.price_trigger_fixed'),
      value01: grid01CardResolvePriceTriggerText01(params01),
    },
    {
      label01: tGlobal('plan.plan_card_grid01.text.create_behavior_fixed'),
      value01: grid01CardResolveCreateBehaviorLabel01(createBehavior01),
    },
    {
      label01: tGlobal('plan.plan_card_grid01.text.terminate_behavior_default'),
      value01: grid01CardResolveTerminateBehaviorLabel01(
        String(params01.terminateBehavior || '').toUpperCase(),
      ),
    },
    {
      label01: tGlobal('plan.plan_card_grid02.text.initial_position_share_runtime'),
      value01: initialQtyText01,
    },
    {
      label01: tGlobal('plan.plan_card_grid01.text.take_profit_default'),
      value01: grid01CardResolveConditionLabel01(
        'TP',
        params01.takeProfitMode,
        params01.takeProfitValue,
        params01.gridType,
      ),
    },
    {
      label01: tGlobal('plan.plan_card_grid01.text.stop_loss_default'),
      value01: grid01CardResolveConditionLabel01(
        'SL',
        params01.stopLossMode,
        params01.stopLossValue,
        params01.gridType,
      ),
    },
    {
      label01: tGlobal('plan.plan_card_grid01.text.total_investment_fixed'),
      value01:
        params01.totalInvestmentText ||
        `${grid01CardFormatQuote01(grid01CardParseNumber01(params01.totalAmount), 2)} ${grid01CardQuoteCoin01.value}`,
    },
  ]
})

const grid01CardGetLocalPlan01 = () =>
  localPlans.value.find((plan01) => plan01.plan_id === props.plan.plan_id) || null

const grid01CardAppendPayloadValue01 = (payload01, key01, value01) => {
  if (value01 === undefined || value01 === null) return
  if (Array.isArray(value01) || (typeof value01 === 'object' && value01 !== null)) {
    payload01.append(key01, JSON.stringify(value01))
    return
  }
  payload01.append(key01, String(value01))
}

const grid01CardHandleStartPlan01 = async () => {
  const localPlan01 = grid01CardGetLocalPlan01()
  if (!localPlan01) return

  const selectedAccountId01 = grid01CardGetSelectedAccountId01()

  if (!localPlan01.params.exchange || !localPlan01.params.account) {
    if (!selectedAccountId01) {
      alert(tGlobal('plan.plan_card_grid01.dialog.select_trading_account_top_first'))
      return
    }
  }

  if (confirmConfig.value.planStart) {
    const confirmed01 = confirm(
      tGlobal('plan.plan_card_grid01.dialog.confirm_launch_plan_param0_param1_param2', {
        p0: grid01CardResolveDisplaySymbolFromParams01(localPlan01.params),
        p1: grid01CardFormatPriceRange01(localPlan01.params),
        p2:
          localPlan01.params.totalInvestmentText ||
          `${grid01CardFormatQuote01(grid01CardParseNumber01(localPlan01.params.totalAmount), 2)} ${grid01CardQuoteCoin01.value}`,
      }),
    )
    if (!confirmed01) return
  }

  try {
    const payload01 = new URLSearchParams()
    const planFeedMode01 = FEED_MODE_PRECISION
    grid01CardHandlePlanFeedModeUpdate01(planFeedMode01)

    payload01.append('strategy_name', localPlan01.type)
    payload01.append('feedMode', planFeedMode01)

    Object.entries(localPlan01.params || {}).forEach(([key01, value01]) => {
      grid01CardAppendPayloadValue01(payload01, key01, value01)
    })

    payload01.set('symbol', String(localPlan01.params.symbol || ''))
    payload01.set(
      'quote_currency',
      String(
        localPlan01.params.quoteCurrency ||
          localPlan01.params.quote_currency ||
          grid01CardQuoteCoin01.value,
      ),
    )
    payload01.set('marketType', 'PM')
    payload01.set('market_type', 'PM')
    if (String(payload01.get('createBehavior') || '').trim().toUpperCase() === 'CHASE') {
      payload01.set('createBehavior', 'MARKET')
    }
    if (String(payload01.get('terminateBehavior') || '').trim().toUpperCase() === 'CHASE_CLOSE_ALL') {
      payload01.set('terminateBehavior', 'MARKET_CLOSE_ALL')
    }
    payload01.set('takeProfitExecution', 'MARKET')
    payload01.set('stopLossExecution', 'MARKET')
    payload01.set('orderMode', String(localPlan01.params.orderMode || 'BY_QUOTE'))
    payload01.set('totalAmount', String(localPlan01.params.totalAmount || 0))
    appendPlanTradingIdentityToPayload(payload01, localPlan01.type, localPlan01.params)

    if (localPlan01.params.exchange && localPlan01.params.account) {
      payload01.set('exchange', localPlan01.params.exchange)
      payload01.set('account', localPlan01.params.account)
      payload01.set('account_desc', localPlan01.params.account_desc || localPlan01.params.account)
    } else {
      const [exchange01, account01] = selectedAccountId01.split('/')
      if (!exchange01 || !account01) {
        alert(tGlobal('plan.plan_card_grid01.dialog.select_trading_account_top_first'))
        return
      }

      payload01.set('exchange', exchange01)
      payload01.set('account', account01)

      const accountObj01 = props.availableAccounts.find((item01) => item01.id === selectedAccountId01)
      const friendlyName01 = accountObj01 ? accountObj01.name : account01
      payload01.set('account_desc', friendlyName01)

      localPlan01.params.exchange = exchange01
      localPlan01.params.account = account01
      localPlan01.params.account_desc = friendlyName01
    }

    const startPayload01 = {
      exchange: payload01.get('exchange') || '',
      account: payload01.get('account') || '',
      account_desc: payload01.get('account_desc') || '',
      feedMode: planFeedMode01,
    }

    const response01 = await api.post(`/plans/${props.plan.plan_id}/start`, startPayload01)
    if (response01.data && response01.data.status === 'success') {
      localPlan01._local_start_time = Date.now()

      addToast({
        preference: 'grid02_start',
        title: tGlobal('plan.plan_grid02.tooltip.plan_started'),
        message: tGlobal('plan.plan_grid02.tooltip.plan_started_message'),
        type: 'success',
        duration: 1200,
      })
    }
  } catch (error01) {
    alert(
      tGlobal('plan.plan_card_grid01.dialog.startup_failed_param0', {
        p0: error01.response?.data?.detail || error01.message,
      }),
    )
  }
}

const grid01CardHandleDeletePlan01 = () => {
  if (
    actionConfirmConfig.value.planDelete &&
    !confirm(tGlobal('plan.plan_card_grid01.dialog.confirm_delete_plan_record'))
  ) {
    return
  }
  emit('delete-plan', props.plan.plan_id)
}
</script>

<template>
  <PlanCardBase
    :planDirectionClass="grid01CardPlanDirectionClass01"
    :planId="plan.plan_id"
    :planFeedWsLastLocked="requiresHyperliquidPlanLastFeed(globalTasks[plan.plan_id] || plan)"
    :planFeedMode="FEED_MODE_PRECISION"
    :planFeedModeLocked="true"
    :planFeedSource="globalTasks[plan.plan_id]?.fs || ''"
    :isPlanDraft="plan.status === 'DRAFT' || grid01CardStatusClass01 === 'draft'"
    :isOptimisticPlan="isOptimisticPlan"
    :exchangeId="plan.params?.exchange || ''"
    :title="grid01CardPlanTitle01"
    :status="grid01CardDisplayStatus01"
    :isPinned="isPinned"
    :alias="planAlias"
    :aliasSegments="planAliasSegments"
    :showCopyBtn="true"
    :copyBtnTitle="$t('plan.base_plan_card.tooltip.copy_this_plan')"
    :copyDrawerBtnTitle="$t('plan.base_plan_card.tooltip.copy_this_plan')"
    :showStartBtn="plan.status === 'DRAFT' || grid01CardStatusClass01 === 'draft'"
    :startBtnDisabled="!!activeContext"
    :startBtnTitle="''"
    :showDeleteBtn="isPlanTerminal"
    :showCancelBtn="!isPlanReallyOver && !isPlanTerminal"
    :cancelBtnLabel="grid01CardCancelBtnLabel01"
    :cancelBtnDisabled="!!activeContext || grid01CardStatusClass01 === 'settling'"
    :thumbnailRows="grid02CardThumbnailRows01"
    :isFiveTileColumns="isFiveTileColumns"
    @open-settings="emit('open-settings', plan)"
    @toggle-pin="emit('toggle-pin', plan.plan_id)"
    @update-feed-mode="grid01CardHandlePlanFeedModeUpdate01"
    @update-alias="(alias01) => emit('update-alias', { planId: plan.plan_id, alias: alias01 })"
    @start-plan="grid01CardHandleStartPlan01"
    @copy-plan="emit('copy-plan', grid01CardBuildCopyPlanPayload01())"
    @delete-plan="grid01CardHandleDeletePlan01"
    @cancel-plan="emit('cancel-plan', plan.plan_id)"
  >
    <template #tooltip-content>
      <div
        v-for="(row01, rowIndex01) in grid01CardHeaderRows01"
        :key="`grid01-tip-${rowIndex01}`"
        class="tt-row grid02-card-tooltip-row01"
        :class="{ 'grid02-card-tooltip-row-wrap01': row01.wrap01 }"
      >
        <span class="grid02-card-tooltip-row-label01">{{ row01.label01 }}</span>
        <span class="grid02-card-tooltip-row-value01">
          <template v-if="row01.valueParts01 && row01.valueParts01.length">
            <span
              v-for="(part01, partIndex01) in row01.valueParts01"
              :key="`grid02-tip-part-${rowIndex01}-${partIndex01}`"
              :class="part01.class01"
            >
              {{ part01.text01 }}
            </span>
          </template>
          <template v-else>{{ row01.value01 }}</template>
        </span>
      </div>
      <div class="tt-divider"></div>
      <div class="tt-row">
        {{ $t('plan.plan_card_grid01.text.start_time') }}{{
          fmtTime(grid01CardRemotePlanData01.start_time || plan._local_start_time)
        }}
      </div>
      <div class="tt-row">
        {{ $t('plan.plan_card_grid01.text.end_time') }}{{ fmtTime(grid01CardRemotePlanData01.end_time) }}
      </div>
    </template>

    <template #left-extra>
      <button
        v-if="grid01CardShouldShowRuntimeBook01"
        type="button"
        class="grid01-card-book-toggle-btn01"
        :class="{ active: !grid01CardIsRuntimeBookExpanded01 }"
        :title="
          grid01CardIsRuntimeBookExpanded01
            ? $t('plan.plan_card_grid01.text.collapse_order_book')
            : $t('plan.plan_card_grid01.text.expand_order_book')
        "
        @click.stop="grid01CardIsRuntimeBookExpanded01 = !grid01CardIsRuntimeBookExpanded01"
      >
        <svg
          xmlns="http://www.w3.org/2000/svg"
          width="17"
          height="15"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="2"
          stroke-linecap="round"
          stroke-linejoin="round"
        >
          <path d="M6.25 5.5l5.75 3.9 5.75-3.9" />
          <path d="M6.25 18.5l5.75-3.9 5.75 3.9" />
        </svg>
      </button>
    </template>

    <template #default="{ isExpanded }">
      <template v-if="isExpanded">
        <div class="grid01-card-panel01 cf-swing-panel">
        <div class="grid01-card-panel-row01 panel-row">
          <div class="grid01-card-panel-item01 panel-item">
            <span class="label">
              <button
                v-if="grid02CardTokenId01"
                type="button"
                class="grid02-card-pm-token-copy-btn01"
                :title="$t('ui.task_card.tooltip.copy_token_id')"
                @click.stop="grid02CardCopyTokenId01"
              >
                <SlotIconCopy />
              </button>
              <span>
                <template v-if="grid02CardDisplaySymbolParts01.outcome01">
                  <span>{{ grid02CardDisplaySymbolParts01.prefix01 }}</span>
                  <span :class="grid02CardDisplaySymbolParts01.outcomeClass01">
                    {{ grid02CardDisplaySymbolParts01.outcome01 }}
                  </span>
                  <span>{{ grid02CardDisplaySymbolParts01.suffix01 }}</span>
                </template>
                <template v-else>{{ grid02CardDisplaySymbolParts01.prefix01 }}</template>
              </span>
              <span class="grid02-card-price-label-gap01">
                {{ $t('plan.plan_grid02.text.latest_price') }}
              </span>
            </span>
            <div class="dot-spacer"></div>
            <span class="value">
              {{ grid01CardFormatPrice01(grid01CardCurrentPriceValue01) }}
              <span v-if="grid01CardPriceZoneText01" class="grid01-card-zone-text01">
                [<span class="grid01-card-zone-text-highlight01">{{ grid01CardPriceZoneText01 }}</span
                >]
              </span>
            </span>
          </div>
          <div class="grid01-card-panel-item01 panel-item">
            <span class="label">{{ $t('plan.plan_card_grid01.text.paired_count') }}</span>
            <div class="dot-spacer"></div>
            <span class="value">{{ grid01CardPairedCountText01 }}</span>
          </div>
        </div>

        <div class="grid01-card-panel-row01 panel-row">
          <div class="grid01-card-panel-item01 panel-item">
            <span class="label">
              {{ $t('plan.plan_card_grid01.text.current_unpaired_pnl') }}
            </span>
            <button
              type="button"
              class="icon-btn eye-btn"
              @click.stop="isUnrealizedPnlVisible = !isUnrealizedPnlVisible"
            >
              <svg
                v-if="isUnrealizedPnlVisible"
                width="14"
                height="14"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="2"
              >
                <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"></path>
                <circle cx="12" cy="12" r="3"></circle>
              </svg>
              <svg
                v-else
                width="14"
                height="14"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="2"
              >
                <path
                  d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"
                ></path>
                <line x1="1" y1="1" x2="23" y2="23"></line>
              </svg>
            </button>
            <div class="dot-spacer"></div>
            <span class="value" v-if="isUnrealizedPnlVisible">{{ grid01CardUnrealizedPnlText01 }}</span>
            <span class="value" v-else>***</span>
          </div>
          <div class="grid01-card-panel-item01 panel-item">
            <span class="label">
              {{ $t('plan.plan_card_grid01.text.current_paired_profit') }}
            </span>
            <button
              type="button"
              class="icon-btn eye-btn"
              @click.stop="isRealizedPnlVisible = !isRealizedPnlVisible"
            >
              <svg
                v-if="isRealizedPnlVisible"
                width="14"
                height="14"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="2"
              >
                <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"></path>
                <circle cx="12" cy="12" r="3"></circle>
              </svg>
              <svg
                v-else
                width="14"
                height="14"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="2"
              >
                <path
                  d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"
                ></path>
                <line x1="1" y1="1" x2="23" y2="23"></line>
              </svg>
            </button>
            <div class="dot-spacer"></div>
            <span class="value" v-if="isRealizedPnlVisible">{{ grid01CardRealizedProfitText01 }}</span>
            <span class="value" v-else>***</span>
          </div>
        </div>

        <div class="grid01-card-panel-row01 panel-row">
          <div class="grid01-card-panel-item01 panel-item">
            <span class="label">{{ $t('plan.plan_card_grid01.text.current_position_quantity') }}</span>
            <div class="dot-spacer"></div>
            <span class="value grid02-card-position-value01">
              <template v-if="grid02CardCurrentPositionDisplay01.parts01.length">
                <span
                  v-for="(part01, partIndex01) in grid02CardCurrentPositionDisplay01.parts01"
                  :key="`grid02-position-part-${partIndex01}`"
                  :class="part01.class01"
                >
                  {{ part01.text01 }}
                </span>
              </template>
              <template v-else>{{ grid02CardCurrentPositionDisplay01.value01 }}</template>
            </span>
          </div>
          <div class="grid01-card-panel-item01 panel-item">
            <span class="label label-with-info-icon">
              {{ $t('plan.plan_card_grid01.text.return_rate') }}
              <InfoIcon
                class="grid01-card-info-icon01"
                :title="$t('plan.plan_card_grid02.tooltip.return_rate_title')"
                align="right"
                width="320px"
              >
                <div class="tt-desc grid01-card-tooltip-text01">
                  {{ $t('plan.plan_card_grid02.tooltip.return_rate_desc') }}
                </div>
              </InfoIcon>
            </span>
            <button
              type="button"
              class="icon-btn eye-btn grid01-card-return-rate-eye-btn01"
              @click.stop="isReturnRateVisible = !isReturnRateVisible"
            >
              <svg
                v-if="isReturnRateVisible"
                width="14"
                height="14"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="2"
              >
                <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"></path>
                <circle cx="12" cy="12" r="3"></circle>
              </svg>
              <svg
                v-else
                width="14"
                height="14"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="2"
              >
                <path
                  d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"
                ></path>
                <line x1="1" y1="1" x2="23" y2="23"></line>
              </svg>
            </button>
            <div class="dot-spacer"></div>
            <span class="value" v-if="isReturnRateVisible">{{ grid01CardReturnRateText01 }}</span>
            <span class="value" v-else>***</span>
          </div>
        </div>
        </div>

        <div class="plan-body grid01-card-body01">
        <div class="grid01-card-runtime01">
          <template v-if="!grid01CardShouldShowRuntimeBook01">
            <div class="grid01-card-progress01">
              <strong class="grid01-card-runtime-label01">
                {{ $t('plan.plan_card_grid01.text.progress_prefix') }}
              </strong>
              <span class="grid01-card-runtime-value01">{{ grid01CardProgressText01 }}</span>
            </div>
          </template>
          <template v-else-if="grid01CardIsRuntimeBookExpanded01">
            <div
              v-if="grid01CardFallbackRecords01.length"
              class="grid01-card-fallback-box01"
            >
              <div class="grid01-card-progress01 grid01-card-fallback-header01">
                <strong class="grid01-card-runtime-value01">
                  {{
                    $t('plan.plan_card_grid01.text.fallback_records_param0', {
                      p0: grid01CardFallbackRecords01.length,
                    })
                  }}
                </strong>
              </div>
              <div
                v-for="(record01, index01) in grid01CardFallbackRecords01"
                :key="record01.record_id || `grid01-fallback-${index01}`"
                class="grid01-card-fallback-line01"
              >
                <span class="grid01-card-fallback-time01">{{ record01.time || '--' }}</span>
                <span>{{ grid01CardFormatFallbackRecordText01(record01) }}</span>
              </div>
            </div>
            <div class="grid01-card-book-table01">
              <div class="grid01-card-book-divider01" aria-hidden="true"></div>
              <div class="grid01-card-book-header01">
                <div class="grid01-card-book-side01 grid01-card-book-side-buy01">
                  {{
                    $t('plan.plan_card_grid01.text.buy_orders_param0', {
                      p0: grid01CardBuyOrders01.length,
                    })
                  }}
                </div>
                <button
                  type="button"
                  class="grid02-card-order-mode-switch01"
                  :title="grid02CardOrderModeTooltip01"
                  :aria-label="grid02CardOrderModeTooltip01"
                  @click="grid02CardToggleOrderDisplayMode01"
                >
                  <span v-if="grid02CardShouldShowOrderModeHint01" class="exclamation-icon">!</span>
                  <svg
                    xmlns="http://www.w3.org/2000/svg"
                    width="16"
                    height="16"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke-width="1.55"
                    stroke-linecap="round"
                    stroke-linejoin="round"
                    aria-hidden="true"
                  >
                    <rect
                      x="2.8"
                      y="4.3"
                      width="18.4"
                      height="15.4"
                      rx="4.1"
                      :stroke="grid02CardOrderModeIconFrameStroke01"
                    />
                    <line x1="12" y1="7.2" x2="12" y2="16.8" :stroke="grid02CardOrderModeIconFrameStroke01" />
                    <polyline points="9.4 9.8 6.8 12 9.4 14.2" :stroke="grid02CardOrderModeLeftArrowStroke01" />
                    <polyline points="14.6 9.8 17.2 12 14.6 14.2" :stroke="grid02CardOrderModeRightArrowStroke01" />
                  </svg>
                </button>
                <div class="grid01-card-book-side01 grid01-card-book-side-right01 grid01-card-book-side-sell01">
                  {{
                    $t('plan.plan_card_grid01.text.sell_orders_param0', {
                      p0: grid01CardSellOrders01.length,
                    })
                  }}
                </div>
              </div>
              <template v-if="grid02CardShouldSegmentActualOrders01">
                <template
                  v-for="(section01, sectionIndex01) in grid02CardActualOrderSections01"
                  :key="`grid02-book-section-${section01.key01}`"
                >
                  <div
                    v-if="sectionIndex01 > 0"
                    class="grid02-card-order-section-divider-row01"
                    aria-hidden="true"
                  >
                    <div class="grid02-card-order-section-divider-cell01"></div>
                    <div class="grid02-card-order-section-divider-cell01"></div>
                  </div>
                  <div
                    v-for="row01 in section01.rows01"
                    :key="`grid02-book-${section01.key01}-${row01.index01}`"
                    class="grid01-card-book-row01"
                  >
                    <div class="grid01-card-book-cell01 grid01-card-book-cell-left01">
                      <template v-if="row01.buy01">
                        <span class="grid01-card-order-price-wrap01">
                          <template
                            v-for="priceParts01 in [grid02CardBuildOrderBookPriceParts01(row01.buy01)]"
                            :key="`grid02-buy-price-${row01.index01}-${priceParts01.amount01}-${priceParts01.suffix01}`"
                          >
                            <span class="grid01-card-order-price01 grid02-card-order-price-with-suffix01">
                              <span>{{ priceParts01.amount01 }}</span>
                              <span
                                v-if="priceParts01.suffix01"
                                class="grid02-card-order-price-suffix01"
                              >
                                {{ priceParts01.suffix01 }}
                              </span>
                            </span>
                          </template>
                        </span>
                        <span class="grid01-card-order-dots01" aria-hidden="true"></span>
                        <span
                          class="grid01-card-order-action01 grid01-card-order-action-green01"
                        >
                          {{ row01.buy01.action }}
                        </span>
                      </template>
                      <template v-else>
                        <span class="grid01-card-order-empty01">--</span>
                      </template>
                    </div>
                    <div class="grid01-card-book-cell01 grid01-card-book-cell-right01">
                      <template v-if="row01.sell01">
                        <span
                          class="grid01-card-order-action01 grid01-card-order-action-red01"
                        >
                          {{ row01.sell01.action }}
                        </span>
                        <span class="grid01-card-order-dots01" aria-hidden="true"></span>
                        <span class="grid01-card-order-price-wrap01">
                          <template
                            v-for="priceParts01 in [grid02CardBuildOrderBookPriceParts01(row01.sell01)]"
                            :key="`grid02-sell-price-${row01.index01}-${priceParts01.amount01}-${priceParts01.suffix01}`"
                          >
                            <span class="grid01-card-order-price01 grid02-card-order-price-with-suffix01">
                              <span>{{ priceParts01.amount01 }}</span>
                              <span
                                v-if="priceParts01.suffix01"
                                class="grid02-card-order-price-suffix01"
                              >
                                {{ priceParts01.suffix01 }}
                              </span>
                            </span>
                          </template>
                        </span>
                      </template>
                      <template v-else>
                        <span class="grid01-card-order-empty01">--</span>
                      </template>
                    </div>
                  </div>
                </template>
              </template>
              <template v-else>
                <div
                  v-for="row01 in grid01CardOrderRows01"
                  :key="`grid01-book-${row01.index01}`"
                  class="grid01-card-book-row01"
                >
                  <div class="grid01-card-book-cell01 grid01-card-book-cell-left01">
                    <template v-if="row01.buy01">
                      <span class="grid01-card-order-price-wrap01">
                        <template
                          v-for="priceParts01 in [grid02CardBuildOrderBookPriceParts01(row01.buy01)]"
                          :key="`grid02-buy-price-${row01.index01}-${priceParts01.amount01}-${priceParts01.suffix01}`"
                        >
                          <span class="grid01-card-order-price01 grid02-card-order-price-with-suffix01">
                            <span>{{ priceParts01.amount01 }}</span>
                            <span
                              v-if="priceParts01.suffix01"
                              class="grid02-card-order-price-suffix01"
                            >
                              {{ priceParts01.suffix01 }}
                            </span>
                          </span>
                        </template>
                        <span
                          v-if="grid02CardShouldShowOrderEffectivePrice01(row01.buy01)"
                          class="grid02-card-order-effective-price01"
                        >
                          {{ grid02CardFormatOrderEffectivePriceText01(row01.buy01) }}
                        </span>
                      </span>
                      <span class="grid01-card-order-dots01" aria-hidden="true"></span>
                      <span
                        class="grid01-card-order-action01 grid01-card-order-action-green01"
                      >
                        {{ row01.buy01.action }}
                      </span>
                    </template>
                    <template v-else>
                      <span class="grid01-card-order-empty01">--</span>
                    </template>
                  </div>
                  <div class="grid01-card-book-cell01 grid01-card-book-cell-right01">
                    <template v-if="row01.sell01">
                      <span
                        class="grid01-card-order-action01 grid01-card-order-action-red01"
                      >
                        {{ row01.sell01.action }}
                      </span>
                      <span class="grid01-card-order-dots01" aria-hidden="true"></span>
                      <span class="grid01-card-order-price-wrap01">
                        <template
                          v-for="priceParts01 in [grid02CardBuildOrderBookPriceParts01(row01.sell01)]"
                          :key="`grid02-sell-price-${row01.index01}-${priceParts01.amount01}-${priceParts01.suffix01}`"
                        >
                          <span class="grid01-card-order-price01 grid02-card-order-price-with-suffix01">
                            <span>{{ priceParts01.amount01 }}</span>
                            <span
                              v-if="priceParts01.suffix01"
                              class="grid02-card-order-price-suffix01"
                            >
                              {{ priceParts01.suffix01 }}
                            </span>
                          </span>
                        </template>
                        <span
                          v-if="grid02CardShouldShowOrderEffectivePrice01(row01.sell01)"
                          class="grid02-card-order-effective-price01"
                        >
                          {{ grid02CardFormatOrderEffectivePriceText01(row01.sell01) }}
                        </span>
                      </span>
                    </template>
                    <template v-else>
                      <span class="grid01-card-order-empty01">--</span>
                    </template>
                  </div>
                </div>
              </template>
            </div>
          </template>
          <div
            v-if="grid01CardFallbackRecords01.length && (grid01CardIsRuntimeBookExpanded01 || grid01CardShouldShowFallbackOnly01)"
            class="grid01-card-fallback-box01"
          >
            <template v-if="grid01CardShouldShowFallbackOnly01">
              <div class="grid01-card-progress01 grid01-card-fallback-header01">
                <strong class="grid01-card-runtime-value01">
                  {{
                    $t('plan.plan_card_grid01.text.fallback_records_param0', {
                      p0: grid01CardFallbackRecords01.length,
                    })
                  }}
                </strong>
              </div>
              <div
                v-for="(record01, index01) in grid01CardFallbackRecords01"
                :key="record01.record_id || `grid01-fallback-${index01}`"
                class="grid01-card-fallback-line01"
              >
                <span class="grid01-card-fallback-time01">{{ record01.time || '--' }}</span>
                <span>{{ grid01CardFormatFallbackRecordText01(record01) }}</span>
              </div>
            </template>
          </div>
        </div>
        </div>
      </template>
    </template>
  </PlanCardBase>
</template>

<style scoped>
.plan-card :deep(.is-neutral-plan)::before,
.plan-card.is-neutral-plan::before {
  content: '';
  position: absolute;
  top: -1px;
  bottom: -1px;
  left: -1px;
  width: 4px;
  background-color: var(--accent-purple);
  border-radius: 8px 0 0 8px;
  z-index: 1;
}

.grid02-card-tooltip-row01 {
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr);
  column-gap: 4px;
  white-space: normal;
}

.grid02-card-tooltip-row-wrap01 {
  width: 280px;
  max-width: 280px;
  align-items: start;
}

.grid02-card-tooltip-row-value01 {
  min-width: 0;
  text-align: left;
  overflow-wrap: anywhere;
}

.grid02-card-tooltip-muted01 {
  color: var(--text-tertiary);
}

.grid01-card-panel01 {
  display: flex;
  flex-direction: column;
  gap: 0;
  padding: 12px 16px;
  border-bottom: 1px solid var(--border-color);
  position: relative;
  z-index: 20;
}

.grid01-card-panel-row01 {
  display: flex;
  justify-content: space-between;
  gap: 24px;
}

.grid01-card-panel-item01 {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: center;
  font-size: 11px;
  white-space: nowrap;
}

.grid01-card-panel-item01 .label {
  color: var(--text-secondary);
  display: inline-flex;
  align-items: center;
  white-space: nowrap;
}

.grid02-card-pm-token-copy-btn01 {
  border: 0;
  background: transparent;
  color: inherit;
  cursor: pointer;
  font: inherit;
  padding: 0;
  margin: 0 4px 0 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 1em;
  height: 1em;
  vertical-align: middle;
  flex-shrink: 0;
}

.grid02-card-pm-token-copy-btn01:hover {
  color: var(--accent-gold);
}

.grid02-card-pm-token-copy-btn01:active {
  transform: translateY(1px);
}

.grid02-card-pm-token-copy-btn01 :deep(svg) {
  width: 11px;
  height: 11px;
  flex-shrink: 0;
  pointer-events: none;
}

.grid02-card-price-label-gap01 {
  margin-left: 4px;
}

.grid01-card-panel-item01 .value {
  color: var(--text-primary);
  font-weight: 500;
  font-family: var(--font-code-example);
  white-space: nowrap;
}

.grid01-card-panel-item01 .grid02-card-position-value01 {
  min-width: 0;
  text-align: right;
  white-space: normal;
  overflow-wrap: anywhere;
}

.grid01-card-zone-text01 {
  margin-left: 6px;
  color: var(--text-tertiary);
}

.grid01-card-zone-text-highlight01 {
  color: #ff8a00;
}

.label-with-info-icon {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  white-space: nowrap;
}

.label-with-info-icon :deep(.info-icon-wrapper) {
  display: inline-flex;
  align-items: center;
  transform: translateY(1px);
  z-index: 0;
}

.label-with-info-icon :deep(.info-icon-wrapper:hover) {
  z-index: 220;
}

.grid01-card-info-icon01 {
  margin-left: 0;
}

.grid01-card-return-rate-eye-btn01 {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  align-self: center;
  line-height: 1;
  transform: translateY(1px);
}

.grid01-card-return-rate-eye-btn01 svg {
  display: block;
}

.grid01-card-tooltip-text01 {
  line-height: 1.5;
  white-space: pre-line;
}

.grid01-card-tooltip-note01 {
  white-space: pre-line;
}

.grid01-card-book-toggle-btn01 {
  color: var(--text-tertiary);
  background: transparent;
  border: none;
  padding: 0;
  margin: 0;
  width: 17px;
  height: 15px;
  min-width: 17px;
  min-height: 15px;
  flex: 0 0 17px;
  appearance: none;
  -webkit-appearance: none;
  box-shadow: none;
  outline: none;
  transform: none;
  position: relative;
  left: -4px;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  user-select: none;
  transition: all 0.2s ease;
}

.grid01-card-book-toggle-btn01 svg {
  width: 100%;
  height: 100%;
  display: block;
}

.grid01-card-book-toggle-btn01.active {
  color: var(--accent-gold);
  transform: none;
}

.grid01-card-book-toggle-btn01:hover {
  color: var(--accent-gold);
  transform: scale(1.08);
}

.grid01-card-runtime01 {
  padding: 6px 16px 8px;
}

.plan-card :deep(.grid01-card-body01) {
  padding: 0;
  position: relative;
  z-index: 30;
}

.grid01-card-progress01,
.grid01-card-per-order01 {
  display: inline-flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 4px;
  font-size: 12px;
  line-height: 1.2;
  background: var(--bg-segment);
  border: 1px solid var(--plan-border-color, var(--border-color));
  border-radius: 3px;
  padding: 2px 6px;
  margin-bottom: 6px;
  margin-left: -6px;
  max-width: 100%;
  box-sizing: border-box;
}

.grid01-card-runtime01 > .grid01-card-progress01:last-child,
.grid01-card-runtime01 > .grid01-card-per-order01:last-child {
  margin-bottom: 0;
}

.grid01-card-runtime-label01 {
  color: var(--text-secondary);
  flex-shrink: 0;
  font-weight: 500;
  margin: 0;
  white-space: nowrap;
}

.grid01-card-runtime-value01 {
  color: var(--text-primary);
  font-weight: 500;
  font-family: var(--font-binance);
  word-break: break-all;
}

.grid01-card-book-table01 {
  position: relative;
  margin-top: 12px;
}

.grid01-card-fallback-box01 {
  margin-top: 8px;
  max-width: 100%;
}

.grid01-card-fallback-header01 {
  margin-bottom: 6px;
}

.grid01-card-fallback-line01 {
  color: var(--text-primary);
  font-size: 11px;
  line-height: 1.45;
  white-space: normal;
  word-break: break-all;
  overflow-wrap: anywhere;
  font-family: var(--font-binance);
}

.grid01-card-fallback-line01 span {
  white-space: normal;
}

.grid01-card-fallback-line01 + .grid01-card-fallback-line01 {
  margin-top: 4px;
}

.grid01-card-fallback-time01 {
  color: var(--text-tertiary);
  margin-right: 6px;
}

.grid01-card-book-divider01 {
  position: absolute;
  top: 0;
  bottom: 0;
  left: 50%;
  transform: translateX(-50%);
  width: 24px;
  pointer-events: none;
  z-index: 0;
}

.grid01-card-book-divider01::before {
  content: '';
  position: absolute;
  top: 0;
  bottom: 0;
  left: 50%;
  transform: translateX(-50%);
  border-radius: 999px;
}

.grid01-card-book-divider01::before {
  width: 1px;
  background: linear-gradient(
    180deg,
    transparent 0%,
    rgba(255, 255, 255, 0.2) 18%,
    rgba(255, 255, 255, 0.5) 50%,
    rgba(255, 255, 255, 0.2) 82%,
    transparent 100%
  );
}

.grid01-card-book-header01,
.grid01-card-book-row01,
.grid02-card-order-section-divider-row01 {
  position: relative;
  z-index: 1;
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  column-gap: 32px;
  align-items: center;
  font-size: 12px;
  line-height: 1.2;
}

.grid01-card-book-header01 {
  color: var(--text-secondary);
  margin-bottom: 6px;
}

.grid02-card-order-mode-switch01 {
  position: absolute;
  z-index: 2;
  top: -3px;
  left: 50%;
  width: 24px;
  height: 20px;
  padding: 0;
  border: none;
  background: transparent;
  color: rgba(150, 162, 182, 0.72);
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  transform: translateX(-50%);
  transition: color 0.18s ease, transform 0.18s ease;
}

.grid02-card-order-mode-switch01:hover {
  color: rgba(182, 194, 214, 0.92);
}

.grid02-card-order-mode-switch01:active {
  transform: translateX(-50%) translateY(1px);
}

.grid02-card-order-mode-switch01 .exclamation-icon {
  pointer-events: none;
}

.grid01-card-book-side01 {
  min-width: 0;
  padding-bottom: 6px;
  position: relative;
}

.grid01-card-book-side01::after {
  content: '';
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  height: 1px;
  border-radius: 999px;
}

.grid01-card-book-side-buy01::after {
  background: linear-gradient(90deg, rgba(14, 203, 129, 0.9) 0%, rgba(14, 203, 129, 0.18) 100%);
}

.grid01-card-book-side-sell01::after {
  background: linear-gradient(90deg, rgba(246, 70, 93, 0.18) 0%, rgba(246, 70, 93, 0.9) 100%);
}

.grid01-card-book-row01 {
  min-height: 24px;
  color: var(--text-primary);
}

.grid02-card-order-section-divider-row01 {
  min-height: 12px;
}

.grid02-card-order-section-divider-cell01 {
  height: 1px;
  border-radius: 999px;
  background: linear-gradient(
    90deg,
    transparent 0%,
    rgba(255, 255, 255, 0.18) 16%,
    rgba(255, 255, 255, 0.48) 50%,
    rgba(255, 255, 255, 0.18) 84%,
    transparent 100%
  );
}

.grid01-card-book-cell01 {
  display: flex;
  align-items: center;
  min-width: 0;
  gap: 6px;
  font-size: 12px;
  line-height: 1.2;
}

.grid01-card-book-cell-left01 {
  justify-content: flex-start;
}

.grid01-card-book-cell-right01 {
  justify-content: flex-end;
}

.grid01-card-book-side-right01 {
  text-align: right;
}

.grid01-card-order-price01 {
  color: var(--text-primary);
  flex-shrink: 0;
  font-family: var(--font-binance);
  font-size: 12px;
  line-height: 1.2;
}

.grid02-card-outcome-token-yes01 {
  color: var(--accent-blue-base);
}

.grid02-card-outcome-token-no01 {
  color: var(--accent-orange-base);
}

.grid02-card-order-price-with-suffix01 {
  display: inline-flex;
  align-items: center;
  gap: 3px;
}

.grid02-card-order-price-suffix01 {
  display: inline-flex;
  align-items: center;
  line-height: 1;
  transform: translateY(-0.08em);
}

.grid01-card-order-price-wrap01 {
  min-width: 0;
  flex-shrink: 0;
  display: inline-flex;
  align-items: baseline;
  gap: 4px;
  white-space: nowrap;
}

.grid02-card-order-effective-price01 {
  color: var(--text-tertiary, var(--text-disabled));
  flex-shrink: 0;
  font-size: 11px;
  line-height: 1.2;
}

.grid01-card-order-action01 {
  color: var(--text-secondary);
  flex-shrink: 0;
  font-size: 12px;
  line-height: 1.2;
}

.grid01-card-order-action01.grid01-card-order-action-green01 {
  color: var(--accent-green);
}

.grid01-card-order-action01.grid01-card-order-action-red01 {
  color: var(--accent-red);
}

.grid01-card-order-dots01 {
  flex: 1 1 auto;
  min-width: 12px;
  overflow: hidden;
  white-space: nowrap;
  color: rgba(183, 189, 198, 0.44);
  font-size: 10px;
  line-height: 1;
}

.grid01-card-order-dots01::before {
  content: '········································';
  letter-spacing: 1px;
}

.grid01-card-order-empty01 {
  color: var(--text-disabled);
  font-size: 12px;
  line-height: 1.2;
}

.tt-divider {
  height: 1px;
  margin: 6px 0;
  background: var(--border-color);
}
</style>
