const DATE_TIME_PARTS_FORMATTER_CACHE = new Map()
const TIME_ZONE_OFFSET_FORMATTER_CACHE = new Map()
const TIME_ZONE_NAME_FORMATTER_CACHE = new Map()

const normalizeLocale = (rawLocale) => {
  const locale = String(rawLocale || '').trim()
  if (!locale) return 'en-GB'
  if (locale.toLowerCase().startsWith('en')) return 'en-GB'
  return locale
}

const getPartsFormatter = (timeZone) => {
  const normalizedTimeZone = String(timeZone || 'UTC').trim() || 'UTC'
  if (!DATE_TIME_PARTS_FORMATTER_CACHE.has(normalizedTimeZone)) {
    DATE_TIME_PARTS_FORMATTER_CACHE.set(
      normalizedTimeZone,
      new Intl.DateTimeFormat('en-US', {
        timeZone: normalizedTimeZone,
        hour12: false,
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
      }),
    )
  }

  return DATE_TIME_PARTS_FORMATTER_CACHE.get(normalizedTimeZone)
}

const getOffsetFormatter = (timeZone) => {
  const normalizedTimeZone = String(timeZone || 'UTC').trim() || 'UTC'
  if (!TIME_ZONE_OFFSET_FORMATTER_CACHE.has(normalizedTimeZone)) {
    TIME_ZONE_OFFSET_FORMATTER_CACHE.set(
      normalizedTimeZone,
      new Intl.DateTimeFormat('en-US', {
        timeZone: normalizedTimeZone,
        timeZoneName: 'shortOffset',
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
      }),
    )
  }

  return TIME_ZONE_OFFSET_FORMATTER_CACHE.get(normalizedTimeZone)
}

const getNameFormatter = (locale, timeZone, style) => {
  const normalizedLocale = normalizeLocale(locale)
  const normalizedTimeZone = String(timeZone || 'UTC').trim() || 'UTC'
  const cacheKey = `${normalizedLocale}__${normalizedTimeZone}__${style}`

  if (!TIME_ZONE_NAME_FORMATTER_CACHE.has(cacheKey)) {
    TIME_ZONE_NAME_FORMATTER_CACHE.set(
      cacheKey,
      new Intl.DateTimeFormat(normalizedLocale, {
        timeZone: normalizedTimeZone,
        timeZoneName: style,
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
      }),
    )
  }

  return TIME_ZONE_NAME_FORMATTER_CACHE.get(cacheKey)
}

const toValidDate = (value = new Date()) => {
  const date = value instanceof Date ? new Date(value.getTime()) : new Date(value)
  return Number.isNaN(date.getTime()) ? null : date
}

const getTimeZoneNamePart = (timeZone, locale, style, date = new Date()) => {
  const targetDate = toValidDate(date)
  if (!targetDate) return ''

  try {
    return (
      getNameFormatter(locale, timeZone, style)
        .formatToParts(targetDate)
        .find((part) => part.type === 'timeZoneName')?.value || ''
    )
  } catch {
    return ''
  }
}

const isAbbreviationLikeName = (value) => {
  const text = String(value || '').trim()
  if (!text) return true
  if (/^(?:UTC|GMT)(?:[+-].+)?$/i.test(text)) return true
  if (/^[A-Z]{1,6}$/.test(text)) return true
  if (/^[A-Z]{1,4}[+-]\d{1,2}$/.test(text)) return true
  return false
}

const cleanLocalizedTimeZoneName = (value, locale) => {
  let text = String(value || '').trim()
  if (!text) return ''

  const normalizedLocale = normalizeLocale(locale).toLowerCase()

  if (normalizedLocale.startsWith('zh')) {
    text = text.replace(/时间$/, '')
  } else if (normalizedLocale.startsWith('ja')) {
    text = text.replace(/時間$/, '')
  } else if (normalizedLocale.startsWith('ko')) {
    text = text.replace(/\s*시간$/, '')
  } else if (normalizedLocale.startsWith('es')) {
    text = text.replace(/^hora de\s+/i, '')
  } else if (normalizedLocale.startsWith('fr')) {
    text = text.replace(/^heure\s*:?\s*/i, '')
  } else if (normalizedLocale.startsWith('de')) {
    text = text.replace(/\s*\(Ortszeit\)$/i, '')
  } else if (normalizedLocale.startsWith('pt')) {
    text = text.replace(/^Hor[áa]rio\s+/i, '')
  } else if (normalizedLocale.startsWith('ar')) {
    text = text.replace(/^توقيت\s*/, '')
  } else if (normalizedLocale.startsWith('th')) {
    text = text.replace(/^เวลา/, '')
  } else if (normalizedLocale.startsWith('tr')) {
    text = text.replace(/\s*Saati$/i, '')
  } else if (normalizedLocale.startsWith('hi')) {
    text = text.replace(/\s*समय$/, '')
  } else if (normalizedLocale.startsWith('vi')) {
    text = text.replace(/^Giờ\s+/i, '')
  } else if (normalizedLocale.startsWith('id')) {
    text = text.replace(/^Waktu\s+/i, '')
  } else if (normalizedLocale.startsWith('ur')) {
    text = text.replace(/\s*وقت$/, '')
  } else if (normalizedLocale.startsWith('en')) {
    text = text.replace(/\s+Time$/i, '')
  }

  return text.trim()
}

const buildFallbackTimeZoneName = (timeZone) => {
  const normalized = String(timeZone || '').trim()
  if (!normalized) return 'UTC'
  const segments = normalized.split('/').filter(Boolean)
  const lastSegment = segments[segments.length - 1] || normalized
  return lastSegment.replace(/_/g, ' ')
}

