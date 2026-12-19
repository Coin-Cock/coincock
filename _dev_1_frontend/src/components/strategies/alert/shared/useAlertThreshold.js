import { computed } from 'vue'
import { getAlertCrossingText } from './alertConditions'
import {
  expandAlertCompactVolumeValue,
  formatAlertCompactVolumeNumberOnly,
} from '@/components/strategies/shared/alertVolumeCompact'
import {
  ALERT_PM_PRICE_SCALE,
  ALERT_VOLATILITY_MODES,
} from '@/components/strategies/alert/alertOptions'

export function useAlertThresholdFormat(dependencies) {
  const alertFormatTriggerThresholdForDisplay = (
    rawValue,
    {
      mode = dependencies.alertMode.value,
      currentVolumeUnit = dependencies.volumeUnit.value,
      compactUnit = dependencies.volumeQuoteCompactUnit.value,
    } = {},
  ) => {
    const text = String(rawValue ?? '').trim()
    if (!text) return ''
    if (dependencies.alertIsPredictionMarketPriceMode.value) {
      const parsed = Number(text)
      if (!Number.isFinite(parsed) || parsed <= 0) return ''
      return (parsed * ALERT_PM_PRICE_SCALE)
        .toPrecision(6)
        .replace(/\.?0+$/, '')
        .replace(/\.$/, '')
    }
    if (!dependencies.alertIsVolumeQuoteCompactMode(mode, currentVolumeUnit)) return text
    return formatAlertCompactVolumeNumberOnly(text, compactUnit, {
      fractionDigits: 3,
      fallback: text,
    })
  }

  const alertNormalizeTriggerThresholdForStorage = (
    displayValue,
    {
      mode = dependencies.alertMode.value,
      currentVolumeUnit = dependencies.volumeUnit.value,
      compactUnit = dependencies.volumeQuoteCompactUnit.value,
    } = {},
  ) => {
    const text = String(displayValue ?? '').trim()
    if (!text) return ''
    if (dependencies.alertIsPredictionMarketPriceMode.value) {
      const parsed = Number(text)
      if (!Number.isFinite(parsed) || parsed <= 0 || parsed >= ALERT_PM_PRICE_SCALE) return ''
      return String(parsed / ALERT_PM_PRICE_SCALE)
    }
    if (!dependencies.alertIsVolumeQuoteCompactMode(mode, currentVolumeUnit)) return text
    const expandedValue = expandAlertCompactVolumeValue(text, compactUnit)
    return Number.isFinite(expandedValue) ? String(expandedValue) : text
  }

  const alertShowVolumeQuoteThresholdCompact = computed(() =>
    dependencies.alertIsVolumeQuoteCompactMode(
      dependencies.alertMode.value,
      dependencies.volumeUnit.value,
    ),
  )
  return {
    alertFormatTriggerThresholdForDisplay,
    alertNormalizeTriggerThresholdForStorage,
    alertShowVolumeQuoteThresholdCompact,
  }
}

export function useAlertThresholdPreferences(dependencies) {
  const ALERT_TRIGGER_THRESHOLD_STORAGE_MODES = new Set([
    'RELATIVE_STRENGTH',
    'SINGLE',
    'AVERAGE',
    'PM_PRICE',
    'FUNDING',
    'RSI',
    'VOLUME',
    'VOLUME_VOLATILITY_SINGLE',
    'VOLATILITY_SINGLE',
    'VOLATILITY_FORMULA',
    'PM_VOLATILITY',
    'COMPOSITE_ARITHMETIC',
  ])

  const alertGetTriggerThresholdStorageKey = (mode) =>
    `alert_trigger_threshold_${dependencies.alertNormalizeModeStorageKey(mode)}`

  const alertUsesTriggerThresholdStorage = (mode) =>
    ALERT_TRIGGER_THRESHOLD_STORAGE_MODES.has(dependencies.alertNormalizeMode(mode, 'SINGLE'))

  const alertReadStoredTriggerThreshold = (mode) => {
    if (typeof localStorage === 'undefined') return ''
    if (!alertUsesTriggerThresholdStorage(mode)) return ''
    return String(localStorage.getItem(alertGetTriggerThresholdStorageKey(mode)) || '')
  }

  const alertPersistTriggerThreshold = (mode, value) => {
    if (typeof localStorage === 'undefined') return
    if (!alertUsesTriggerThresholdStorage(mode)) return
    const text = dependencies.alertNormalizeTriggerThresholdForStorage(value, { mode })
    const storageKey = alertGetTriggerThresholdStorageKey(mode)
    if (!text) {
      dependencies.alertScheduleStorageRemoval(storageKey)
      return
    }
    dependencies.alertScheduleStorageWrite(storageKey, text)
  }

  const alertApplyTriggerThresholdRule = (mode, preferredValue = undefined) => {
    const normalizedMode = dependencies.alertNormalizeMode(mode, 'SINGLE')
    if (!alertUsesTriggerThresholdStorage(normalizedMode)) {
      dependencies.triggerValue.value = ''
      return
    }

    if (preferredValue !== undefined) {
      dependencies.triggerValue.value = dependencies.alertFormatTriggerThresholdForDisplay(
        preferredValue,
        { mode: normalizedMode },
      )
      return
    }

    dependencies.triggerValue.value = dependencies.alertFormatTriggerThresholdForDisplay(
      alertReadStoredTriggerThreshold(normalizedMode),
      { mode: normalizedMode },
    )
  }
  return {
    ALERT_TRIGGER_THRESHOLD_STORAGE_MODES,
    alertGetTriggerThresholdStorageKey,
    alertUsesTriggerThresholdStorage,
    alertReadStoredTriggerThreshold,
    alertPersistTriggerThreshold,
    alertApplyTriggerThresholdRule,
  }
}

