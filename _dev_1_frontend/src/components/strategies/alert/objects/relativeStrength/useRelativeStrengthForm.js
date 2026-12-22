import { computed, nextTick, ref, watch } from 'vue'
import { tGlobal } from '@/i18n'
import { usePageConfigMemory } from '@/composables/user/usePageConfigMemory'
import { scheduleDeferredStorageWrite } from '@/utils/deferredStorage'
import { useMobileLayout } from '@/composables/app/useMobileLayout'
import { readCustomSelectDefault } from '@/utils/customSelectDefault'

export const STRENGTH_I18N = 'strategy.strategy_alert.relative_strength.'
export const STRENGTH_DELAY_UNITS = {
  SECOND: { factor: 1000, key: 'second' },
  MINUTE: { factor: 60000, key: 'point' },
  HOUR: { factor: 3600000, key: 'hour_2' },
}
export const strengthText = (key, params) => tGlobal(STRENGTH_I18N + key, params)
export const strengthDirectionClass = (direction) => ({
  OUTPERFORM: 'text-green', UNDERPERFORM: 'text-red',
})[direction] || ''
export const strengthDirectionSegments = (key, params, direction) => {
  const marker = '\u0000direction\u0000'
  const text = strengthText(key, { ...params, direction: marker })
  return text.split(marker).flatMap((fragment, index) => [
    ...(index === 0 ? [] : [{
      text: direction == null ? '--' : strengthText(direction.toLowerCase()),
      class: strengthDirectionClass(direction),
    }]),
    { text: fragment },
  ]).filter(segment => segment.text !== '')
}