const normalizeOffsetText = (value) => {
  const rawText = String(value || '').trim().replace(/\u2212/g, '-')
  if (!rawText || /^GMT$/i.test(rawText) || /^UTC$/i.test(rawText)) return 'UTC+0'
  const normalized = rawText.replace(/^GMT/i, 'UTC')
  return normalized.replace(/^UTC([+-])0(\d)/, 'UTC$1$2')
}

const parseOffsetMinutes = (offsetLabel) => {
  const normalized = normalizeOffsetText(offsetLabel)
  if (normalized === 'UTC+0') return 0

  const matched = normalized.match(/^UTC([+-])(\d{1,2})(?::?(\d{2}))?$/)
  if (!matched) return 0

  const [, sign, hoursText, minutesText = '0'] = matched
  const hours = Number.parseInt(hoursText, 10)
  const minutes = Number.parseInt(minutesText, 10)
  const totalMinutes = hours * 60 + minutes
  return sign === '-' ? -totalMinutes : totalMinutes
}

export const getTimeZoneParts = (date, timeZone) => {
  const targetDate = toValidDate(date)
  if (!targetDate) return null

  try {
    const parts = getPartsFormatter(timeZone).formatToParts(targetDate)
    const mapped = {}
    parts.forEach((part) => {
      if (part.type !== 'literal') mapped[part.type] = part.value
    })

    return {
      year: Number.parseInt(mapped.year || '0', 10),
      month: Number.parseInt(mapped.month || '0', 10),
      day: Number.parseInt(mapped.day || '0', 10),
      hour: Number.parseInt(mapped.hour || '0', 10),
      minute: Number.parseInt(mapped.minute || '0', 10),
      second: Number.parseInt(mapped.second || '0', 10),
    }
  } catch {
    return null
  }
}

export const getTimeZoneOffsetLabel = (timeZone, date = new Date()) => {
  const targetDate = toValidDate(date)
  if (!targetDate) return 'UTC+0'

  try {
    const rawValue =
      getOffsetFormatter(timeZone)
        .formatToParts(targetDate)
        .find((part) => part.type === 'timeZoneName')?.value || 'GMT'
    return normalizeOffsetText(rawValue)
  } catch {
    return 'UTC+0'
  }
}

export const getTimeZoneOffsetMinutes = (timeZone, date = new Date()) =>
  parseOffsetMinutes(getTimeZoneOffsetLabel(timeZone, date))

export const convertTimeZoneLocalToUtcDate = (dateParts, timeZone) => {
  const year = Number(dateParts?.year)
  const month = Number(dateParts?.month)
  const day = Number(dateParts?.day)
  const hour = Number(dateParts?.hour || 0)
  const minute = Number(dateParts?.minute || 0)
  const second = Number(dateParts?.second || 0)

  if (
    !Number.isFinite(year) ||
    !Number.isFinite(month) ||
    !Number.isFinite(day) ||
    !Number.isFinite(hour) ||
    !Number.isFinite(minute) ||
    !Number.isFinite(second)
  ) {
    return null
  }

  const baseUtcMs = Date.UTC(year, month - 1, day, hour, minute, second)
  let utcMs = baseUtcMs

  for (let index = 0; index < 4; index += 1) {
    const offsetMinutes = getTimeZoneOffsetMinutes(timeZone, new Date(utcMs))
    const nextUtcMs = baseUtcMs - offsetMinutes * 60 * 1000
    if (Math.abs(nextUtcMs - utcMs) < 1000) {
      utcMs = nextUtcMs
      break
    }
    utcMs = nextUtcMs
  }

  const parsedDate = new Date(utcMs)
  const parsedParts = getTimeZoneParts(parsedDate, timeZone)
  if (!parsedParts) return null

  if (
    parsedParts.year !== year ||
    parsedParts.month !== month ||
    parsedParts.day !== day ||
    parsedParts.hour !== hour ||
    parsedParts.minute !== minute ||
    parsedParts.second !== second
  ) {
    return null
  }

  return parsedDate
}

export const getLocalizedTimeZoneName = (timeZone, locale) => {
  if (String(timeZone || '').trim() === 'UTC') return 'UTC'

  const shortName = cleanLocalizedTimeZoneName(
    getTimeZoneNamePart(timeZone, locale, 'shortGeneric'),
    locale,
  )
  if (shortName && !isAbbreviationLikeName(shortName)) {
    return shortName
  }

  const longName = cleanLocalizedTimeZoneName(
    getTimeZoneNamePart(timeZone, locale, 'longGeneric'),
    locale,
  )
  if (longName && !/^(?:UTC|GMT)$/i.test(longName)) {
    return longName
  }

  if (shortName) return shortName
  return buildFallbackTimeZoneName(timeZone)
}

export const buildTimeZoneOptionLabel = (timeZone, locale, { utcLabel = 'UTC' } = {}) => {
  const normalizedTimeZone = String(timeZone || '').trim() || 'UTC'
  if (normalizedTimeZone === 'UTC') return '(UTC+0) ' + utcLabel

  return `(${getTimeZoneOffsetLabel(normalizedTimeZone)}) ${getLocalizedTimeZoneName(
    normalizedTimeZone,
    locale,
  )}`
}

export const sortTimeZoneValues = (timeZones, locale) => {
  const values = Array.isArray(timeZones) ? [...timeZones] : []

  return values.sort((left, right) => {
    if (left === 'UTC' && right !== 'UTC') return -1
    if (left !== 'UTC' && right === 'UTC') return 1

    const offsetDiff = getTimeZoneOffsetMinutes(left) - getTimeZoneOffsetMinutes(right)
    if (offsetDiff !== 0) return offsetDiff

    const leftName = getLocalizedTimeZoneName(left, locale)
    const rightName = getLocalizedTimeZoneName(right, locale)
    return leftName.localeCompare(rightName, normalizeLocale(locale))
  })
}