export function useAlertThresholdInput(dependencies) {
  const conditionLabel = computed(() => {
    const condition = dependencies.triggerCondition.value
    return { '>=': '≥', '<=': '≤' }[condition] || getAlertCrossingText(condition)
  })

  const alertTriggerAllowNegative = computed(() =>
    ['FUNDING'].includes(dependencies.alertMode.value),
  )

  const alertHandleTriggerInput = (event) => {
    const target = event?.target
    if (!target) return
    let next = String(target.value ?? '')
    // 仅允许数字/小数点/负号；负号是否允许由监控对象决定，小数点仅保留一个。
    next = next.replace(/[^\d.-]/g, '')
    if (alertTriggerAllowNegative.value) {
      const hasLeadingMinus = next.startsWith('-')
      next = (hasLeadingMinus ? '-' : '') + next.replace(/-/g, '')
    } else {
      next = next.replace(/-/g, '')
    }
    const dotIdx = next.indexOf('.')
    if (dotIdx !== -1) {
      next = next.slice(0, dotIdx + 1) + next.slice(dotIdx + 1).replace(/\./g, '')
    }
    if (next !== target.value) {
      target.value = next
    }
    if (dependencies.alertIsPredictionMarketPriceMode.value) {
      const numericValue = Number(next)
      if (next === '' || next === '.' || next === '0.') {
        dependencies.triggerValue.value = next
        return
      }
      if (!Number.isFinite(numericValue)) {
        dependencies.triggerValue.value = ''
        return
      }
      if (numericValue >= ALERT_PM_PRICE_SCALE) {
        dependencies.triggerValue.value = '99'
        target.value = '99'
        return
      }
      dependencies.triggerValue.value = next
      return
    }
    dependencies.triggerValue.value = next
  }
  return { conditionLabel, alertTriggerAllowNegative, alertHandleTriggerInput }
}

export function useAlertThresholdBlur(dependencies) {
  const alertOnVolatilityRatioBlur = () => {
    if (ALERT_VOLATILITY_MODES.has(dependencies.alertMode.value)) {
      const val = parseFloat(dependencies.triggerValue.value)
      // 如果是无效值（<=0 或 NaN），清空
      if (isNaN(val) || val <= 0) {
        dependencies.triggerValue.value = ''
        return
      }
      const usesPriceDistance = dependencies.alertMode.value === 'VOLATILITY_SINGLE' &&
        dependencies.priceVolatilityUnit.value === 'USD'
      if (val < 0.001 && !usesPriceDistance) {
        dependencies.triggerValue.value = '0.001'
      }
    }
  }

  const alertOnPmPriceBlur = () => {
    if (!dependencies.alertIsPredictionMarketPriceMode.value) return
    const val = parseFloat(dependencies.triggerValue.value)
    if (isNaN(val)) {
      dependencies.triggerValue.value = ''
      return
    }
    if (val >= ALERT_PM_PRICE_SCALE) {
      dependencies.triggerValue.value = '99'
      return
    }
    if (val === 0) {
      dependencies.triggerValue.value = '1'
      return
    }
    dependencies.triggerValue.value = String(val).replace(/\.0$/, '')
  }

  const alertHandleTriggerBlur = () => {
    if (dependencies.alertIsPredictionMarketPriceMode.value) {
      alertOnPmPriceBlur()
      return
    }
    alertOnVolatilityRatioBlur()
  }

  //  辅助函数：聚焦 input 并全选内容（对 number 类型更友好）
  const alertFocusInputAtEnd = (event) => {
    const input = event.currentTarget.querySelector('input')
    if (input) {
      input.focus()
      // 对于 number 类型，使用 select() 全选内容
      // 这样用户直接输入就能替换原内容，或按 End 键移到末尾
      setTimeout(() => {
        input.select()
      }, 0)
    }
  }
  return {
    alertOnVolatilityRatioBlur,
    alertOnPmPriceBlur,
    alertHandleTriggerBlur,
    alertFocusInputAtEnd,
  }
}
