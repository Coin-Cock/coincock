import { computed } from 'vue'
import { tradingPanelPreferences } from './tradingPanelPreferences'

const autoAliasPreferences = tradingPanelPreferences.autoAlias.model

export function useAutoAliasPreferences() {
  const isTaskAutoAliasEnabled = computed(() => autoAliasPreferences.value.includes('TASK'))
  const isPlanAutoAliasEnabled = computed(() => autoAliasPreferences.value.includes('PLAN'))
  const isPlanSlotAutoAliasEnabled = computed(() => autoAliasPreferences.value.includes('PLAN_SLOT'))

  return {
    autoAliasPreferences,
    isTaskAutoAliasEnabled,
    isPlanAutoAliasEnabled,
    isPlanSlotAutoAliasEnabled,
  }
}
