import { computed, ref } from 'vue'
import {
  DEFAULT_LOCALE,
  resolveLocale,
  setLocale,
  SUPPORTED_LOCALES,
  tGlobal,
} from '@/i18n'
import {
  APP_LOCALE_STORAGE_KEY,
  APP_TIME_ZONE_STORAGE_KEY,
  FALLBACK_TIME_ZONE,
} from '@/constants/app/displayPreferences'
import {
  TRADINGVIEW_TIME_ZONE_OPTIONS,
  TRADINGVIEW_TIME_ZONE_VALUES,
} from '@/constants/app/timeZones'
import { getTimeZoneOffsetLabel } from '@/utils/timeZone'
import { isWebsiteDemo } from '@/websiteDemo/mode'
import { persistDemoLocale, readDemoLocale } from '@/websiteDemo/language'

const LOCALE_LABEL_KEY_MAP = Object.freeze({
  'zh-MY': 'ui.app.text.settings_general_language_option_zh_my',
  en: 'ui.app.text.settings_general_language_option_en',
})

const LOCALE_DISPLAY_CODE_MAP = Object.freeze({
  'zh-MY': 'zh',
  en: 'en',
})

const ALLOWED_TIME_ZONE_CASE_MAP = Object.freeze(
  Object.fromEntries(TRADINGVIEW_TIME_ZONE_VALUES.map((timeZone) => [timeZone.toLowerCase(), timeZone])),
)

const getLocalizedTimeZoneName = (option, locale) => {
  const labelKey = option?.labelKey
  if (labelKey) return tGlobal(labelKey)
  return option?.fallbackLabel || option?.timeZone || ''
}

const canonicalizeTimeZone = (rawValue) => {
  if (typeof rawValue !== 'string') return ''
  const trimmed = rawValue.trim()
  if (!trimmed) return ''

  if (trimmed.toUpperCase() === 'UTC') return 'UTC'

  const normalizedCandidate = ALLOWED_TIME_ZONE_CASE_MAP[trimmed.toLowerCase()]
  if (!normalizedCandidate) return ''

  try {
    new Intl.DateTimeFormat('en-US', { timeZone: normalizedCandidate }).format(new Date())
    return normalizedCandidate
  } catch {
    return ''
  }
}

const readSystemTimeZone = () => {
  if (typeof Intl === 'undefined' || typeof Intl.DateTimeFormat !== 'function') {
    return FALLBACK_TIME_ZONE
  }

  try {
    const resolved = Intl.DateTimeFormat().resolvedOptions().timeZone
    const normalized = canonicalizeTimeZone(resolved)
    if (!normalized) return FALLBACK_TIME_ZONE
    return normalized
  } catch {
    return FALLBACK_TIME_ZONE
  }
}

export const DEFAULT_TIME_ZONE = readSystemTimeZone()

export const normalizeTimeZone = (rawValue) => {
  const normalized = canonicalizeTimeZone(rawValue)
  if (!normalized) return DEFAULT_TIME_ZONE
  return normalized
}

const readStoredLocale = () => {
  if (isWebsiteDemo) return readDemoLocale()
  if (typeof localStorage === 'undefined') return DEFAULT_LOCALE

  try {
    return resolveLocale(localStorage.getItem(APP_LOCALE_STORAGE_KEY))
  } catch {
    return DEFAULT_LOCALE
  }
}

const persistLocale = (locale) => {
  if (typeof localStorage === 'undefined') return
  localStorage.setItem(APP_LOCALE_STORAGE_KEY, locale)
}

const readStoredTimeZone = () => {
  if (typeof localStorage === 'undefined') return DEFAULT_TIME_ZONE

  try {
    return normalizeTimeZone(localStorage.getItem(APP_TIME_ZONE_STORAGE_KEY))
  } catch {
    return DEFAULT_TIME_ZONE
  }
}

const persistTimeZone = (timeZone) => {
  if (typeof localStorage === 'undefined') return
  localStorage.setItem(APP_TIME_ZONE_STORAGE_KEY, timeZone)
}

export const appLocale = ref(readStoredLocale())
export const appTimeZone = ref(readStoredTimeZone())

export function useLocaleTimeZoneSettings() {
  const languageOptions = computed(() =>
    SUPPORTED_LOCALES.map((locale) => ({
      value: locale,
      labelKey: LOCALE_LABEL_KEY_MAP[locale],
      displayCode: LOCALE_DISPLAY_CODE_MAP[locale],
    })),
  )

  const timeZoneOptions = computed(() => {
    const locale = appLocale.value
    return TRADINGVIEW_TIME_ZONE_OPTIONS.map((option) => {
      const timeZone = option.timeZone
      const cityLabel = getLocalizedTimeZoneName(option, locale)
      const offsetLabel = getTimeZoneOffsetLabel(timeZone)
      return {
        value: timeZone,
        label: `(${offsetLabel}) ${cityLabel}`,
      }
    })
  })

  const setAppLocale = async (rawLocale) => {
    const nextLocale = await setLocale(rawLocale)
    appLocale.value = nextLocale
    if (isWebsiteDemo) persistDemoLocale(nextLocale)
    else persistLocale(nextLocale)
    return nextLocale
  }

  const setAppTimeZone = (rawTimeZone) => {
    const nextTimeZone = normalizeTimeZone(rawTimeZone)
    appTimeZone.value = nextTimeZone
    persistTimeZone(nextTimeZone)
    return nextTimeZone
  }

  return {
    appLocale,
    appTimeZone,
    languageOptions,
    timeZoneOptions,
    setAppLocale,
    setAppTimeZone,
  }
}
