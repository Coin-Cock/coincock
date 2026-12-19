<!-- src/components/plans/PlanSettingsModal.vue -->
<script setup>
import { tGlobal } from '@/i18n'
import { ref, computed, onMounted, watch } from 'vue'
import api from '@/services/api/client'
import { usePlanStore } from '@/composables/plan/usePlanStore'
import { SettingsSaveFooter, clonePlan, useSettingsSaveFlow } from '../base/Base_PlanSettings.vue'
import { isFormalPlanId } from '@/utils/recordId'
import {
  formatPlanPrereqLabel,
  isPlanRelaySpecificPrereqConditionAllowed,
  isPlanSelectableAsPrereq,
} from '../base/planPrereqUtils'

// ===== Module: handoffSettings =====
// ===== Inputs =====
const props = defineProps({
  plan: { type: Object, required: true },
})

// ===== Outputs =====
const emit = defineEmits(['close'])

const { localPlans, applyRemotePlanSnapshot } = usePlanStore()
const saveFlow = useSettingsSaveFlow(props, localPlans, emit)
const isSaveDisabled = computed(() => saveFlow.isTerminal.value)
const planAliasMap = ref({})

const localPlan = ref(clonePlan(props.plan))
if (!localPlan.value.params || typeof localPlan.value.params !== 'object') {
  localPlan.value.params = {}
}
if (!localPlan.value.params.prereq_id) {
  localPlan.value.params.prereq_id = 'NONE'
}
if (!localPlan.value.params.prereq_condition) {
  localPlan.value.params.prereq_condition = 'PLAN_COMPLETED'
}

const triggerConditionOptions = computed(() => {
  if (!isPlanRelaySpecificPrereqConditionAllowed(selectedPrereqPlan.value)) {
    return [
      {
        value: 'PLAN_COMPLETED',
        label: tGlobal('plan.plan_settings_handoff.text.trigger_condition_no_matter_what'),
      },
    ]
  }

  return [
    {
      value: 'PLAN_COMPLETED',
      label: tGlobal('plan.plan_settings_handoff.text.trigger_condition_no_matter_what'),
    },
    {
      value: 'RELAY_A_COMPLETED',
      label: tGlobal('plan.plan_settings_handoff.text.trigger_condition_relay_a_only'),
    },
    {
      value: 'RELAY_B_COMPLETED',
      label: tGlobal('plan.plan_settings_handoff.text.trigger_condition_relay_b_only'),
    },
    {
      value: 'ANY_COMPLETED',
      label: tGlobal('plan.plan_settings_handoff.text.trigger_condition_any_completed'),
    },
  ]
})

const selectedPrereqPlan = computed(() => {
  const prereqId = localPlan.value.params?.prereq_id
  if (!prereqId || prereqId === 'NONE') return null
  return localPlans.value.find((plan) => plan.plan_id === prereqId) || null
})

const availableHandoffs = computed(() => {
  // 获取所有子孙节点 ID，防止循环依赖
  const handoffSettingsGetDescendantIds = (rootId, allPlans) => {
    const descendants = new Set()
    const queue = [rootId]
    while (queue.length > 0) {
      const currentId = queue.shift()
      const children = allPlans.filter((p) => p.params && p.params.prereq_id === currentId)
      children.forEach((child) => {
        if (!descendants.has(child.plan_id)) {
          descendants.add(child.plan_id)
          queue.push(child.plan_id)
        }
      })
    }
    return descendants
  }

  const descendantIds = handoffSettingsGetDescendantIds(props.plan.plan_id, localPlans.value)

  return localPlans.value
    .filter((p) => {
      if (!isPlanSelectableAsPrereq(p)) return false
      // 2. 不能是自己
      if (p.plan_id === props.plan.plan_id) return false
      // 3. 不能是自己的子孙节点 (防止由父变子导致死循环)
      if (descendantIds.has(p.plan_id)) return false
      return true
    })
    .sort((a, b) => new Date(b.creation_time) - new Date(a.creation_time))
})

const isPrereqLocked = computed(() => {
  const s = props.plan.status || 'DRAFT'
  // 只有 DRAFT 和 WAITING 状态下允许修改前置依赖
  return !['DRAFT', 'WAITING'].includes(s)
})

