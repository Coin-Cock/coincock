import { computed, ref, watch } from 'vue'
import { scheduleDeferredStorageWrite } from '@/utils/deferredStorage'

export const AVERAGE_SAMPLE_UNITS = Object.freeze({
  S: { factor: 1000, key: 'second' },
  M: { factor: 60000, key: 'point' },
  H: { factor: 3600000, key: 'hour_2' },
  D: { factor: 86400000, key: 'average_sample_day' },
})

export const isAverageSampleDelayValid = (milliseconds) =>
  Number.isFinite(milliseconds) && milliseconds >= 1000 && milliseconds <= 366 * 86400000

export const convertAverageSampleValue = (value, fromUnit, toUnit) => {
  if (String(value).trim() === '') return ''
  const converted = Number(value) * AVERAGE_SAMPLE_UNITS[fromUnit].factor / AVERAGE_SAMPLE_UNITS[toUnit].factor
  if (!Number.isFinite(converted)) return String(value)
  return String(Math.max(0.01, Math.round((converted + Number.EPSILON) * 100) / 100))
}

export const useAlertAverageSampling = () => {
  const valueKey = 'alert_average_sample_value'
  const unitKey = 'alert_average_sample_unit'
  const savedValue = localStorage.getItem(valueKey)
  const savedUnit = localStorage.getItem(unitKey)
  const value = ref(savedValue === null ? '5' : savedValue)
  const unit = ref(savedUnit === null ? 'M' : savedUnit)
  const unitMeta = computed(() => AVERAGE_SAMPLE_UNITS[unit.value])
  const milliseconds = computed(() => Number(value.value) * unitMeta.value.factor)
  const valid = computed(() => String(value.value).trim() !== '' && isAverageSampleDelayValid(milliseconds.value))
  watch(value, next => scheduleDeferredStorageWrite(valueKey, String(next)), { flush: 'sync' })
  watch(unit, next => scheduleDeferredStorageWrite(unitKey, next), { flush: 'sync' })
  const cycle = () => {
    const units = Object.keys(AVERAGE_SAMPLE_UNITS)
    const nextUnit = units[(units.indexOf(unit.value) + 1) % units.length]
    const nextValue = convertAverageSampleValue(value.value, unit.value, nextUnit)
    unit.value = nextUnit
    value.value = nextValue
  }
  const setMilliseconds = (next) => {
    value.value = String(Number(next) / unitMeta.value.factor)
  }
  return { value, unit, unitMeta, milliseconds, valid, cycle, setMilliseconds }
}
