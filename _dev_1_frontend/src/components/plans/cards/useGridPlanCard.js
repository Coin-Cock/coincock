import { computed, ref, watch } from 'vue'
import { tGlobal } from '@/i18n'
import { FEED_MODE_PRECISION } from '@/utils/feedMode'
import { usePlanRuntimeStateFromBase, usePnlVisibilityFromBase } from '../base/Base_PlanCard.vue'
import { formatPnlDisplay } from '../base/planDisplayFormatters'

export function useGridPlanCard(props, { planType, draftScope, returnRateKey, bookExpandedKey }) {
  const scope = `plan:${String(props.plan?.plan_id || '').trim() || draftScope}`
  const { isRealizedPnlVisible, isUnrealizedPnlVisible } = usePnlVisibilityFromBase({
    defaultRealizedVisible: true,
    defaultUnrealizedVisible: false,
    storageScopeKey: scope,
  })
  const visibilityKey = `${returnRateKey}:${scope}`
  const isReturnRateVisible = ref(false)
  try {
    isReturnRateVisible.value = localStorage.getItem(visibilityKey) === 'true'
  } catch {
    // 可见性偏好不可读取时使用表单初始值。
  }
  watch(isReturnRateVisible, (visible) => {
    try {
      localStorage.setItem(visibilityKey, String(visible))
    } catch {
      // 保留本次显示状态。
    }
  })

  const remoteTask = computed(() => props.globalTasks[props.plan.plan_id] || null)
  const remotePlan = computed(() => remoteTask.value || props.plan)
  const params = computed(() => ({ ...props.plan?.params, ...remoteTask.value?.params }))
  const stats = computed(() => {
    const data = remotePlan.value?.realtime_stats
    return data && typeof data === 'object' ? data : {}
  })
  const buildCopyPlanPayload = () => {
    const source = remotePlan.value || props.plan || {}
    const planParams = source.params && typeof source.params === 'object' ? source.params : {}
    return { type: planType, planId: props.plan.plan_id, params: JSON.parse(JSON.stringify(planParams)) }
  }
  const handleFeedModeUpdate = () => {
    for (const target of [props.plan, props.globalTasks?.[props.plan.plan_id]]) {
      if (!target || typeof target !== 'object') continue
      const targetParams = target.params && typeof target.params === 'object' ? target.params : {}
      target.params = targetParams
      Object.assign(targetParams, {
        feedMode: FEED_MODE_PRECISION,
        feed_mode: FEED_MODE_PRECISION,
        marketFeedMode: FEED_MODE_PRECISION,
        market_feed_mode: FEED_MODE_PRECISION,
      })
    }
  }

  const { planStatus, isPlanReallyOver, isPlanTerminal } = usePlanRuntimeStateFromBase(props)
  const statusClass = computed(() => String(planStatus.value?.class || '').trim().toLowerCase())
  const shouldShowRuntimeBook = computed(() => ['running', 'paused'].includes(statusClass.value))
  const fallbackRecords = computed(() =>
    Array.isArray(stats.value.fallback_records) ? stats.value.fallback_records : [],
  )
  const shouldShowFallbackOnly = computed(() => !shouldShowRuntimeBook.value && fallbackRecords.value.length > 0)
  const isRuntimeBookExpanded = ref(localStorage.getItem(bookExpandedKey) !== '0')
  watch(isRuntimeBookExpanded, (expanded) => localStorage.setItem(bookExpandedKey, expanded ? '1' : '0'))
  const progressText = computed(() => {
    const progress = String(remotePlan.value?.progress || '').trim()
    if (progress) return progress
    return statusClass.value === 'draft' ? tGlobal('plan.plan_card_grid01.text.not_started') : '--'
  })
  const cancelLabel = computed(() =>
    ['draft', 'waiting'].includes(statusClass.value)
      ? tGlobal('plan.plan_card_grid01.text.cancel_plans')
      : tGlobal('plan.plan_card_grid01.text.stopping_strategy'),
  )
  const pairedCountText = computed(() =>
    tGlobal('plan.plan_card_grid01.text.count_param0', { p0: Number(stats.value.paired_count || 0) }),
  )
  const returnRateText = computed(() => `${formatPnlDisplay(Number(stats.value.return_rate || 0))}%`)

  return {
    isRealizedPnlVisible, isUnrealizedPnlVisible, isReturnRateVisible,
    remoteTask, remotePlan, params, stats, buildCopyPlanPayload, handleFeedModeUpdate,
    planStatus, isPlanReallyOver, isPlanTerminal, statusClass, shouldShowRuntimeBook, fallbackRecords,
    shouldShowFallbackOnly, isRuntimeBookExpanded, progressText, cancelLabel, pairedCountText, returnRateText,
  }
}

export function useGridPlanOrderRows(props, buyOrders, sellOrders) {
  const orderRows = computed(() =>
    Array.from({ length: Math.max(buyOrders.value.length, sellOrders.value.length, 1) }, (_, index01) => ({
      index01,
      buy01: buyOrders.value[index01] || null,
      sell01: sellOrders.value[index01] || null,
    })),
  )
  const thumbnailRows = computed(() => {
    const rows = Array.isArray(props.thumbnailRows) ? props.thumbnailRows : []
    const buys = buyOrders.value.length
    const sells = sellOrders.value.length
    const segments = [
      ...(props.isFiveTileColumns ? [] : [{ text: `${tGlobal('plan.plan_card_grid01.text.thumbnail_buy_orders')} ` }]),
      { text: String(buys), className: 'is-buy-count' },
      { text: props.isFiveTileColumns ? ' / ' : ` / ${tGlobal('plan.plan_card_grid01.text.thumbnail_sell_orders')} ` },
      { text: String(sells), className: 'is-sell-count' },
    ]
    return [...rows.slice(0, 2), {
      ...(rows[2] || {}),
      labelKey: 'plan.plan_card_grid01.text.thumbnail_order_count',
      iconName: 'task',
      value: `${buys} / ${sells}`,
      segments,
    }]
  })
  return { orderRows, thumbnailRows }
}
