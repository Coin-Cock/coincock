import { tGlobal } from '@/i18n'
import { computed } from 'vue'
import {
  scheduleDeferredStorageRemoval,
  scheduleDeferredStorageWrite,
} from '@/utils/deferredStorage'
import {
  cycleAlertVolumeCompactUnit,
  normalizeAlertVolumeCompactUnit,
} from '@/components/strategies/shared/alertVolumeCompact'
import { ALERT_VOLUME_UNIT_LABEL_KEY_MAP } from '@/components/strategies/alert/alertOptions'
import {
  getAlertVolumeUnitStorageKey,
  getAvailableAlertVolumeUnits,
  getLockedAlertVolumeUnit,
  normalizeAlertVolumeUnit,
} from '@/components/strategies/alert/alertMarketRules'

export function useVolumeAlertUnits(dependencies) {
  const alertNormalizeVolumeUnit = normalizeAlertVolumeUnit
  const alertGetAvailableVolumeUnits = getAvailableAlertVolumeUnits
  const alertGetLockedVolumeUnit = getLockedAlertVolumeUnit

  const alertVolumeUnitRelevantModes = new Set(['VOLUME', 'VOLUME_VOLATILITY_SINGLE'])
  const alertIsVolumeUnitRelevant = computed(() =>
    alertVolumeUnitRelevantModes.has(dependencies.alertMode.value),
  )
  const alertAvailableVolumeUnits = computed(() =>
    alertGetAvailableVolumeUnits(
      dependencies.selectedExchangeId.value,
      dependencies.alertEffectiveMarketType.value || dependencies.marketType.value || 'FUTURES',
    ),
  )
  const alertLockedVolumeUnit = computed(() =>
    alertGetLockedVolumeUnit(
      dependencies.selectedExchangeId.value,
      dependencies.alertEffectiveMarketType.value || dependencies.marketType.value || 'FUTURES',
    ),
  )
  const alertVolumeUnitLocked = computed(() => !!alertLockedVolumeUnit.value)
  const alertVolumeUnitSelectorOptions = computed(() => {
    const baseText = String(dependencies.symbol.value || '')
      .trim()
      .toUpperCase()
    const hasSymbol = !!baseText
    const quoteText = String(dependencies.quoteCurrency.value || '')
      .trim()
      .toUpperCase()

    return alertAvailableVolumeUnits.value.map((value) => {
      if (value === 'BASE') {
        return { value, label: hasSymbol ? baseText : 'base' }
      }
      if (value === 'QUOTE') {
        return { value, label: hasSymbol && quoteText ? quoteText : 'quote' }
      }
      return { value, label: 'cont.' }
    })
  })
  const alertVolumeUnitLabel = computed(() =>
    tGlobal(
      ALERT_VOLUME_UNIT_LABEL_KEY_MAP[
        alertNormalizeVolumeUnit(
          dependencies.volumeUnit.value,
          alertAvailableVolumeUnits.value[0] || 'BASE',
        )
      ] || ALERT_VOLUME_UNIT_LABEL_KEY_MAP.BASE,
    ),
  )

  const alertIsVolumeQuoteCompactMode = (
    mode = dependencies.alertMode.value,
    currentVolumeUnit = dependencies.volumeUnit.value,
  ) =>
    dependencies.alertNormalizeMode(mode, 'SINGLE') === 'VOLUME' &&
    alertNormalizeVolumeUnit(currentVolumeUnit, 'BASE') === 'QUOTE'

  const alertResolveVolumeQuoteCompactUnit = (preferredValue = undefined) => {
    const fallback = 'M'
    return normalizeAlertVolumeCompactUnit(
      preferredValue === undefined || preferredValue === null || preferredValue === ''
        ? fallback
        : preferredValue,
      fallback,
    )
  }

  const alertReadStoredVolumeQuoteCompactUnit = (mode) => {
    if (dependencies.alertNormalizeMode(mode, 'SINGLE') !== 'VOLUME') return 'M'
    return String(dependencies.alertReadModeScopedStorage('volume_quote_compact_unit', mode) || '')
      .trim()
      .toUpperCase()
  }

  const alertPersistVolumeQuoteCompactUnit = (mode, value) => {
    if (dependencies.alertNormalizeMode(mode, 'SINGLE') !== 'VOLUME') return
    dependencies.alertPersistModeScopedStorage(
      'volume_quote_compact_unit',
      mode,
      normalizeAlertVolumeCompactUnit(value, 'K'),
    )
  }

  const alertApplyVolumeQuoteCompactUnitRule = (mode, preferredValue = undefined) => {
    if (dependencies.alertNormalizeMode(mode, 'SINGLE') !== 'VOLUME') {
      dependencies.volumeQuoteCompactUnit.value = 'M'
      return
    }
    const storedValue =
      preferredValue !== undefined ? preferredValue : alertReadStoredVolumeQuoteCompactUnit(mode)
    dependencies.volumeQuoteCompactUnit.value = alertResolveVolumeQuoteCompactUnit(storedValue)
  }
  return {
    alertNormalizeVolumeUnit,
    alertGetAvailableVolumeUnits,
    alertGetLockedVolumeUnit,
    alertVolumeUnitRelevantModes,
    alertIsVolumeUnitRelevant,
    alertAvailableVolumeUnits,
    alertLockedVolumeUnit,
    alertVolumeUnitLocked,
    alertVolumeUnitSelectorOptions,
    alertVolumeUnitLabel,
    alertIsVolumeQuoteCompactMode,
    alertResolveVolumeQuoteCompactUnit,
    alertReadStoredVolumeQuoteCompactUnit,
    alertPersistVolumeQuoteCompactUnit,
    alertApplyVolumeQuoteCompactUnitRule,
  }
}

