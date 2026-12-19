import { onMounted, watch } from 'vue'
import { DEFAULT_ALERT_AUDIO_FILE } from '@/constants/app/alertAudioFiles'
import { getPolymarketIdentifierMode } from '@/components/predictionMarkets/polymarketLinkUtils'
import { normalizePredictionMarketMarketInput } from '@/components/strategies/predictionMarket/pmShared'
import { formatPlainNumberText } from '@/utils/plainNumberText'
import {
  ALERT_COMPOSITE_MODES,
  ALERT_VOLATILITY_MODES,
} from '@/components/strategies/alert/alertOptions'

const applyPriceVolatilityPreset = (dependencies, unit, threshold) => {
  if (!['USD', 'PERCENT'].includes(unit)) return
  dependencies.priceVolatilityUnit.value = unit
  if (threshold == null || threshold === '') return
  const displayValue = unit === 'USD' ? threshold : Number((Number(threshold) * 100).toPrecision(15))
  dependencies.triggerValue.value = formatPlainNumberText(displayValue)
}

export function watchAlertEmbeddedPreset(dependencies) {
  const applyThreshold = (preset) => {
    if (dependencies.props.mode !== 'EMBEDDED' || !preset) return
    if (preset.alertMode === 'VOLATILITY_SINGLE') {
      dependencies.alertMode.value = preset.alertMode
      applyPriceVolatilityPreset(dependencies, preset.priceVolatilityUnit, preset.triggerPrice)
    }
    if (preset.triggerCondition) {
      dependencies.alertApplyTriggerConditionRule(dependencies.alertMode.value, preset.triggerCondition)
    }
  }
  onMounted(() => applyThreshold(dependencies.props.presetParams))

  watch(
    () => dependencies.props.presetParams,
    (newVal) => {
      if (dependencies.props.mode === 'EMBEDDED' && newVal) {
        if (['PROCESS_STATE', 'POSITION_QUANTITY', 'WEBHOOK'].includes(newVal.alertMode)) dependencies.alertMode.value = newVal.alertMode
        if (['AVERAGE', 'PM_AVERAGE'].includes(newVal.alertMode)) {
          dependencies.alertMode.value = 'AVERAGE'
          if (newVal.averageEvaluationMode)
            dependencies.averageEvaluationMode.value = newVal.averageEvaluationMode
          if (newVal.averageSampleUnit)
            dependencies.averageSampleUnit.value = newVal.averageSampleUnit
          if (newVal.averageWindowSeconds != null) {
            const seconds = Number(newVal.averageWindowSeconds)
            dependencies.averageWindowParts.value = {
              days: String(Math.floor(seconds / 86400)),
              hours: String(Math.floor((seconds % 86400) / 3600)),
              minutes: String((seconds % 3600) / 60),
            }
          }
          if (newVal.queryDelayMs != null) dependencies.setAverageSampleDelayMs(newVal.queryDelayMs)
        }
        // 1. 读取价格 (原有逻辑)
        if (newVal.price) dependencies.triggerValue.value = newVal.price
        if (newVal.triggerPrice) dependencies.triggerValue.value = newVal.triggerPrice
        applyThreshold(newVal)

        // 2. 读取 CPM 强制默认值 (修复逻辑)
        if (newVal.expiry) dependencies.expiry.value = newVal.expiry
        dependencies.expiryTimeISO.value = newVal.expiryTimeISO || ''
        if (newVal.triggerFreq !== undefined) dependencies.triggerFreq.value = newVal.triggerFreq
        if (newVal.isOnce !== undefined)
          dependencies.isOnce.value = newVal.isOnce === true || String(newVal.isOnce) === 'true'
        if (newVal.enableAudio !== undefined)
          dependencies.enableAudio.value = newVal.enableAudio === true
        if (newVal.enableNotify !== undefined)
          dependencies.enableNotify.value = newVal.enableNotify === true
        if (newVal.marketType) dependencies.marketType.value = newVal.marketType
      }
    },
    { immediate: true, deep: true },
  )

  //  强制锁定字段的默认值同步
  watch(
    () => dependencies.props.lockedFields,
    (newLocks) => {
      if (newLocks && newLocks.includes('isOnce')) {
        dependencies.isOnce.value = true
      }
      if (newLocks && newLocks.includes('triggerFreq')) {
        dependencies.triggerFreq.value = dependencies.alertTriggerCooldownLocked.value ? 1 : 0
      }
    },
    { immediate: true },
  )
}

