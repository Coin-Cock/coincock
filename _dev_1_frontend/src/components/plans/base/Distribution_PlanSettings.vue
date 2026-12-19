<script setup>
import { tGlobal } from '@/i18n'
import { computed } from 'vue'
import PlanSettingsBase from './Base_PlanSettings.vue'
import PlanSettingsCPM from '../settings/PlanSettings_CPM.vue'
import PlanSettingsCFswing01 from '../settings/PlanSettings_CFswing01.vue'
import PlanSettingsCFswing02 from '../settings/PlanSettings_CFswing02.vue'
import PlanSettingsHandoff from '../settings/PlanSettings_Handoff.vue'
import PlanSettingsScaled from '../settings/PlanSettings_Scaled.vue'
import PlanSettingsGC from '../settings/PlanSettings_GC.vue'
import PlanSettingsGrid01 from '../settings/PlanSettings_Grid01.vue'
import PlanSettingsGrid02 from '../settings/PlanSettings_Grid02.vue'

const props = defineProps({
  title: { type: String, default: tGlobal('plan.distribution_plan_settings.tooltip.policy_details_configuration') },
  plan: { type: Object, required: true },
  realtimeInvested: { type: Number, default: 0 },
  liveParams: { type: Object, default: null },
  liveTask: { type: Object, default: null },
  allAccounts: { type: Array, default: () => [] },
  globalTasks: { type: Object, default: () => ({}) },
})

const emit = defineEmits(['close'])

// ============================================================
// 计划类型分发
// ============================================================
const isCpm = computed(() => props.plan?.type === 'plan_both_CPM')
const isScaled = computed(() => props.plan?.type === 'plan_both_Scaled')
const isCfSwing01 = computed(() => props.plan?.type === 'plan_both_CFswing01')
const isCfSwing02 = computed(() => props.plan?.type === 'plan_both_CFswing02')
const isHandoff = computed(() => props.plan?.type === 'plan_both_handoff')
const isGc = computed(() => props.plan?.type === 'plan_both_gc')
const isGrid01 = computed(() => props.plan?.type === 'plan_both_grid01')
const isGrid02 = computed(() => props.plan?.type === 'plan_both_grid02')

const settingsComponent = computed(() => {
  if (isCpm.value) return PlanSettingsCPM
  if (isScaled.value) return PlanSettingsScaled
  if (isCfSwing01.value) return PlanSettingsCFswing01
  if (isCfSwing02.value) return PlanSettingsCFswing02
  if (isHandoff.value) return PlanSettingsHandoff
  if (isGc.value) return PlanSettingsGC
  if (isGrid01.value) return PlanSettingsGrid01
  if (isGrid02.value) return PlanSettingsGrid02
  const unknownType = props.plan?.type || 'UNKNOWN'
  throw new Error(tGlobal('plan.distribution_plan_settings.error.distribution_plansettings_unrecognized_plan_type_param0', { p0: unknownType }))
})
</script>

<template>
  <PlanSettingsBase :title="title" @close="emit('close')">
    <component :is="settingsComponent" v-bind="props" @close="emit('close')" />
  </PlanSettingsBase>
</template>
