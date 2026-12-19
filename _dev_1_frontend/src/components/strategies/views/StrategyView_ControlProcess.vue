<script setup>
import { computed, inject, onMounted, onUnmounted, ref, watch } from 'vue'
import { STRATEGY_PARENT_PLAN_ID_KEY } from '@/components/strategies/composables/strategyConfigurationContext'
import { tGlobal } from '@/i18n'
import { CONTROL_PROCESS_TYPE_LABEL_KEYS } from '@/components/strategies/controlProcess/controlProcessConfirmation'
import StrategyControlProcess from '@/components/strategies/StrategyControlProcess.vue'
import { usePlanStore } from '@/composables/plan/usePlanStore'
import { useGlobalTasks } from '@/composables/tasks/useGlobalTasks'
import {
  FRONTEND_POLLING_KEYS,
  FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
  getFrontendPollingIntervalMs,
} from '@/composables/app/useFrontendPollingSettings'
import {
  CONTROL_PROCESS_TYPE,
  buildControlProcessTargetOptions,
  buildControlProcessSourceTaskMap,
  mergeControlProcessTargetsWithOptions,
  normalizeControlProcessType,
  normalizeStoredControlProcessTargets,
  readControlProcessAliasMaps,
  serializeControlProcessTargets,
  isControlProcessOwnSlotTarget,
} from '@/components/strategies/controlProcess/controlProcessTargets'

const props = defineProps({
  mode: { type: String, default: 'STANDALONE' },
  slotConfig: { type: Object, default: () => ({}) },
  planParams: { type: Object, default: null },
  globalTasks: { type: Object, default: () => ({}) },
  isSubmitting: Boolean,
})

const emit = defineEmits(['submitTask'])

const { localPlans } = usePlanStore()
const parentPlanId = inject(STRATEGY_PARENT_PLAN_ID_KEY)
const currentSlotTarget = computed(() => props.mode === 'EMBEDDED'
  ? { planId: parentPlanId.value, slotIndex: Number(props.slotConfig._si) }
  : null,
)
const { fetchGlobalTasks } = useGlobalTasks()

const CONTROL_PROCESS_DEFAULT_TYPE_STORAGE_KEY = 'controlprocess_default_type'
const controlProcessReadStoredType = () => {
  const saved =
    typeof localStorage !== 'undefined' ? localStorage.getItem(CONTROL_PROCESS_DEFAULT_TYPE_STORAGE_KEY) : ''
  const normalized = String(saved || '').trim().toUpperCase()
  return Object.values(CONTROL_PROCESS_TYPE).includes(normalized)
    ? normalized
    : CONTROL_PROCESS_TYPE.GENERAL_STOP
}

const controlType = ref(controlProcessReadStoredType())
const selectedTargets = ref([])
const aliasMaps = ref(readControlProcessAliasMaps())
const isApplyingPreset = ref(false)
let availableObjectsPollingTimer = null

const controlTypeOptions = computed(() => Object.entries(CONTROL_PROCESS_TYPE_LABEL_KEYS).map(
  ([value, labelKey]) => ({ value, label: tGlobal(labelKey) }),
))

const controlTypeStorageKey = computed(() => {
  const source = props.slotConfig || {}
  const hasStoredType = Boolean(
    source.controlType ||
      source.control_type ||
      source.params?.controlType ||
      source.params?.control_type,
  )
  return hasStoredType ? '' : CONTROL_PROCESS_DEFAULT_TYPE_STORAGE_KEY
})

const currentTaskId = computed(() =>
  String(props.slotConfig?.task_id || props.slotConfig?.editing_task_id || '').trim(),
)

const availableTargetSourceTaskMap = computed(() =>
  buildControlProcessSourceTaskMap(props.globalTasks, localPlans.value),
)

const availableTargetOptions = computed(() =>
  buildControlProcessTargetOptions(availableTargetSourceTaskMap.value, controlType.value, {
    aliasMaps: aliasMaps.value,
    excludeIds: currentTaskId.value ? [currentTaskId.value] : [],
    sourceSlot: currentSlotTarget.value,
  }),
)

const refreshAvailableObjects = async () => {
  aliasMaps.value = readControlProcessAliasMaps()
  try {
    await fetchGlobalTasks()
  } catch (error) {
    console.error('[ControlProcess]', tGlobal('ui.frontend_log.control_targets_refresh_failed'), error)
  }
}

const excludeOwnSlotTargets = (targets) => controlType.value === CONTROL_PROCESS_TYPE.GENERAL_DISPATCH_PLAN_SLOTS
  ? targets.filter((target) => !isControlProcessOwnSlotTarget(target, currentSlotTarget.value))
  : targets

