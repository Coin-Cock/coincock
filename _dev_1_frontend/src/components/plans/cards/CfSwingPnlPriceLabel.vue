<script setup>
import { computed, ref, watch } from 'vue'
import { I18nT } from 'vue-i18n'
import { tGlobal } from '@/i18n'
import api from '@/services/api/client'
import { useToast } from '@/composables/shared/useToast'
import { isFormalPlanId } from '@/utils/recordId'

const props = defineProps({
  plan: { type: Object, required: true },
  runtimePlan: { type: Object, required: true },
  symbol: { type: String, required: true },
})
const { addToast } = useToast()
const submitting = ref(false)
const pendingType = ref('')
const busy = computed(() => submitting.value || !!pendingType.value)
const priceType = computed(() =>
  props.runtimePlan.realtime_stats?.pnlPriceType ||
  props.runtimePlan.params?.pnlPriceType ||
  props.plan.params?.pnlPriceType ||
  'MARK',
)
const terminal = computed(() =>
  ['COMPLETED', 'CANCELLED', 'FAILED', 'PARTIAL', 'SETTLING'].includes(
    String(props.runtimePlan.status || props.plan.status || '').toUpperCase(),
  ),
)

watch(
  [() => props.runtimePlan.realtime_stats?.pnlPriceType, terminal],
  ([appliedType, ended]) => {
    if (ended || appliedType === pendingType.value) pendingType.value = ''
  },
)

const switchPrice = async () => {
  if (busy.value || terminal.value) return
  const target = priceType.value === 'MARK' ? 'LAST' : 'MARK'
  pendingType.value = target
  submitting.value = true
  try {
    const planId = props.plan.plan_id
    if (isFormalPlanId(planId)) {
      await api.patch(
        `/plans/cfswing/${planId}/pnl-price`, { price_type: target }, { timeout: 12000 },
      )
    }
    for (const plan of new Set([props.plan, props.runtimePlan])) {
      plan.params ||= {}
      plan.params.pnlPriceType = target
    }
    const status = String(props.runtimePlan.status || props.plan.status || '').toUpperCase()
    if (!isFormalPlanId(planId) || status === 'DRAFT' ||
        props.runtimePlan.realtime_stats?.pnlPriceType === target || terminal.value) {
      pendingType.value = ''
    }
  } catch {
    pendingType.value = ''
    addToast({ preference: 'cfswing_pnl_price', message: tGlobal('plan.cfswing_pnl_price.switch_failed'), type: 'error' })
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <I18nT keypath="plan.cfswing_pnl_price.label" tag="span" scope="global" class="label">
    <template #symbol>{{ symbol }}</template>
    <template #priceType>
      <button
        type="button"
        class="cfswing-pnl-price-button"
        :disabled="busy || terminal"
        :aria-busy="busy"
        @click.stop="switchPrice"
      >{{ $t(`plan.cfswing_pnl_price.${priceType === 'LAST' ? 'last' : 'mark'}`) }}</button>
    </template>
  </I18nT>
</template>

<style scoped>
.cfswing-pnl-price-button {
  appearance: none;
  border: 0;
  border-radius: 0;
  padding: 0;
  margin: 0;
  background: transparent;
  box-shadow: none;
  color: var(--accent-gold);
  font: inherit;
  cursor: pointer;
}

.cfswing-pnl-price-button:hover,
.cfswing-pnl-price-button:disabled {
  font-weight: 700;
}

.cfswing-pnl-price-button:disabled {
  color: var(--text-secondary);
  background: transparent;
  cursor: not-allowed;
  opacity: 1;
}
</style>
