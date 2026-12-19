<script setup>
import { ref, watch, computed, onMounted, onUnmounted } from 'vue'
import StrategyAlert from '@/components/strategies/StrategyAlert.vue'
import { readSymbolHistory, SYMBOL_HISTORY_UPDATED_EVENT } from '@/utils/symbolHistory'

// ===== Module: alertView =====
// ===== Inputs =====
const props = defineProps({
  mode: { type: String, default: 'STANDALONE' },
  slotConfig: { type: Object, default: () => ({}) },
  planParams: { type: Object, default: null },
  selectedAccount: String,
  copiedAlert: { type: Object, default: null },
  isSubmitting: Boolean,
})

// ===== Outputs =====
const emit = defineEmits(['submitTask'])

const presetData = ref(null)
const strategyFormRef = ref(null)
defineExpose({ onSubmitSuccess: () => strategyFormRef.value?.onSubmitSuccess() })
const symbolHistory = ref([])

const alertViewLoadSymbolHistory = () => {
  symbolHistory.value = readSymbolHistory()
}

watch(
  () => props.copiedAlert,
  (value) => {
    presetData.value = value || null
  },
  { immediate: true },
)

alertViewLoadSymbolHistory()

onMounted(() => {
  if (typeof window !== 'undefined') {
    window.addEventListener(SYMBOL_HISTORY_UPDATED_EVENT, alertViewLoadSymbolHistory)
  }
})

onUnmounted(() => {
  if (typeof window !== 'undefined') {
    window.removeEventListener(SYMBOL_HISTORY_UPDATED_EVENT, alertViewLoadSymbolHistory)
  }
})

const lockedFields = computed(() => {
  return props.mode === 'EMBEDDED' ? props.slotConfig?._readOnlyFields || [] : []
})
const alertViewPresetParams = computed(() =>
  props.mode === 'STANDALONE' && props.copiedAlert
    ? props.copiedAlert
    : {
        ...(props.planParams && typeof props.planParams === 'object' ? props.planParams : {}),
        ...(props.slotConfig && typeof props.slotConfig === 'object' ? props.slotConfig : {}),
      },
)

const alertViewHandleSubmit = (payload = {}) => {
  emit('submitTask', {
    ...payload,
    _meta: { optimistic: true },
  })
}
</script>

<template>
  <StrategyAlert
    ref="strategyFormRef"
    :mode="mode"
    :presetParams="alertViewPresetParams"
    :lockedFields="lockedFields"
    :planType="planParams?.type"
    :selectedAccount="selectedAccount"
    :isSubmitting="isSubmitting"
    :presetData="presetData"
    :symbolHistory="symbolHistory"
    @submitTask="alertViewHandleSubmit"
  />
</template>
