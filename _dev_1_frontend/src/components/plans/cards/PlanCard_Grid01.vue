<script setup>
import { computed } from 'vue'
import { tGlobal } from '@/i18n'
import api from '@/services/api/client'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import PlanCardBase from '../base/Base_PlanCard.vue'
import { useGridPlanCard, useGridPlanOrderRows } from './useGridPlanCard'
import { usePlanStore } from '@/composables/plan/usePlanStore'
import { useBaseData } from '@/composables/app/useBaseData'
import { useToast } from '@/composables/shared/useToast'
import { appendPlanTradingIdentityToPayload } from '@/composables/plan/planTradingIdentity'
import { fmtTime, formatPnlDisplay } from '@/components/plans/base/planDisplayFormatters'
import { FEED_MODE_PRECISION } from '@/utils/feedMode'
import { requiresHyperliquidPlanLastFeed } from './hyperliquidLastFeed'

const props = defineProps({
  plan: { type: Object, required: true },
  activeContext: { type: Object, default: null },
  globalTasks: { type: Object, default: () => ({}) },
  isPinned: { type: Boolean, default: false },
  planAlias: { type: String, default: '' },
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
const PLAN_CARD_GRID01_RUNTIME_BOOK_EXPANDED_STORAGE_KEY01 = 'plan_card_grid01_runtime_book_expanded'
const PLAN_CARD_GRID01_RETURN_RATE_VISIBILITY_STORAGE_KEY01 =
  'plan_card_grid01_return_rate_visibility'

const {
  isRealizedPnlVisible,
  isUnrealizedPnlVisible,
  isReturnRateVisible,
  remoteTask: grid01CardRemoteTask01,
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
  planType: 'plan_both_grid01',
  draftScope: 'draft_grid01',
  returnRateKey: PLAN_CARD_GRID01_RETURN_RATE_VISIBILITY_STORAGE_KEY01,
  bookExpandedKey: PLAN_CARD_GRID01_RUNTIME_BOOK_EXPANDED_STORAGE_KEY01,
})

const grid01CardGetSelectedAccountId01 = () => localStorage.getItem('trade_selected_account') || ''

const grid01CardPlanTitle01 = computed(() => 'GRID01')

const grid01CardPlanDirectionClass01 = computed(() => {
  const gridType01 = String(grid01CardParams01.value.gridType || '').toUpperCase()
  if (gridType01 === 'LONG') return 'is-long-plan'
  if (gridType01 === 'SHORT') return 'is-short-plan'
  return 'is-neutral-plan'
})

const grid01CardBaseCoin01 = computed(() => {
  const rawSymbol01 = String(grid01CardParams01.value.symbol || '').trim().toUpperCase()
  if (!rawSymbol01) return tGlobal('plan.plan_card_grid01.text.currency')
  if (rawSymbol01.includes('/')) return rawSymbol01.split('/')[0]
  if (rawSymbol01.includes('-')) return rawSymbol01.split('-')[0]
  return rawSymbol01
})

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
  return 'USDT'
})

