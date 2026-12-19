import { watch } from 'vue'

export function useAlertPreferenceStorage(dependencies) {
  const alertNormalizeModeStorageKey = (mode, fallback = 'SINGLE') =>
    dependencies.alertNormalizeMode(mode, fallback).trim().toLowerCase()

  const alertGetModeScopedStorageKey = (bucket, mode) =>
    `alert_${String(bucket || '')
      .trim()
      .toLowerCase()}_${alertNormalizeModeStorageKey(mode)}`

  const alertReadModeScopedStorage = (bucket, mode) => {
    if (typeof localStorage === 'undefined') return ''
    return String(localStorage.getItem(alertGetModeScopedStorageKey(bucket, mode)) || '')
  }

  const alertPersistModeScopedStorage = (bucket, mode, value, { removeIfEmpty = false } = {}) => {
    if (typeof localStorage === 'undefined') return
    const storageKey = alertGetModeScopedStorageKey(bucket, mode)
    const text = String(value ?? '')
    if (removeIfEmpty && !text.trim()) {
      dependencies.alertScheduleStorageRemoval(storageKey)
      return
    }
    dependencies.alertScheduleStorageWrite(storageKey, text)
  }

  const alertNormalizeBooleanValue = (value, fallback = false) => {
    if (value === undefined || value === null || value === '') return fallback
    if (typeof value === 'boolean') return value
    const normalized = String(value).trim().toLowerCase()
    if (normalized === 'true') return true
    if (normalized === 'false') return false
    return fallback
  }
  return {
    alertNormalizeModeStorageKey,
    alertGetModeScopedStorageKey,
    alertReadModeScopedStorage,
    alertPersistModeScopedStorage,
    alertNormalizeBooleanValue,
  }
}

export function watchAlertPreferences(dependencies) {
  watch(dependencies.triggerFreq, (val) => {
    dependencies.alertPersistTriggerFreq(dependencies.alertMode.value, val)
  })

  watch(dependencies.triggerCondition, (val) => {
    dependencies.alertPersistTriggerCondition(dependencies.alertMode.value, val)
  })

  watch(dependencies.expiry, (val) => {
    dependencies.alertPersistExpiry(dependencies.alertMode.value, val)
  })

  watch(dependencies.enableAudio, (val) => {
    dependencies.alertPersistEnableAudio(dependencies.alertMode.value, val)
  })

  watch(dependencies.enableNotify, (val) => {
    dependencies.alertPersistEnableNotify(dependencies.alertMode.value, val)
  })

  watch(dependencies.selectedAudio, (val) => {
    dependencies.alertPersistSelectedAudio(dependencies.alertMode.value, val)
  })

  watch(dependencies.queryDelayMs, (val) => {
    if (dependencies.alertDelayMode.value !== 'QUERY_MS') return
    dependencies.alertPersistDelayValue(dependencies.alertMode.value, val)
  })

  watch(dependencies.fundingFetchDelaySeconds, (val) => {
    if (dependencies.alertDelayMode.value !== 'FUNDING_FETCH_SECONDS') return
    dependencies.alertPersistDelayValue(dependencies.alertMode.value, val)
  })

  watch(dependencies.rsiFetchDelaySeconds, (val) => {
    if (dependencies.alertDelayMode.value !== 'RSI_FETCH_SECONDS') return
    dependencies.alertPersistDelayValue(dependencies.alertMode.value, val)
  })

  watch(dependencies.volumeFetchDelaySeconds, (val) => {
    if (dependencies.alertDelayMode.value !== 'VOLUME_FETCH_SECONDS') return
    dependencies.alertPersistDelayValue(dependencies.alertMode.value, val)
  })

  watch(dependencies.volumeUnit, (val, oldVal) => {
    if (!dependencies.alertIsVolumeUnitRelevant.value) return
    const previousVolumeUnit = oldVal || val
    const currentMarketType =
      dependencies.alertEffectiveMarketType.value || dependencies.marketType.value || 'FUTURES'
    dependencies.alertPersistVolumeUnit(
      dependencies.selectedExchangeId.value,
      currentMarketType,
      val,
    )
    dependencies.alertNormalizeCurrentVolumeUnit()
    if (dependencies.alertNormalizeMode(dependencies.alertMode.value, 'SINGLE') === 'VOLUME') {
      const rawThreshold = dependencies.alertNormalizeTriggerThresholdForStorage(
        dependencies.triggerValue.value,
        {
          mode: dependencies.alertMode.value,
          currentVolumeUnit: previousVolumeUnit,
          compactUnit: dependencies.volumeQuoteCompactUnit.value,
        },
      )
      if (
        dependencies.alertNormalizeVolumeUnit(dependencies.volumeUnit.value, 'BASE') === 'QUOTE' &&
        rawThreshold
      ) {
        dependencies.volumeQuoteCompactUnit.value = dependencies.alertResolveVolumeQuoteCompactUnit(
          dependencies.alertReadStoredVolumeQuoteCompactUnit(dependencies.alertMode.value),
        )
        dependencies.alertPersistVolumeQuoteCompactUnit(
          dependencies.alertMode.value,
          dependencies.volumeQuoteCompactUnit.value,
        )
      }
      dependencies.triggerValue.value = dependencies.alertFormatTriggerThresholdForDisplay(
        rawThreshold,
        {
          mode: dependencies.alertMode.value,
          currentVolumeUnit: dependencies.volumeUnit.value,
          compactUnit: dependencies.volumeQuoteCompactUnit.value,
        },
      )
    }
    if (dependencies.alertCanStartAutoPoll()) {
      dependencies.alertManualRefresh()
    }
  })

  watch(dependencies.compositeCalcDelayMs, (val) => {
    if (dependencies.alertDelayMode.value !== 'CALC_MS') return
    dependencies.alertPersistDelayValue(dependencies.alertMode.value, val)
  })
}
