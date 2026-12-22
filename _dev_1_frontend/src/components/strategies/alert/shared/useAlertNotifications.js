import { tGlobal } from '@/i18n'
import { ALERT_AUDIO_FILES, DEFAULT_ALERT_AUDIO_FILE } from '@/constants/app/alertAudioFiles'
import { isMobile } from '@/services/api/clientPlatform'
import { requestMobileAlertPermission } from '../notifications/alertMobileDelivery'
import { useMobileLayout } from '@/composables/app/useMobileLayout'
import { readCustomSelectDefault } from '@/utils/customSelectDefault'

export function useAlertNotificationPreferences(dependencies) {
  const mobileLayout = useMobileLayout()
  const alertGetSelectedAudioDefaultStorageKey = (mode) =>
    dependencies.alertGetModeScopedStorageKey('default_audio', mode)

  const alertReadStoredSelectedAudio = (mode) => {
    const starred = mobileLayout?.compact.value
      ? readCustomSelectDefault(alertGetSelectedAudioDefaultStorageKey(mode))
      : null
    if (Object.values(ALERT_AUDIO_FILES).includes(starred)) return starred
    const cached = dependencies.alertReadModeScopedStorage('selected_audio', mode)
    if (cached && Object.values(ALERT_AUDIO_FILES).includes(cached)) return cached
    const savedDefault = dependencies.alertReadModeScopedStorage('default_audio', mode)
    if (savedDefault && Object.values(ALERT_AUDIO_FILES).includes(savedDefault)) return savedDefault
    return DEFAULT_ALERT_AUDIO_FILE
  }

  const alertPersistSelectedAudio = (mode, value) => {
    const normalized = Object.values(ALERT_AUDIO_FILES).includes(value)
      ? value
      : DEFAULT_ALERT_AUDIO_FILE
    dependencies.alertPersistModeScopedStorage('selected_audio', mode, normalized)
  }

  const alertGetExpiryDefaultStorageKey = (mode) =>
    dependencies.alertGetModeScopedStorageKey('default_expiry', mode)

  const alertNormalizeExpiryValue = (rawValue, fallback = 'FOREVER') => {
    const normalized = String(rawValue || '')
      .trim()
      .toUpperCase()
    return ['FOREVER', '1D', '1W', '1M', 'CUSTOM'].includes(normalized) ? normalized : fallback
  }

  const alertReadStoredExpiry = (mode) => {
    const starred = mobileLayout?.compact.value
      ? readCustomSelectDefault(alertGetExpiryDefaultStorageKey(mode))
      : null
    if (starred) return alertNormalizeExpiryValue(starred, 'FOREVER')
    const cached = dependencies.alertReadModeScopedStorage('expiry', mode)
    if (cached) return alertNormalizeExpiryValue(cached, 'FOREVER')
    const savedDefault = dependencies.alertReadModeScopedStorage('default_expiry', mode)
    return alertNormalizeExpiryValue(savedDefault, 'FOREVER')
  }

  const alertPersistExpiry = (mode, value) => {
    dependencies.alertPersistModeScopedStorage(
      'expiry',
      mode,
      alertNormalizeExpiryValue(value, 'FOREVER'),
    )
  }

  const alertReadStoredEnableAudio = (mode) =>
    dependencies.alertNormalizeBooleanValue(
      dependencies.alertReadModeScopedStorage('enable_audio', mode),
      true,
    )

  const alertPersistEnableAudio = (mode, value) => {
    dependencies.alertPersistModeScopedStorage(
      'enable_audio',
      mode,
      dependencies.alertNormalizeBooleanValue(value, true),
    )
  }

  const alertReadStoredEnableNotify = (mode) =>
    dependencies.alertNormalizeBooleanValue(
      dependencies.alertReadModeScopedStorage('enable_notify', mode),
      false,
    )

  const alertPersistEnableNotify = (mode, value) => {
    dependencies.alertPersistModeScopedStorage(
      'enable_notify',
      mode,
      dependencies.alertNormalizeBooleanValue(value, false),
    )
  }
  return {
    alertGetSelectedAudioDefaultStorageKey,
    alertReadStoredSelectedAudio,
    alertPersistSelectedAudio,
    alertGetExpiryDefaultStorageKey,
    alertNormalizeExpiryValue,
    alertReadStoredExpiry,
    alertPersistExpiry,
    alertReadStoredEnableAudio,
    alertPersistEnableAudio,
    alertReadStoredEnableNotify,
    alertPersistEnableNotify,
  }
}

export function useAlertNotificationRules(dependencies) {
  const alertApplyExpiryRule = (mode, preferredValue = undefined) => {
    const normalizedMode = dependencies.alertNormalizeMode(mode, 'SINGLE')
    if (normalizedMode === 'SCHEDULED_TIME') {
      dependencies.expiry.value = 'FOREVER'
      return
    }
    dependencies.expiry.value =
      preferredValue !== undefined
        ? dependencies.alertNormalizeExpiryValue(preferredValue, 'FOREVER')
        : dependencies.alertReadStoredExpiry(normalizedMode)
  }

  const alertApplyNotificationPreferenceRule = (mode, options = {}) => {
    dependencies.enableAudio.value =
      options.enableAudio !== undefined
        ? dependencies.alertNormalizeBooleanValue(options.enableAudio, true)
        : dependencies.alertReadStoredEnableAudio(mode)
    dependencies.enableNotify.value =
      options.enableNotify !== undefined
        ? dependencies.alertNormalizeBooleanValue(options.enableNotify, false)
        : dependencies.alertReadStoredEnableNotify(mode)
    dependencies.selectedAudio.value =
      options.selectedAudio !== undefined
        ? Object.values(ALERT_AUDIO_FILES).includes(options.selectedAudio)
          ? options.selectedAudio
          : DEFAULT_ALERT_AUDIO_FILE
        : dependencies.alertReadStoredSelectedAudio(mode)
  }
  return { alertApplyExpiryRule, alertApplyNotificationPreferenceRule }
}

export function useAlertNotificationToggle(dependencies) {
  const alertToggleAudio = () => {
    if (dependencies.isLocked('enableAudio')) return
    dependencies.enableAudio.value = !dependencies.enableAudio.value
  }

  const alertToggleNotify = async () => {
    if (dependencies.isLocked('enableNotify')) return
    if (isMobile && !dependencies.enableNotify.value) {
      dependencies.enableNotify.value = await requestMobileAlertPermission()
      return
    }
    if (!dependencies.enableNotify.value) {
      if (!('Notification' in window))
        return alert(
          tGlobal(
            'strategy.strategy_alert.dialog.current_browser_not_support_desktop_notifications',
          ),
        )
      if (Notification.permission !== 'granted') {
        try {
          const permission = await Notification.requestPermission()
          if (permission !== 'granted')
            return alert(tGlobal('strategy.strategy_alert.dialog.notification_permission_denied'))
        } catch (e) {
          console.error(
            tGlobal('strategy.strategy_alert.dialog.notification_permission_request_failed'),
            e,
          )
          return alert(
            tGlobal(
              'strategy.strategy_alert.dialog.unable_request_notification_permission_non_https',
            ),
          )
        }
      }
    }
    dependencies.enableNotify.value = !dependencies.enableNotify.value
  }
  return { alertToggleAudio, alertToggleNotify }
}
