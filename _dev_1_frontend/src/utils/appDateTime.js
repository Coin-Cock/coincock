import i18n, { resolveLocale } from '@/i18n'
import {
  appTimeZone,
  normalizeTimeZone,
} from '@/composables/app/useLocaleTimeZoneSettings'
import {
  convertTimeZoneLocalToUtcDate,
  getTimeZoneOffsetLabel,
  getTimeZoneParts,
} from '@/utils/timeZone'

const DATE_TIME_FORMATTER_CACHE = new Map()

export const getDateTimeTimestamp = (value) => {
  if (value === null || value === undefined || value === '') return null

  const date = value instanceof Date ? new Date(value.getTime()) : new Date(value)
  const timestamp = date.getTime()
  return Number.isNaN(timestamp) ? null : timestamp
}

const toValidDate = (value) => {
  const timestamp = getDateTimeTimestamp(value)
  return timestamp === null ? null : new Date(timestamp)
}

const getFormatter = (locale, timeZone, options) => {
  const cacheKey = `${locale}__${timeZone}__${JSON.stringify(options)}`
  if (!DATE_TIME_FORMATTER_CACHE.has(cacheKey)) {
    DATE_TIME_FORMATTER_CACHE.set(cacheKey, new Intl.DateTimeFormat(locale, { timeZone, ...options }))
  }
  return DATE_TIME_FORMATTER_CACHE.get(cacheKey)
}

export const getAppLocale = () => resolveLocale(i18n.global.locale.value)

export const getAppTimeZone = () => normalizeTimeZone(appTimeZone.value)

export const getDateTimePartsInAppTimeZone = (value = new Date()) => {
  const date = toValidDate(value)
  if (!date) return null
  return getTimeZoneParts(date, getAppTimeZone())
}

export const getAppTimeZoneOffsetLabel = (value = new Date()) =>
  getTimeZoneOffsetLabel(getAppTimeZone(), value)

export const convertAppTimeZoneLocalToUtcDate = (dateParts) =>
  convertTimeZoneLocalToUtcDate(dateParts, getAppTimeZone())

export const formatDateTimeInAppTimeZone = (
  value,
  {
    fallback = '--',
    includeDate = true,
    includeTime = true,
    includeSeconds = false,
    replaceDateSlashes = false,
  } = {},
) => {
  const date = toValidDate(value)
  if (!date) return fallback

  const locale = getAppLocale()
  const timeZone = getAppTimeZone()
  const options = {}

  if (includeDate) {
    options.year = 'numeric'
    options.month = '2-digit'
    options.day = '2-digit'
  }

  if (includeTime) {
    options.hour = '2-digit'
    options.minute = '2-digit'
    options.hour12 = false
    if (includeSeconds) options.second = '2-digit'
  }

  const text = getFormatter(locale, timeZone, options).format(date)
  return replaceDateSlashes ? text.replace(/\//g, '-') : text
}

export const formatTimeInAppTimeZone = (
  value,
  { fallback = '', includeSeconds = true } = {},
) =>
  formatDateTimeInAppTimeZone(value, {
    fallback,
    includeDate: false,
    includeTime: true,
    includeSeconds,
  })