const isTriggerConditionLocked = computed(() => {
  const prereqId = localPlan.value.params?.prereq_id
  if (isPrereqLocked.value || !prereqId || prereqId === 'NONE') return true
  return !isPlanRelaySpecificPrereqConditionAllowed(selectedPrereqPlan.value)
})

watch(
  [
    () => localPlan.value.params?.prereq_id,
    isTriggerConditionLocked,
    () => localPlan.value.params?.prereq_condition,
  ],
  ([newPrereqId, locked, newCondition]) => {
    if (newPrereqId && newPrereqId !== 'NONE' && !isFormalPlanId(newPrereqId)) {
      localPlan.value.params.prereq_id = 'NONE'
      return
    }

    if (!newPrereqId || newPrereqId === 'NONE' || locked) {
      if (newCondition !== 'PLAN_COMPLETED') {
        localPlan.value.params.prereq_condition = 'PLAN_COMPLETED'
      }
      return
    }

    const validConditions = ['PLAN_COMPLETED', 'RELAY_A_COMPLETED', 'RELAY_B_COMPLETED', 'ANY_COMPLETED']
    if (!validConditions.includes(newCondition)) {
      localPlan.value.params.prereq_condition = 'PLAN_COMPLETED'
    }
  },
  { immediate: true },
)

const shouldShowCurrentPrereqFallbackOption = computed(() => {
  const prereqId = localPlan.value.params?.prereq_id
  if (!prereqId || prereqId === 'NONE') return false
  if (!isFormalPlanId(prereqId)) return false
  return !availableHandoffs.value.some((p) => p.plan_id === prereqId)
})

const currentPrereqFallbackLabel = computed(() => {
  const prereqId = localPlan.value.params?.prereq_id
  if (!prereqId || prereqId === 'NONE') return ''

  if (selectedPrereqPlan.value) {
    return formatPlanPrereqLabel(selectedPrereqPlan.value, planAliasMap.value)
  }

  return `[ID] ${String(prereqId || '').trim()}`
})

// 别名加载与格式化
onMounted(() => {
  try {
    const saved = localStorage.getItem('plan_aliases')
    if (saved) planAliasMap.value = JSON.parse(saved)
  } catch (e) {
    console.error(tGlobal('plan.plan_settings_handoff.error.failed_load_alias'), e)
  }
})

const handoffSettingsHandleSave = async () => {
  if (saveFlow.abortIfTerminal()) return

  const selectedPrereqId = localPlan.value.params?.prereq_id || 'NONE'
  const selectedPrereqCondition = localPlan.value.params?.prereq_condition || 'PLAN_COMPLETED'

  saveFlow.closeSettings()
  try {
    const payload = {
      prereq_id: selectedPrereqId,
      prereq_condition: selectedPrereqCondition,
    }

    const res = await api.patch(`/plans/${props.plan.plan_id}/params`, payload)

    const localTarget = saveFlow.findLocalTargetPlan()
    if (localTarget) {
      localTarget.params.prereq_id = payload.prereq_id
      localTarget.params.prereq_condition = payload.prereq_condition
    }
    const affectedDraftPlans = Array.isArray(res?.data?.affected_draft_plans)
      ? res.data.affected_draft_plans
      : []
    affectedDraftPlans.forEach((remotePlan) => {
      if (!remotePlan || typeof remotePlan !== 'object') return
      applyRemotePlanSnapshot(
        {
          ...remotePlan,
          plan_id: remotePlan.task_id || remotePlan.plan_id,
          type: remotePlan.strategy_name || remotePlan.type,
        },
        { activeTasksMap: {} },
      )
    })
  } catch (e) {
    alert(saveFlow.formatSaveError(e))
  }
}
</script>

