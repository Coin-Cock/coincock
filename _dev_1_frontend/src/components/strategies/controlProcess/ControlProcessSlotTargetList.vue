<script setup>
import { computed } from 'vue'
import { tGlobal } from '@/i18n'
import { resolveControlProcessPlanTypeLabel } from './controlProcessPlanLabels'
import {
  clearControlProcessTargetHighlight,
  dispatchControlProcessTargetHighlight,
} from './controlProcessTargets'

const props = defineProps({
  targets: { type: Array, required: true },
  removable: Boolean,
})
const emit = defineEmits(['remove'])
const groups = computed(() => {
  const result = new Map()
  props.targets.forEach((target) => {
    if (!result.has(target.targetPlanId)) {
      result.set(target.targetPlanId, {
        id: target.targetPlanId, alias: target.targetPlanAlias, planType: target.targetPlanType, targets: [],
      })
    }
    result.get(target.targetPlanId).targets.push(target)
  })
  return [...result.values()]
})
const formatTarget = (id, alias) => tGlobal(alias
  ? 'strategy.strategy_controlprocess.text.target_id_alias_param0_param1'
  : 'strategy.strategy_controlprocess.text.target_id_param0', { p0: id, p1: alias })
</script>

<template>
  <div class="slot-target-list">
    <div v-for="group in groups" :key="group.id" class="slot-target-group">
      <div class="slot-target-plan">
        <span class="slot-target-plan-text" :title="formatTarget(group.id, group.alias)">{{ formatTarget(group.id, group.alias) }}</span>
        <span class="slot-target-scope">{{ resolveControlProcessPlanTypeLabel(group.planType) }}</span>
      </div>
      <div v-for="target in group.targets" :key="target.id" class="slot-target-row"
        @mouseenter="dispatchControlProcessTargetHighlight(target)"
        @mouseleave="clearControlProcessTargetHighlight">
        <span class="slot-target-text" :title="formatTarget(target.displayId, target.alias)">
          {{ formatTarget(target.displayId, target.alias) }}
        </span>
        <span class="slot-target-scope">{{ $t('strategy.strategy_controlprocess.text.slot') }}</span>
        <button v-if="removable" type="button" class="slot-target-remove"
          :title="$t('strategy.strategy_controlprocess.text.remove')"
          @click="emit('remove', target.id)">{{ $t('strategy.strategy_controlprocess.text.remove_symbol') }}</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.slot-target-list { width: 100%; min-width: 0; font-size: 12px; }
.slot-target-plan-text, .slot-target-text {
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0;
}
.slot-target-plan { display: flex; align-items: center; gap: 8px; color: var(--text-secondary); line-height: 26px; }
.slot-target-plan-text { flex: 1; }
.slot-target-row { display: flex; gap: 8px; align-items: center; min-height: 26px; padding-left: 16px; }
.slot-target-text { flex: 1; color: var(--text-primary); }
.slot-target-scope { color: var(--text-secondary); font-size: 11px; }
.slot-target-remove { border: 0; background: transparent; color: var(--text-tertiary); cursor: pointer; padding: 0; font-size: 16px; }
.slot-target-remove:hover { color: var(--accent-red); }
</style>