export function useVolumeAlertUnitPreferences(dependencies) {
  const alertGetVolumeUnitStorageKey = getAlertVolumeUnitStorageKey

  const alertScheduleStorageWrite = (key, value) => {
    scheduleDeferredStorageWrite(key, value)
  }

  const alertScheduleStorageRemoval = (key) => {
    scheduleDeferredStorageRemoval(key)
  }

  const alertReadStoredVolumeUnit = (exchangeId, currentMarketType) => {
    if (typeof localStorage === 'undefined') return ''
    return String(
      localStorage.getItem(alertGetVolumeUnitStorageKey(exchangeId, currentMarketType)) || '',
    )
  }

  const alertPersistVolumeUnit = (exchangeId, currentMarketType, value) => {
    if (typeof localStorage === 'undefined') return
    alertScheduleStorageWrite(
      alertGetVolumeUnitStorageKey(exchangeId, currentMarketType),
      dependencies.alertNormalizeVolumeUnit(value, 'BASE'),
    )
  }

  const alertNormalizeCurrentVolumeUnit = () => {
    if (!dependencies.alertIsVolumeUnitRelevant.value) {
      dependencies.volumeUnit.value = 'BASE'
      return
    }
    if (dependencies.alertLockedVolumeUnit.value) {
      dependencies.volumeUnit.value = dependencies.alertLockedVolumeUnit.value
      return
    }
    const available = dependencies.alertAvailableVolumeUnits.value
    const fallback = available[0] || 'BASE'
    const normalized = dependencies.alertNormalizeVolumeUnit(
      dependencies.volumeUnit.value,
      fallback,
    )
    dependencies.volumeUnit.value = available.includes(normalized) ? normalized : fallback
  }

  const alertApplyVolumeUnitRule = (mode, preferredValue = undefined) => {
    if (
      !dependencies.alertVolumeUnitRelevantModes.has(
        dependencies.alertNormalizeMode(mode, 'SINGLE'),
      )
    )
      return
    const currentMarketType =
      dependencies.alertEffectiveMarketType.value || dependencies.marketType.value || 'FUTURES'
    const exchangeId = dependencies.selectedExchangeId.value
    const locked = dependencies.alertGetLockedVolumeUnit(exchangeId, currentMarketType)
    if (locked) {
      dependencies.volumeUnit.value = locked
      return
    }
    const available = dependencies.alertGetAvailableVolumeUnits(exchangeId, currentMarketType)
    const fallback = available[0] || 'BASE'
    const nextValue =
      preferredValue !== undefined
        ? dependencies.alertNormalizeVolumeUnit(preferredValue, fallback)
        : dependencies.alertNormalizeVolumeUnit(
            alertReadStoredVolumeUnit(exchangeId, currentMarketType),
            fallback,
          )
    dependencies.volumeUnit.value = available.includes(nextValue) ? nextValue : fallback
  }
  return {
    alertGetVolumeUnitStorageKey,
    alertScheduleStorageWrite,
    alertScheduleStorageRemoval,
    alertReadStoredVolumeUnit,
    alertPersistVolumeUnit,
    alertNormalizeCurrentVolumeUnit,
    alertApplyVolumeUnitRule,
  }
}

export function useVolumeThresholdUnitToggle(dependencies) {
  const alertCycleVolumeQuoteCompactThresholdUnit = () => {
    if (
      !dependencies.alertShowVolumeQuoteThresholdCompact.value ||
      dependencies.isLocked('triggerPrice')
    )
      return
    const rawThreshold = dependencies.alertNormalizeTriggerThresholdForStorage(
      dependencies.triggerValue.value,
      {
        mode: dependencies.alertMode.value,
        currentVolumeUnit: 'QUOTE',
        compactUnit: dependencies.volumeQuoteCompactUnit.value,
      },
    )
    const nextCompactUnit = cycleAlertVolumeCompactUnit(dependencies.volumeQuoteCompactUnit.value)
    dependencies.volumeQuoteCompactUnit.value = nextCompactUnit
    dependencies.alertPersistVolumeQuoteCompactUnit(dependencies.alertMode.value, nextCompactUnit)
    dependencies.triggerValue.value = dependencies.alertFormatTriggerThresholdForDisplay(
      rawThreshold,
      {
        mode: dependencies.alertMode.value,
        currentVolumeUnit: 'QUOTE',
        compactUnit: nextCompactUnit,
      },
    )
  }
  return { alertCycleVolumeQuoteCompactThresholdUnit }
}
