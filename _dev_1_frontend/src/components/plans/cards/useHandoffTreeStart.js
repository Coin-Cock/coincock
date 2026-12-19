import { computed, ref, unref } from 'vue'
import { tGlobal } from '@/i18n'
import api from '@/services/api/client'
import { useGlobalTasks } from '@/composables/tasks/useGlobalTasks'
import { usePlanStore } from '@/composables/plan/usePlanStore'
import { useToast } from '@/composables/shared/useToast'
import { acquirePlanStartLock, releasePlanStartLock } from '@/composables/plan/usePlanStartSingleFlight'
import { getDefaultPlanFeedMode, normalizeFeedMode } from '@/utils/feedMode'
import { isPlanTypeSupportedAsPrereqParent } from '../base/planPrereqUtils'

const resolveMaybeRef = (value) => {
  if (typeof value === 'function') return value()
  return unref(value)
}

const getSelectedAccountId = () => localStorage.getItem('trade_selected_account') || ''

export function useHandoffTreeStart({ rootPlan, availableAccounts, onFeedModeResolved } = {}) {
  const { localPlans } = usePlanStore()
  const { fetchGlobalTasks } = useGlobalTasks()
  const { addToast } = useToast()
  const isHandoffTreeStarting = ref(false)

  const resolvedRootPlan = computed(() => resolveMaybeRef(rootPlan) || null)

  const collectDescendants = (parentId, seen = new Set()) => {
    const normalizedParentId = String(parentId || '').trim()
    if (!normalizedParentId || seen.has(normalizedParentId)) return []
    seen.add(normalizedParentId)

    const children = localPlans.value.filter(
      (plan) =>
        isPlanTypeSupportedAsPrereqParent(plan?.type) &&
        String(plan?.params?.prereq_id || '').trim() === normalizedParentId,
    )
    return children.flatMap((child) => [child, ...collectDescendants(child.plan_id, seen)])
  }

  const handoffTreeDescendants = computed(() => {
    const plan = resolvedRootPlan.value
    if (plan?.type !== 'plan_both_handoff') return []
    return collectDescendants(plan.plan_id)
  })

  const handoffTreePostPlanCount = computed(() => handoffTreeDescendants.value.length)

  const handleStartHandoffTree = async () => {
    const plan = resolvedRootPlan.value
    const rootPlanId = String(plan?.plan_id || '').trim()
    if (plan?.type !== 'plan_both_handoff' || !rootPlanId) return false
    if (!acquirePlanStartLock(rootPlanId)) return false
    isHandoffTreeStarting.value = true

    try {
      const draftCount = [plan, ...handoffTreeDescendants.value].filter((item) => item?.status === 'DRAFT').length
      if (draftCount === 0) {
        alert(tGlobal('plan.plan_card_handoff.dialog.plans_strategy_tree_started_no_action_required'))
        return false
      }

      const msg =
        tGlobal('plan.plan_card_handoff.text.cascade_start_confirmation') +
        tGlobal('plan.plan_card_handoff.text.entire_strategy_tree_including_plan_launched_soon_total_param0_plans_launched', { p0: draftCount }) +
        tGlobal('plan.plan_card_handoff.text.sure_want_execute_one_click')

      if (!confirm(msg)) return false

      const params = plan.params && typeof plan.params === 'object' ? plan.params : {}
      const planFeedMode = normalizeFeedMode(
        params.feedMode ||
          params.feed_mode ||
          params.marketFeedMode ||
          params.market_feed_mode,
        getDefaultPlanFeedMode(plan.type),
      )
      if (typeof onFeedModeResolved === 'function') onFeedModeResolved(planFeedMode)

      const startPayload = { feedMode: planFeedMode }
      const selectedAccountId = getSelectedAccountId()
      if (selectedAccountId) {
        const [exchange, accName] = selectedAccountId.split('/')
        if (exchange && accName) {
          startPayload.exchange = exchange
          startPayload.account = accName
          const accounts = Array.isArray(resolveMaybeRef(availableAccounts))
            ? resolveMaybeRef(availableAccounts)
            : []
          const accObj = accounts.find((account) => account.id === selectedAccountId)
          startPayload.account_desc = accObj ? accObj.name : accName
        }
      } else if (!params.exchange || !params.account) {
        alert(tGlobal('plan.plan_card_handoff.dialog.select_trading_account_top_first'))
        return false
      }

      const res = await api.post(`/plans/handoff/${rootPlanId}/start-tree`, startPayload)
      const startedPlans = Array.isArray(res.data?.started_plans) ? res.data.started_plans : []
      const now = Date.now()
      startedPlans.forEach((item) => {
        const startedPlan = localPlans.value.find((candidate) => candidate.plan_id === item.plan_id)
        if (!startedPlan) return
        startedPlan.status = item.status || 'PENDING'
        startedPlan._local_start_time = now
      })
      await fetchGlobalTasks()

      const startedCount = Number.parseInt(res.data?.started_count, 10) || 0
      if (startedCount <= 0) {
        alert(tGlobal('plan.plan_card_handoff.dialog.plans_strategy_tree_started_no_action_required'))
        return false
      }
      addToast({
        preference: 'plan_tree_start',
        title: tGlobal('plan.plan_card_handoff.button.start_tree'),
        message: tGlobal('plan.use_plan_execution.dialog.policy_tree_startup_instructions_sent_param0_plans_total', { p0: startedCount }),
        type: 'success',
        duration: 1000,
      })
      return true
    } catch (error) {
      alert(tGlobal('plan.plan_card_handoff.dialog.startup_failed_param0', { p0: error.response?.data?.detail || error.message }))
      return false
    } finally {
      releasePlanStartLock(rootPlanId)
      isHandoffTreeStarting.value = false
    }
  }

  return {
    handoffTreeDescendants,
    handoffTreePostPlanCount,
    handleStartHandoffTree,
    isHandoffTreeStarting,
  }
}