export function useRelativeStrengthForm(props, emit, form) {
  const formulaA = ref('')
  const formulaB = ref('')
  const confirmedA = ref(false)
  const confirmedB = ref(false)
  const mobileLayout = useMobileLayout()
  const starredMode = mobileLayout?.compact.value
    ? readCustomSelectDefault('alert_relative_strength_comparison_mode_default')
    : null
  const comparisonMode = ref(starredMode === 'CUMULATIVE' ? 'CUMULATIVE' : 'CONTINUOUS')
  const requiredCount = ref('1')
  const strengthDirection = ref('OUTPERFORM')
  const showDirectionHint = ref(true)
  const toggleStrengthDirection = () => {
    strengthDirection.value = strengthDirection.value === 'OUTPERFORM' ? 'UNDERPERFORM' : 'OUTPERFORM'
    showDirectionHint.value = false
  }
  const delayValueKey = 'alert_relative_strength_delay_value'
  const delayUnitKey = 'alert_relative_strength_delay_unit'
  const savedDelayValue = localStorage.getItem(delayValueKey)
  const savedDelayUnit = localStorage.getItem(delayUnitKey)
  const delayValue = ref(savedDelayValue === null ? '15' : savedDelayValue)
  const delayUnit = ref(savedDelayUnit === null ? 'MINUTE' : savedDelayUnit)
  watch(delayValue, value => scheduleDeferredStorageWrite(delayValueKey, String(value)), { flush: 'sync' })
  watch(delayUnit, value => scheduleDeferredStorageWrite(delayUnitKey, value), { flush: 'sync' })
  usePageConfigMemory('strategy:alert:relative-strength', {
    'alert.strength.formulaA': formulaA,
    'alert.strength.formulaB': formulaB,
    'alert.strength.comparisonMode': { source: comparisonMode, allowed: ['CONTINUOUS', 'CUMULATIVE'] },
    'alert.strength.requiredCount': requiredCount,
    'alert.strength.direction': { source: strengthDirection, allowed: ['OUTPERFORM', 'UNDERPERFORM'] },
  }, { enabled: () => !props.presetData && props.mode !== 'EMBEDDED' })
  const unit = computed(() => STRENGTH_DELAY_UNITS[delayUnit.value])
  const queryDelayMs = computed(() => Math.round(Number(delayValue.value) * unit.value.factor))
  const directionText = computed(() => strengthText(strengthDirection.value.toLowerCase()))
  const directionClass = computed(() => strengthDirectionClass(strengthDirection.value))
  const modeText = computed(() => strengthText(comparisonMode.value.toLowerCase()))
  const unitText = computed(() => tGlobal(`strategy.strategy_alert.text.${unit.value.key}`))
  const durationUnitText = computed(() => strengthText(`duration_unit_${delayUnit.value.toLowerCase()}`))
  const displayFormula = (text) => String(text || '--').replace(/\[([A-Z0-9]+)\]/g, '$1')
  const explanationParams = computed(() => ({
    a: displayFormula(formulaA.value), b: displayFormula(formulaB.value),
    delay: `${delayValue.value || '--'} ${durationUnitText.value}`,
    count: requiredCount.value || '--', threshold: form.triggerValue || '--',
    mode: modeText.value, direction: directionText.value,
    sequence: strengthText(`sequence_${comparisonMode.value.toLowerCase()}`),
    relation: strengthText(strengthDirection.value === 'OUTPERFORM' ? 'relation_outperform' : 'relation_underperform'),
    signed: `${strengthDirection.value === 'UNDERPERFORM' ? '-' : ''}${form.triggerValue || '--'}`,
    duration: `${Number(requiredCount.value) * Number(delayValue.value) || '--'} ${durationUnitText.value}`,
  }))
  const explanationSegments = computed(() => strengthDirectionSegments(
    comparisonMode.value === 'CONTINUOUS' ? 'explain_continuous' : 'explain_cumulative',
    explanationParams.value, strengthDirection.value,
  ))
  const positiveInteger = (value) => /^\d+$/.test(String(value)) && Number.isSafeInteger(Number(value)) && Number(value) > 0
  const blockedReason = computed(() => {
    if (form.triggerValue === '' || form.triggerValue == null) return strengthText('criterion_required')
    if (form.alertSubmitBlockedReason) return form.alertSubmitBlockedReason
    if (!formulaA.value || !formulaB.value) return strengthText('formulas_required')
    if (!confirmedA.value || !confirmedB.value) return tGlobal('strategy.strategy_alert.dialog.click_ok_first_verify_validity_formula')
    if (!positiveInteger(requiredCount.value) || !positiveInteger(form.triggerValue)) return strengthText('integers_required')
    if (!Number.isSafeInteger(queryDelayMs.value) || queryDelayMs.value <= 0) return strengthText('delay_required')
    if (form.expiry === 'CUSTOM' && (!Number.isFinite(Date.parse(form.expiryTimeISO)) || Date.parse(form.expiryTimeISO) <= Date.now())) {
      return tGlobal('strategy.strategy_alert.label.custom_expiry_invalid')
    }
    return ''
  })
  const cycleDelayUnit = () => {
    const keys = Object.keys(STRENGTH_DELAY_UNITS)
    const nextUnit = keys[(keys.indexOf(delayUnit.value) + 1) % keys.length]
    const milliseconds = queryDelayMs.value
    delayUnit.value = nextUnit
    if (Number.isFinite(milliseconds) && milliseconds > 0) {
      delayValue.value = String(Math.max(0.01, Number((milliseconds / STRENGTH_DELAY_UNITS[nextUnit].factor).toFixed(2))))
    }
  }
  const submit = () => {
    if (blockedReason.value || props.isSubmitting) return
    const quote = form.selectedExchangeId === 'hyperliquid' ? 'USDC' : 'USDT'
    emit('submitTask', {
      strategy_name: 'alert', alertMode: 'RELATIVE_STRENGTH',
      formulaA: formulaA.value, formulaB: formulaB.value,
      symbol: `${formulaA.value} / ${formulaB.value}`,
      comparisonMode: comparisonMode.value, requiredCount: Number(requiredCount.value),
      strengthDirection: strengthDirection.value, strengthThreshold: Number(form.triggerValue),
      triggerPrice: String(Number(form.triggerValue) / 100),
      triggerCondition: strengthDirection.value === 'OUTPERFORM' ? '>=' : '<=',
      queryDelayMs: queryDelayMs.value, strengthDelayUnit: delayUnit.value,
      triggerFreq: Number(form.triggerFreq), isOnce: form.alertEffectiveIsOnce,
      marketType: form.alertEffectiveMarketType, market_type: form.alertEffectiveMarketType,
      quoteCurrency: quote, quote_currency: quote,
      priceType: form.alertPriceType, price_type: form.alertPriceType,
      expiry: form.expiry, expiryTimeISO: form.expiry === 'CUSTOM' ? form.expiryTimeISO : undefined,
      enableAudio: form.enableAudio, enableNotify: form.enableNotify, audioFile: form.selectedAudio,
    })
  }
  watch(() => props.presetData || props.presetParams, async (raw) => {
    const data = raw ? { ...raw, ...raw.params, ...raw.args } : null
    if (data?.alertMode !== 'RELATIVE_STRENGTH') return
    formulaA.value = data.formulaA
    formulaB.value = data.formulaB
    comparisonMode.value = data.comparisonMode
    requiredCount.value = String(data.requiredCount)
    strengthDirection.value = data.strengthDirection
    delayUnit.value = data.strengthDelayUnit
    delayValue.value = String(data.queryDelayMs / STRENGTH_DELAY_UNITS[data.strengthDelayUnit].factor)
    form.triggerValue = String(data.strengthThreshold)
    await nextTick()
    confirmedA.value = true
    confirmedB.value = true
  }, { immediate: true })
  return {
    formulaA, formulaB, confirmedA, confirmedB, comparisonMode, requiredCount, strengthDirection,
    showDirectionHint, toggleStrengthDirection,
    delayValue, delayUnit, directionText, directionClass, modeText, unitText,
    explanationParams, explanationSegments, blockedReason, cycleDelayUnit, submit,
  }
}