<template>
  <div class="plan-settings-body plan-settings-compact-body">
    <template v-if="plan.type === 'plan_both_handoff'">
      <div class="setting-block plan-settings-compact-block">
        <div class="merged-row">
          <div class="merged-col">
            <div class="sb-header">
              <span class="setting-label">{{
                $t('plan.plan_settings_handoff.text.pre_strategy_card')
              }}</span>
            </div>
            <div class="select-lock-container">
              <select
                v-option-title
                v-model="localPlan.params.prereq_id"
                class="full-width-select"
                :disabled="isPrereqLocked"
                style="
                  width: 100%;
                  height: 32px;
                  background: var(--bg-input);
                  background-image: none !important;
                  border: 1px solid var(--border-color);
                  color: var(--text-primary);
                  border-radius: 4px;
                  padding-left: 12px;
                  padding-right: 32px;
                  appearance: none;
                  -webkit-appearance: none;
                "
                :style="isPrereqLocked ? 'opacity: 0.6; cursor: not-allowed; padding-left: 30px;' : ''"
              >
                <option :value="'NONE'">{{
                  $t('plan.plan_settings_handoff.text.no_pre_strategy_card_trigger_immediately')
                }}</option>
                <option
                  v-if="shouldShowCurrentPrereqFallbackOption"
                  :value="localPlan.params.prereq_id"
                >
                  {{ currentPrereqFallbackLabel }}
                </option>
                <option v-for="p in availableHandoffs" :key="p.plan_id" :value="p.plan_id">
                  {{ formatPlanPrereqLabel(p, planAliasMap) }}
                </option>
              </select>
              <div class="select-chevron">
                <svg
                  viewBox="0 0 24 24"
                  width="16"
                  height="16"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="2"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                >
                  <polyline points="6 9 12 15 18 9"></polyline>
                </svg>
              </div>
              <div v-if="isPrereqLocked" class="lock-indicator">
                <svg
                  viewBox="0 0 24 24"
                  width="14"
                  height="14"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="2"
                >
                  <rect x="3" y="11" width="18" height="11" rx="2" ry="2"></rect>
                  <path d="M7 11V7a5 5 0 0 1 10 0v4"></path>
                </svg>
              </div>
            </div>
          </div>

          <div class="vertical-divider" aria-hidden="true"></div>

          <div class="merged-col">
            <div class="sb-header">
              <span class="setting-label">{{
                $t('plan.plan_settings_handoff.text.trigger_condition')
              }}</span>
            </div>
            <div class="select-lock-container">
              <select
                v-option-title
                v-model="localPlan.params.prereq_condition"
                class="full-width-select"
                :disabled="isTriggerConditionLocked"
                style="
                  width: 100%;
                  height: 32px;
                  background: var(--bg-input);
                  background-image: none !important;
                  border: 1px solid var(--border-color);
                  color: var(--text-primary);
                  border-radius: 4px;
                  padding-left: 12px;
                  padding-right: 32px;
                  appearance: none;
                  -webkit-appearance: none;
                "
                :style="
                  isTriggerConditionLocked
                    ? 'opacity: 0.6; cursor: not-allowed; padding-left: 30px;'
                    : ''
                "
              >
                <option v-for="opt in triggerConditionOptions" :key="opt.value" :value="opt.value">
                  {{ opt.label }}
                </option>
              </select>
              <div class="select-chevron">
                <svg
                  viewBox="0 0 24 24"
                  width="16"
                  height="16"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="2"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                >
                  <polyline points="6 9 12 15 18 9"></polyline>
                </svg>
              </div>
              <div v-if="isTriggerConditionLocked" class="lock-indicator">
                <svg
                  viewBox="0 0 24 24"
                  width="14"
                  height="14"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="2"
                >
                  <rect x="3" y="11" width="18" height="11" rx="2" ry="2"></rect>
                  <path d="M7 11V7a5 5 0 0 1 10 0v4"></path>
                </svg>
              </div>
            </div>
          </div>
        </div>
        <div class="setting-hint plan-settings-compact-hint">
          {{ $t('plan.plan_settings_handoff.text.select_another_running_waiting_handoff_schedule_precondition') }}
        </div>
      </div>
    </template>

    <SettingsSaveFooter :disabled="isSaveDisabled" @save="handoffSettingsHandleSave" />
  </div>
</template>

<style scoped>
@import '@/components/plans/base/plancard.css';
</style>