const grid01CardDisplaySymbol01 = computed(() =>
  String(grid01CardParams01.value.symbol || '')
    .trim()
    .replace(/\//g, '-'),
)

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

const grid01CardFormatPrice01 = (value01) => {
  if (!Number.isFinite(value01) || value01 <= 0) return '--'
  return String(Number.parseFloat(Number(value01).toPrecision(6)))
}

const grid01CardFormatTriggerSymbol01 = (value01) => {
  if (value01 === '>=') return '≥'
  if (value01 === '<=') return '≤'
  return String(value01 || '').trim()
}

const grid01CardFormatRsiTimeframe01 = (value01) => {
  const normalized01 = String(value01 || '').trim()
  if (normalized01 === '1m') return '1min'
  if (normalized01 === '5m') return '5min'
  if (normalized01 === '15m') return '15min'
  return normalized01 || '--'
}

const grid01CardResolvePriceTriggerText01 = (params01) => {
  const hasPriceTrigger01 =
    String(params01.triggerEnabledPrice || '').toLowerCase() === 'true' ||
    !!params01.triggerEnabledPrice ||
    grid01CardParseNumber01(params01.triggerPrice) > 0

  if (!hasPriceTrigger01) return tGlobal('plan.plan_grid01.text.create_behavior_none')

  return `${grid01CardFormatTriggerSymbol01(params01.triggerCondition)} ${grid01CardFormatPrice01(
    grid01CardParseNumber01(params01.triggerPrice),
  )}`
}

const grid01CardResolveRsiTriggerText01 = (params01) => {
  const rsiMode01 = String(params01.rsiMode || '').trim().toUpperCase()
  const rsiThreshold01 = grid01CardParseNumber01(params01.rsiThreshold)
  if (rsiMode01 === 'NONE' || rsiThreshold01 <= 0) {
    return tGlobal('plan.plan_grid01.text.create_behavior_none')
  }

  return `RSI (${grid01CardFormatRsiTimeframe01(params01.rsiTimeframe)}) ${grid01CardFormatTriggerSymbol01(
    rsiMode01,
  )} ${grid01CardFormatNumber01(rsiThreshold01, 2)}`
}

const grid01CardFormatPnl01 = (value01) => formatPnlDisplay(value01)

const grid01CardResolveGridTypeLabel01 = (gridType01) => {
  if (gridType01 === 'LONG') return tGlobal('plan.plan_grid01.text.long_grid')
  if (gridType01 === 'SHORT') return tGlobal('plan.plan_grid01.text.short_grid')
  return tGlobal('plan.plan_grid01.text.neutral_grid')
}

const grid01CardResolveDistributionLabel01 = (distribution01) => {
  if (distribution01 === 'GEOM') return tGlobal('plan.plan_grid01.text.geometric_grid')
  return tGlobal('plan.plan_grid01.text.arithmetic_grid')
}

const grid01CardResolveCreateBehaviorLabel01 = (behavior01) => {
  if (behavior01 === 'MARKET') return tGlobal('plan.plan_grid01.text.create_behavior_market')
  if (behavior01 === 'CHASE') return tGlobal('plan.plan_grid01.text.create_behavior_chase')
  return tGlobal('plan.plan_grid01.text.create_behavior_none')
}

const grid01CardResolveTerminateBehaviorLabel01 = (behavior01) => {
  if (behavior01 === 'KEEP_POSITION') {
    return tGlobal('plan.plan_grid01.text.terminate_behavior_keep_position')
  }
  if (behavior01 === 'CHASE_CLOSE_ALL') {
    return tGlobal('plan.plan_grid01.text.terminate_behavior_chase_close_all')
  }
  return tGlobal('plan.plan_grid01.text.terminate_behavior_market_close_all')
}

const grid01CardResolveConditionLabel01 = (kind01, mode01, value01, gridType01) => {
  const normalizedMode01 = String(mode01 || '')
    .trim()
    .toUpperCase()
  const normalizedValue01 = String(value01 ?? '').trim()
  const normalizedGridType01 = String(gridType01 || '')
    .trim()
    .toUpperCase()
  if (normalizedMode01 === 'NONE') return tGlobal('plan.plan_grid01.text.create_behavior_none')
  if (!normalizedValue01) return tGlobal('plan.plan_grid01.text.create_behavior_none')

  let compareText01 = tGlobal('plan.plan_grid01.text.condition_compare_gte')
  if (normalizedMode01 === 'PRICE' && normalizedGridType01 === 'NEUTRAL') {
    compareText01 = tGlobal('plan.plan_grid01.text.condition_compare_cross')
  } else if (kind01 === 'SL') {
    compareText01 = tGlobal('plan.plan_grid01.text.condition_compare_lte')
    if (normalizedMode01 === 'PRICE' && normalizedGridType01 === 'SHORT') {
      compareText01 = tGlobal('plan.plan_grid01.text.condition_compare_gte')
    }
  } else if (normalizedMode01 === 'PRICE' && normalizedGridType01 === 'SHORT') {
    compareText01 = tGlobal('plan.plan_grid01.text.condition_compare_lte')
  }

  if (normalizedMode01 === 'PRICE') {
    return `${tGlobal(
      kind01 === 'TP' ? 'plan.plan_grid01.text.tp_mode_price' : 'plan.plan_grid01.text.sl_mode_price',
    )} ${compareText01} ${normalizedValue01}`
  }

  if (normalizedMode01 === 'PROFIT') {
    return `${tGlobal('plan.plan_grid01.text.tp_mode_profit_amount')} ${compareText01} ${normalizedValue01} ${grid01CardQuoteCoin01.value}`
  }

  if (normalizedMode01 === 'LOSS') {
    return `${tGlobal('plan.plan_grid01.text.sl_mode_loss_amount')} ${compareText01} -${normalizedValue01} ${grid01CardQuoteCoin01.value}`
  }

  return `${tGlobal('plan.plan_grid01.text.tp_mode_return_rate')} ${compareText01} ${kind01 === 'TP' ? '' : '-'}${normalizedValue01}%`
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

const grid01CardTheoreticalLiqDisplay01 = computed(() => {
  if (grid01CardRemoteTask01.value) {
    return {
      text01: String(grid01CardStats01.value.theoretical_liq_text || '--'),
      inRange01: !!grid01CardStats01.value.theoretical_liq_in_range,
    }
  }

  const gridType01 = String(grid01CardParams01.value.gridType || '').toUpperCase()
  if (gridType01 === 'LONG') {
    return {
      text01: String(grid01CardParams01.value.estimatedLiqLongText || '--'),
      inRange01: !!grid01CardParams01.value.estimatedLiqLongInRange,
    }
  }
  if (gridType01 === 'SHORT') {
    return {
      text01: String(grid01CardParams01.value.estimatedLiqShortText || '--'),
      inRange01: !!grid01CardParams01.value.estimatedLiqShortInRange,
    }
  }
  return { text01: '--', inRange01: false }
})

const grid01CardBuyOrders01 = computed(() => {
  const rawOrders01 = grid01CardStats01.value.buy_orders
  return Array.isArray(rawOrders01) ? rawOrders01 : []
})

const grid01CardSellOrders01 = computed(() => {
  const rawOrders01 = grid01CardStats01.value.sell_orders
  return Array.isArray(rawOrders01) ? rawOrders01 : []
})

const {
  orderRows: grid01CardOrderRows01,
  thumbnailRows: grid01CardThumbnailRows01,
} = useGridPlanOrderRows(props, grid01CardBuyOrders01, grid01CardSellOrders01)

const grid01CardRealizedFeeText01 = computed(() => {
  const realizedFee01 = Number(grid01CardStats01.value.realized_fee || 0)
  return `-${grid01CardFormatQuote01(Math.abs(realizedFee01), 4)} ${grid01CardQuoteCoin01.value}`
})

const grid01CardUnrealizedPnlText01 = computed(() => {
  const unrealizedPnl01 = Number(grid01CardStats01.value.unpaired_pnl || 0)
  return `${grid01CardFormatPnl01(unrealizedPnl01)} ${grid01CardQuoteCoin01.value}`
})

const grid01CardRealizedProfitText01 = computed(() => {
  const realizedProfit01 = Number(grid01CardStats01.value.paired_profit || 0)
  return `${grid01CardFormatPnl01(realizedProfit01)} ${grid01CardQuoteCoin01.value}`
})

const grid01CardCurrentPositionQtyText01 = computed(() => {
  const qty01 = Number(grid01CardStats01.value.current_position_qty || 0)
  const ratioPct01 = Number(grid01CardStats01.value.current_position_ratio_pct || 0)
  const ratioText01 = ` (${grid01CardFormatNumber01(Math.abs(ratioPct01), 1)}%)`
  if (!Number.isFinite(qty01)) return `0 ${grid01CardBaseCoin01.value}${ratioText01}`

  const absQty01 = grid01CardFormatNumber01(Math.abs(qty01), 8)
  if (qty01 > 0) return `+${absQty01} ${grid01CardBaseCoin01.value}${ratioText01}`
  if (qty01 < 0) return `-${absQty01} ${grid01CardBaseCoin01.value}${ratioText01}`
  return `0 ${grid01CardBaseCoin01.value}${ratioText01}`
})

const grid01CardFormatFallbackRecordText01 = (record01) => {
  const reasonText01 = String(record01?.reason || '--').trim() || '--'
  const qtyText01 = String(record01?.qty_text || '--').trim() || '--'
  const gridPrice01 = grid01CardFormatPrice01(grid01CardParseNumber01(record01?.grid_price_text))
  const actualPrice01 = grid01CardFormatPrice01(grid01CardParseNumber01(record01?.actual_price_text))
  const actualIdentity01 = String(record01?.actual_identity || '--').trim() || '--'
  return [
    `[${reasonText01}]`,
    `[${tGlobal('plan.plan_card_grid01.text.fallback_record_grid_short')}: ${gridPrice01}(${qtyText01})]`,
    `[${tGlobal('plan.plan_card_grid01.text.fallback_record_actual_short')}: ${actualPrice01}(${actualIdentity01})]`,
  ].join(' ')
}

const grid01CardHeaderRows01 = computed(() => {
  const params01 = grid01CardParams01.value
  const gridType01 = String(params01.gridType || '').toUpperCase()
  const createBehavior01 = String(params01.createBehavior || '').toUpperCase()
  const initialQtyText01 =
    createBehavior01 === 'NONE'
      ? tGlobal('plan.plan_grid01.text.create_behavior_none')
      : String(grid01CardStats01.value.create_initial_qty_text || '').trim() ||
        tGlobal('plan.plan_card_grid01.text.calculated_at_startup')

  return [
    {
      label01: tGlobal('plan.plan_card_grid01.text.account_fixed'),
      value01: grid01CardAccountText01.value,
    },
    {
      label01: tGlobal('plan.plan_card_grid01.text.trading_pair_fixed'),
      value01: grid01CardDisplaySymbol01.value || '--',
    },
    {
      label01: tGlobal('plan.plan_card_grid01.text.grid_type_fixed'),
      value01: `${grid01CardResolveGridTypeLabel01(gridType01)} (${grid01CardResolveDistributionLabel01(
        String(params01.gridDistribution || '').toUpperCase(),
      )})`,
    },
    {
      label01: tGlobal('plan.plan_card_grid01.text.price_range_fixed'),
      value01: params01.priceRangeText || `${params01.priceLower ?? '--'}~${params01.priceUpper ?? '--'}`,
    },
    {
      label01: tGlobal('plan.plan_card_grid01.text.grid_count_fixed'),
      value01: String(params01.gridCount ?? '--'),
    },
    {
      label01: tGlobal('plan.plan_card_grid01.text.per_order_quantity_fixed'),
      value01: params01.perOrderQtyText || '--',
    },
    {
      label01: tGlobal('plan.plan_card_grid01.text.fee_rate_fixed'),
      value01:
        params01.makerFeeRateText ||
        `${grid01CardFormatNumber01(grid01CardParseNumber01(params01.makerFeeRate), 4)}%`,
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
      label01: tGlobal('plan.plan_card_grid01.text.rsi_trigger_fixed'),
      value01: grid01CardResolveRsiTriggerText01(params01),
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
      label01: tGlobal('plan.plan_card_grid01.text.initial_position_quantity_runtime'),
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
      label01: tGlobal('plan.plan_card_grid01.text.investment_amount_fixed'),
      value01: `${grid01CardFormatQuote01(grid01CardParseNumber01(params01.investmentAmount), 2)} ${grid01CardQuoteCoin01.value}`,
    },
    {
      label01: tGlobal('plan.plan_card_grid01.text.leverage_fixed'),
      value01: `${grid01CardFormatNumber01(grid01CardParseNumber01(params01.leverage), 2)}x`,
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
        p0: localPlan01.params.symbol,
        p1:
          localPlan01.params.priceRangeText ||
          `${localPlan01.params.priceLower}~${localPlan01.params.priceUpper}`,
        p2:
          localPlan01.params.totalInvestmentText ||
          `${grid01CardFormatQuote01(grid01CardParseNumber01(localPlan01.params.totalAmount), 2)} ${grid01CardQuoteCoin01.value}`,
      }),
    )
    if (!confirmed01) return
  }

  const confirmedMarginRisk01 = confirm(
    tGlobal('plan.plan_card_grid01.dialog.confirm_margin_reserve_notice'),
  )
  if (!confirmedMarginRisk01) return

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
        preference: 'grid01_start',
        title: tGlobal('plan.plan_card_grid01.tooltip.plan_started'),
        message: tGlobal('plan.plan_card_grid01.tooltip.plan_started_message'),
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
    :thumbnailRows="grid01CardThumbnailRows01"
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
        class="tt-row"
      >
        {{ row01.label01 }}{{ row01.value01 }}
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
              {{ grid01CardDisplaySymbol01 || '--' }}{{ $t('plan.plan_card_grid01.text.realtime_price') }}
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
            <span class="label label-with-info-icon">
              {{ $t('plan.plan_card_grid01.text.theoretical_liq_price') }}
              <InfoIcon
                class="grid01-card-info-icon01"
                :title="$t('plan.plan_card_grid01.tooltip.theoretical_liq_title')"
                align="right"
                width="360px"
              >
                <div class="tt-desc grid01-card-tooltip-text01">
                  {{ $t('plan.plan_card_grid01.tooltip.theoretical_liq_desc') }}
                </div>
                <div class="tt-note grid01-card-tooltip-note01">
                  {{ $t('plan.plan_card_grid01.tooltip.theoretical_liq_note') }}
                </div>
              </InfoIcon>
            </span>
            <div class="dot-spacer"></div>
            <span
              class="value"
              :class="{ 'text-red': grid01CardTheoreticalLiqDisplay01.inRange01 }"
            >
              {{ grid01CardTheoreticalLiqDisplay01.text01 }}
            </span>
          </div>
          <div class="grid01-card-panel-item01 panel-item">
            <span class="label">{{ $t('plan.plan_card_grid01.text.realized_fee') }}</span>
            <div class="dot-spacer"></div>
            <span class="value">{{ grid01CardRealizedFeeText01 }}</span>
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
            <span class="value">{{ grid01CardCurrentPositionQtyText01 }}</span>
          </div>
          <div class="grid01-card-panel-item01 panel-item">
            <span class="label label-with-info-icon">
              {{ $t('plan.plan_card_grid01.text.return_rate') }}
              <InfoIcon
                class="grid01-card-info-icon01"
                :title="$t('plan.plan_card_grid01.tooltip.return_rate_title')"
                align="right"
                width="320px"
              >
                <div class="tt-desc grid01-card-tooltip-text01">
                  {{ $t('plan.plan_card_grid01.tooltip.return_rate_desc') }}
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
                <div class="grid01-card-book-side01 grid01-card-book-side-right01 grid01-card-book-side-sell01">
                  {{
                    $t('plan.plan_card_grid01.text.sell_orders_param0', {
                      p0: grid01CardSellOrders01.length,
                    })
                  }}
                </div>
              </div>
              <div
                v-for="row01 in grid01CardOrderRows01"
                :key="`grid01-book-${row01.index01}`"
                class="grid01-card-book-row01"
              >
                <div class="grid01-card-book-cell01 grid01-card-book-cell-left01">
                  <template v-if="row01.buy01">
                    <span class="grid01-card-order-price01">{{ row01.buy01.price }}</span>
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
                    <span class="grid01-card-order-price01">{{ row01.sell01.price }}</span>
                  </template>
                  <template v-else>
                    <span class="grid01-card-order-empty01">--</span>
                  </template>
                </div>
              </div>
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

.grid01-card-panel-item01 .value {
  color: var(--text-primary);
  font-weight: 500;
  font-family: var(--font-code-example);
  white-space: nowrap;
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
  z-index: 1;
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
.grid01-card-book-row01 {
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
