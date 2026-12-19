import { computed, onMounted, ref, watch } from 'vue'
import api from '@/services/api/client'
import { usePageConfigMemory } from '@/composables/user/usePageConfigMemory'
import { scheduleDeferredStorageWrite } from '@/utils/deferredStorage'
import { readControlProcessAliasMaps } from '@/components/strategies/controlProcess/controlProcessTargets'
import { processStateText, stateText, processStates } from './processStateDisplay'

export function toggleStateSelection(selected, state) {
  if (state === 'ANY') return ['ANY']
  const specific = selected.filter(item => item !== 'ANY')
  return specific.includes(state) ? specific.filter(item => item !== state) : [...specific, state]
}

export function useProcessStateAlert(props, emit, form) {
  const targets = ref([])
  const targetId = ref('')
  const targetLabel = ref('')
  const before = ref(['ANY'])
  const after = ref(['ANY'])
  const loadFailed = ref(false)
  const storageKey = 'alert_process_state_compare_seconds'
  const savedDelay = localStorage.getItem(storageKey)
  const compareSeconds = ref(savedDelay === null ? '60' : savedDelay)
  watch(compareSeconds, value => scheduleDeferredStorageWrite(storageKey, String(value)))
  usePageConfigMemory('strategy:alert:process-state', {
    'alert.process.targetId': targetId,
    'alert.process.before': before,
    'alert.process.after': after,
    'alert.process.compareSeconds': compareSeconds,
  }, { enabled: () => !props.presetData && props.mode !== 'EMBEDDED' })
  const selectedTarget = computed(() => targets.value.find(item => item.id === targetId.value))
  const stateLabel = (side) => {
    const scope = selectedTarget.value?.scope
    return processStateText(scope ? `${side}_${scope.toLowerCase()}` : side)
  }
  const stateOptions = computed(() => [
    { id: 'ANY', label: stateText('ANY') },
    ...(selectedTarget.value?.states || []).map(id => ({
      id, label: stateText(id), textColor: `var(--process-state-${id.toLowerCase().replaceAll('_', '-')})`,
    })),
  ])
  const afterOptions = computed(() => stateOptions.value.filter(item =>
    before.value.includes('ANY') || (item.id !== 'ANY' && !before.value.includes(item.id)),
  ).map(item => item.id === 'ANY' && before.value.includes('ANY') && after.value.includes('ANY')
    ? { ...item, label: processStateText('any_different') } : item))
  watch(afterOptions, options => {
    if (!selectedTarget.value) return
    const allowed = after.value.filter(state => options.some(item => item.id === state))
    if (allowed.length !== after.value.length) after.value = allowed
  })
  const refresh = async () => {
    try {
      const response = await api.get('/alerts/process-state/targets')
      const aliases = readControlProcessAliasMaps()
      const source = props.presetData || props.presetParams || {}
      const ownId = source.task_id || source.editing_task_id
      targets.value = response.data.filter(item => item.id !== ownId).map(item => ({
        ...item,
        alias: (item.scope === 'PLAN' ? aliases.planAliases : aliases.taskAliases)[item.id] || item.alias,
      })).sort((left, right) => (left.alias || left.id).localeCompare(right.alias || right.id, 'zh-CN', { numeric: true }))
      if (selectedTarget.value) targetLabel.value = selectedTarget.value.alias || selectedTarget.value.id
      loadFailed.value = false
    } catch {
      loadFailed.value = true
      targets.value = []
    }
  }
  const chooseTarget = (target) => {
    if (targetId.value === target.id) return
    targetId.value = target.id
    targetLabel.value = target.alias || target.id
    before.value = ['ANY']
    after.value = ['ANY']
  }
  const blockedReason = computed(() => {
    if (form.alertTriggerCountReason) return form.alertTriggerCountReason
    if (loadFailed.value) return processStateText('load_failed')
    if (!selectedTarget.value) return processStateText('invalid_target')
    if (!before.value.length || !after.value.length) return processStateText('invalid_states')
    const valid = new Set(stateOptions.value.map(item => item.id))
    if ([...before.value, ...after.value].some(state => !valid.has(state))) return processStateText('invalid_states')
    if (!before.value.includes('ANY') && after.value.some(state => state === 'ANY' || before.value.includes(state))) {
      return processStateText('overlapping_states')
    }
    if (compareSeconds.value === '' || !Number.isFinite(Number(compareSeconds.value)) || Number(compareSeconds.value) <= 0 ||
        form.triggerFreq === '' || !Number.isFinite(Number(form.triggerFreq)) || Number(form.triggerFreq) < 0) {
      return processStateText('invalid_delay')
    }
    if (form.expiry === 'CUSTOM' && (!Number.isFinite(Date.parse(form.expiryTimeISO)) || Date.parse(form.expiryTimeISO) <= Date.now())) {
      return processStateText('invalid_expiry')
    }
    return ''
  })
  const submit = () => {
    if (blockedReason.value || props.isSubmitting) return
    emit('submitTask', {
      strategy_name: 'alert', alertMode: 'PROCESS_STATE', symbol: targetId.value,
      processTargetId: targetId.value, processTargetLabel: targetLabel.value,
      processBeforeStates: JSON.stringify(before.value), processAfterStates: JSON.stringify(after.value),
      processCompareSeconds: Number(compareSeconds.value), triggerFreq: Number(form.triggerFreq),
      isOnce: form.alertEffectiveIsOnce, triggerCondition: '>=', triggerPrice: '0',
      feedMode: 'NONE', feed_mode: 'NONE', marketFeedMode: 'NONE', market_feed_mode: 'NONE',
      expiry: form.expiry, expiryTimeISO: form.expiry === 'CUSTOM' ? form.expiryTimeISO : undefined,
      enableAudio: form.enableAudio, enableNotify: form.enableNotify, audioFile: form.selectedAudio,
    })
  }
  watch(() => props.presetData || props.presetParams, raw => {
    const data = raw ? { ...raw, ...raw.params, ...raw.args } : null
    if (data?.alertMode !== 'PROCESS_STATE') return
    targetId.value = data.processTargetId
    targetLabel.value = data.processTargetLabel
    before.value = [...processStates(data.processBeforeStates)]
    after.value = [...processStates(data.processAfterStates)]
    compareSeconds.value = String(data.processCompareSeconds)
  }, { immediate: true })
  onMounted(refresh)
  return { targets, targetId, selectedTarget, stateLabel, before, after, compareSeconds, stateOptions, afterOptions,
    refresh, chooseTarget, blockedReason, submit, toggleStateSelection }
}
