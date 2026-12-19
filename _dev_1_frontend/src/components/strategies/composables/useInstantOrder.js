import { computed, ref, watch } from 'vue'
import { usePageConfigMemory } from '@/composables/user/usePageConfigMemory'
import { useInstantButtonStatePreference } from '@/composables/user/useInstantButtonStatePreference'
import { useTaskInstantButtonPreference } from '@/composables/user/useTaskInstantButtonPreference'

export function useInstantOrder(props, page, scenarioAvailable, isLocked) {
  const { taskInstantButtonEnabled } = useTaskInstantButtonPreference()
  const available = computed(() => taskInstantButtonEnabled.value && scenarioAvailable.value)
  const enabled = ref(false)
  const active = computed(() => available.value && !isLocked('instant') && enabled.value)
  const { instantButtonStatePreference } = useInstantButtonStatePreference()
  const takeSubmitInstant = () => {
    const instant = active.value
    if (instant && props.mode !== 'EMBEDDED' && instantButtonStatePreference.value === 'deactivate') {
      enabled.value = false
    }
    return instant
  }
  watch(() => [props.mode, props.presetParams?.instant], ([mode, value]) => {
    if (mode === 'EMBEDDED' || value !== undefined) enabled.value = value === true
  }, { immediate: true })
  usePageConfigMemory(`strategy:${page}`, {
    instant: { source: enabled, allowed: [true, false], defaultValue: false },
  }, { enabled: () => props.mode !== 'EMBEDDED' && !Object.hasOwn(props.presetParams || {}, 'instant') })
  return { enabled, active, available, takeSubmitInstant }
}