export function watchAlertCopiedPreset(dependencies) {
  watch(
    () => dependencies.props.presetData,
    async (rawNewData) => {
      if (!rawNewData) return
      try {
        let newData = rawNewData
        if (rawNewData.args && typeof rawNewData.args === 'object') {
          newData = { ...rawNewData, ...rawNewData.args }
        } else if (rawNewData.params && typeof rawNewData.params === 'object') {
          newData = { ...rawNewData, ...rawNewData.params }
        }
        const nextAlertMode = dependencies.alertNormalizeMode(
          newData.pmAlertMode || newData.pm_alert_mode || newData.alertMode || newData.alert_mode,
          'SINGLE',
        )
        const nextMarketType = newData.marketType || newData.market_type || 'FUTURES'
        dependencies.alertSkipNextModeStorageApply = true
        dependencies.alertMode.value = nextAlertMode
        if (newData.rsiTimeframe) dependencies.rsiTimeframe.value = newData.rsiTimeframe
        if (newData.volumeTimeframe) dependencies.volumeTimeframe.value = newData.volumeTimeframe
        dependencies.alertApplyMarketTypeRule(nextAlertMode, nextMarketType)
        dependencies.alertApplyPriceTypeRule(
          nextAlertMode,
          newData.priceType || newData.price_type || 'LAST',
        )
        dependencies.alertApplyVolumeUnitRule(
          nextAlertMode,
          newData.volumeUnit || newData.volume_unit,
        )
        dependencies.alertApplyVolumeQuoteCompactUnitRule(nextAlertMode)
        dependencies.alertApplyTriggerCountRule(nextAlertMode, newData.isOnce ?? newData.is_once)
        dependencies.alertApplyTriggerCooldownRule(
          nextAlertMode,
          newData.triggerFreq ?? newData.trigger_freq ?? 15,
        )
        dependencies.alertApplyTriggerThresholdRule(
          nextAlertMode,
          newData.triggerPrice || newData.trigger_price || '',
        )
        if (newData.averageEvaluationMode)
          dependencies.averageEvaluationMode.value = newData.averageEvaluationMode
        dependencies.alertApplyTriggerConditionRule(
          nextAlertMode,
          newData.triggerCondition || newData.trigger_condition,
        )
        const presetVolatilityDirection =
          newData.volatilityDirection || newData.volatility_direction
        if (presetVolatilityDirection) {
          const normalizedVolatilityDirection = String(presetVolatilityDirection || '')
            .trim()
            .toUpperCase()
          if (['UP', 'DOWN', 'ANY'].includes(normalizedVolatilityDirection)) {
            dependencies.volatilityDirection.value = normalizedVolatilityDirection
          }
        }

        // 回显波动时间
        if ((newData.pmAlertMode || newData.pm_alert_mode || newData.alertMode) === 'PM_AVERAGE') {
          dependencies.alertMode.value = 'AVERAGE'
          dependencies.marketType.value = 'PM'
        }
        if (newData.averageSampleUnit)
          dependencies.averageSampleUnit.value = newData.averageSampleUnit
        if (newData.averageWindowSeconds != null) {
          const seconds = Number(newData.averageWindowSeconds)
          dependencies.averageWindowParts.value = {
            days: String(Math.floor(seconds / 86400)),
            hours: String(Math.floor((seconds % 86400) / 3600)),
            minutes: String((seconds % 3600) / 60),
          }
        }
        const presetVolatilityTimeWindow =
          newData.volatilityTimeWindow || newData.volatility_time_window
        if (presetVolatilityTimeWindow) {
          dependencies.alertSetVolatilityWindowDisplay(presetVolatilityTimeWindow, {
            mode: nextAlertMode,
            timeframe: newData.volumeTimeframe || dependencies.volumeTimeframe.value,
          })
        }

        if (newData.queryDelayMs !== undefined || newData.query_delay_ms !== undefined) {
          dependencies.alertApplyDelayRule(
            nextAlertMode,
            newData.queryDelayMs || newData.query_delay_ms,
          )
        } else if (
          newData.fetchDelaySeconds !== undefined ||
          newData.fetch_delay_seconds !== undefined
        ) {
          dependencies.alertApplyDelayRule(
            nextAlertMode,
            newData.fetchDelaySeconds || newData.fetch_delay_seconds,
          )
        } else if (newData.calcDelayMs !== undefined || newData.calc_delay_ms !== undefined) {
          dependencies.alertApplyDelayRule(
            nextAlertMode,
            newData.calcDelayMs || newData.calc_delay_ms,
          )
        }
        dependencies.alertApplyExpiryRule(nextAlertMode, newData.expiry)
        dependencies.expiryTimeISO.value = newData.expiryTimeISO || ''
        dependencies.alertApplyNotificationPreferenceRule(nextAlertMode, {
          enableAudio: dependencies.alertNormalizeBooleanValue(newData.enableAudio, true),
          enableNotify: dependencies.alertNormalizeBooleanValue(newData.enableNotify, false),
          selectedAudio: newData.audioFile || DEFAULT_ALERT_AUDIO_FILE,
        })

        const presetTriggerPrice = newData.triggerPrice || newData.trigger_price
        if (nextAlertMode === 'VOLATILITY_SINGLE') {
          applyPriceVolatilityPreset(dependencies, newData.priceVolatilityUnit, presetTriggerPrice)
        } else if (ALERT_VOLATILITY_MODES.has(dependencies.alertMode.value) && presetTriggerPrice) {
          dependencies.triggerValue.value = (parseFloat(presetTriggerPrice) * 100)
            .toFixed(2)
            .replace(/\.00$/, '')
        }

        // 回显倒计时
        if (nextAlertMode === 'TIMER' && newData.timerInterval) {
          const totalSec = parseInt(newData.timerInterval)
          const h = Math.floor(totalSec / 3600)
          const m = Math.floor((totalSec % 3600) / 60)
          const s = totalSec % 60
          dependencies.timerHours.value = h > 0 ? h : ''
          dependencies.timerMinutes.value = m > 0 ? m : ''
          dependencies.timerSeconds.value = s > 0 ? s : ''

          const presetDelayHours = Number.parseFloat(newData.delayHours ?? newData.delay_hours ?? 0)
          if (Number.isFinite(presetDelayHours) && presetDelayHours > 0) {
            dependencies.timerDelayHour.value = Math.floor(presetDelayHours)
            dependencies.timerDelayMinute.value = Math.round(
              (presetDelayHours - Math.floor(presetDelayHours)) * 60,
            )
          } else {
            dependencies.timerDelayHour.value = 0
            dependencies.timerDelayMinute.value = 0
          }
          dependencies.timerInitialTrigger.value = dependencies.alertNormalizeBooleanValue(
            newData.timerInitialTrigger ?? newData.timer_initial_trigger,
            false,
          )
        }

        const sym = typeof newData.symbol === 'string' ? newData.symbol : ''
        const presetQuote = String(
          newData.quote_currency ||
            newData.quoteCurrency ||
            (sym.includes('/') ? sym.split('/')[1] : '') ||
            '',
        )
          .trim()
          .toUpperCase()
        if (presetQuote) {
          dependencies.quoteCurrency.value = presetQuote
        }

        if (dependencies.alertIsPredictionMarketMode.value) {
          const copiedTokenId = dependencies.alertResolveCopiedPmTokenId(newData)
          const nextPmEventIdentifier = String(
            copiedTokenId || newData.eventIdentifier || newData.event_identifier || '',
          ).trim()
          dependencies.pmEventIdentifier.value = nextPmEventIdentifier
          const nextPmIdentifierMode = dependencies.alertNormalizePmIdentifierMode(
            copiedTokenId
              ? 'TOKEN_ID'
              : newData.identifierMode ||
                  newData.identifier_mode ||
                  getPolymarketIdentifierMode(nextPmEventIdentifier) ||
                  (normalizePredictionMarketMarketInput(nextPmEventIdentifier) ===
                    nextPmEventIdentifier && /^\d+$/.test(nextPmEventIdentifier)
                    ? 'RAW_ASSET_ID'
                    : '') ||
                  dependencies.pmIdentifierMode.value,
          )
          dependencies.pmIdentifierMode.value = nextPmIdentifierMode
          dependencies.pmOutcomeSide.value =
            String(
              nextPmIdentifierMode === 'TOKEN_ID'
                ? ''
                : newData.outcomeSide || newData.outcome_side || 'YES',
            )
              .trim()
              .toUpperCase() === 'NO'
              ? 'NO'
              : nextPmIdentifierMode === 'TOKEN_ID'
                ? ''
                : 'YES'
          if (dependencies.pmIdentifierMode.value === 'URL') {
            dependencies.alertLastPmUrlOutcomeSide.value = dependencies.pmOutcomeSide.value || 'YES'
          }
          dependencies.alertPriceType.value =
            String(
              newData.pmPriceType ||
                newData.pm_price_type ||
                newData.priceType ||
                newData.price_type ||
                'LAST',
            )
              .trim()
              .toUpperCase() || 'LAST'
          dependencies.alertNormalizeCurrentPriceType()
          dependencies.symbol.value = ''
          dependencies.alertResetPmResolvedSelectionState()
          dependencies.alertResetCompositeFormulaState()
          dependencies.alertResetVolatilityFormulaState()
        } else if (dependencies.alertMode.value === dependencies.SOCIAL_MEDIA_ALERT_MODE) {
          dependencies.socialMediaPlatform.value = String(
            newData.socialMediaPlatform || newData.social_media_platform || '',
          )
            .trim()
            .toUpperCase()
          dependencies.telegramMonitorTaskId.value = String(
            newData.telegramMonitorTaskId || newData.telegram_monitor_task_id || '',
          ).trim()
          dependencies.twitterMonitorTaskId.value = String(
            newData.twitterMonitorTaskId || newData.twitter_monitor_task_id || '',
          ).trim()
          dependencies.discordMonitorTaskId.value = String(
            newData.discordMonitorTaskId || newData.discord_monitor_task_id || '',
          ).trim()
          dependencies.symbol.value = ''
          dependencies.pmEventIdentifier.value = ''
          dependencies.alertResetPmResolvedSelectionState()
          dependencies.alertResetCompositeFormulaState()
          dependencies.alertResetVolatilityFormulaState()
          void dependencies.ensureSocialMediaAlertResources()
        } else if (
          [
            'SINGLE',
            'AVERAGE',
            'FUNDING',
            'RSI',
            'VOLUME',
            'VOLUME_VOLATILITY_SINGLE',
            'VOLATILITY_SINGLE',
          ].includes(dependencies.alertMode.value)
        ) {
          dependencies.symbol.value = sym ? sym.split('/')[0] : ''
          dependencies.pmEventIdentifier.value = ''
          dependencies.alertResetCompositeFormulaState()
          dependencies.alertResetVolatilityFormulaState()
        } else if (ALERT_COMPOSITE_MODES.has(dependencies.alertMode.value)) {
          dependencies.symbol.value = ''
          dependencies.pmEventIdentifier.value = ''
          dependencies.alertResetVolatilityFormulaState()
          dependencies.alertRestoreCompositeFormulaInputFromPresetData(
            newData,
            dependencies.alertMode.value,
          )
        } else if (dependencies.alertMode.value === 'VOLATILITY_FORMULA') {
          dependencies.pmEventIdentifier.value = ''
          dependencies.alertResetCompositeFormulaState()
          dependencies.alertRestoreVolatilityFormulaInputFromPresetData(newData)
        } else {
          dependencies.pmEventIdentifier.value = ''
          dependencies.alertResetCompositeFormulaState()
          dependencies.alertResetVolatilityFormulaState()
        }
      } catch (e) {
        console.error('AlertPreset Error:', e)
      }
    },
    { immediate: true },
  )
}