const stopAvailableObjectsPolling = () => {
  if (!availableObjectsPollingTimer) return
  clearInterval(availableObjectsPollingTimer)
  availableObjectsPollingTimer = null
}

const startAvailableObjectsPolling = () => {
  stopAvailableObjectsPolling()
  void refreshAvailableObjects()
  availableObjectsPollingTimer = setInterval(() => {
    void refreshAvailableObjects()
  }, getFrontendPollingIntervalMs(FRONTEND_POLLING_KEYS.AVAILABLE_LIST_OBJECTS))
}

const handleAvailableObjectsPollingSettingsUpdated = () => {
  startAvailableObjectsPolling()
}

const applyPreset = () => {
  const source = props.slotConfig || {}
  const rawTargets =
    source.controlTargets ||
    source.control_targets ||
    source.params?.controlTargets ||
    source.params?.control_targets ||
    []

  isApplyingPreset.value = true
  controlType.value = normalizeControlProcessType(
    source.controlType ||
      source.control_type ||
      source.params?.controlType ||
      source.params?.control_type ||
      controlProcessReadStoredType(),
  )
  selectedTargets.value = mergeControlProcessTargetsWithOptions(
    excludeOwnSlotTargets(normalizeStoredControlProcessTargets(rawTargets)),
    availableTargetOptions.value,
  )
  isApplyingPreset.value = false
}

const toggleTarget = (target) => {
  if (target.isGroup || (controlType.value === CONTROL_PROCESS_TYPE.GENERAL_DISPATCH_PLAN_SLOTS &&
      isControlProcessOwnSlotTarget(target, currentSlotTarget.value))) return
  const nextTarget = mergeControlProcessTargetsWithOptions([target], availableTargetOptions.value)[0]
  if (!nextTarget) return

  const exists = selectedTargets.value.some((item) => item.id === nextTarget.id)
  if (exists) {
    selectedTargets.value = selectedTargets.value.filter((item) => item.id !== nextTarget.id)
    return
  }

  selectedTargets.value = [...selectedTargets.value, nextTarget]
}

const removeTarget = (targetId) => {
  const normalizedTargetId = String(targetId || '').trim()
  if (!normalizedTargetId) return
  selectedTargets.value = selectedTargets.value.filter((item) => item.id !== normalizedTargetId)
}

const buildSubmitPayload = () => {
  const normalizedTargets = serializeControlProcessTargets(excludeOwnSlotTargets(selectedTargets.value))
  const targetIds = normalizedTargets.map((item) => item.id)

  return {
    strategy_name: 'controlprocess',
    controlType: controlType.value,
    control_type: controlType.value,
    controlTargets: normalizedTargets,
    control_targets: normalizedTargets,
    controlTargetIds: targetIds,
    control_target_ids: targetIds,
    _meta: { optimistic: false },
  }
}

watch(
  () => [props.slotConfig, props.mode],
  () => {
    applyPreset()
  },
  { immediate: true, deep: true },
)

watch(controlType, (nextType, previousType) => {
  if (isApplyingPreset.value) return
  if (nextType === previousType) return

  const optionIdSet = new Set(availableTargetOptions.value.filter((item) => !item.isGroup).map((item) => item.id))
  selectedTargets.value = mergeControlProcessTargetsWithOptions(
    selectedTargets.value.filter((item) => optionIdSet.has(item.id)),
    availableTargetOptions.value,
  )
})

watch(
  availableTargetOptions,
  (nextOptions) => {
    selectedTargets.value = mergeControlProcessTargetsWithOptions(excludeOwnSlotTargets(selectedTargets.value), nextOptions)
  },
  { deep: true },
)

onMounted(() => {
  startAvailableObjectsPolling()
  if (typeof window !== 'undefined') {
    window.addEventListener(
      FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
      handleAvailableObjectsPollingSettingsUpdated,
    )
  }
})

onUnmounted(() => {
  if (typeof window !== 'undefined') {
    window.removeEventListener(
      FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
      handleAvailableObjectsPollingSettingsUpdated,
    )
  }
  stopAvailableObjectsPolling()
})
</script>

<template>
  <StrategyControlProcess
    v-model:controlType="controlType"
    :control-type-options="controlTypeOptions"
    :control-type-storage-key="controlTypeStorageKey"
    :available-target-options="availableTargetOptions"
    :selected-targets="selectedTargets"
    :is-submitting="isSubmitting"
    @toggle-target="toggleTarget"
    @remove-target="removeTarget"
    @submitTask="emit('submitTask', buildSubmitPayload())"
    @refreshAvailableObjects="refreshAvailableObjects"
  />
</template>
