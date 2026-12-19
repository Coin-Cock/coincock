export const DATE_TIME_PART_KEYS = ['year', 'month', 'day', 'hour', 'minute']

const PART_MAX_VALUES = {
  month: 12,
  day: 31,
  hour: 23,
  minute: 59,
}

const TWO_DIGIT_PARTS = new Set(['month', 'day', 'hour', 'minute'])
const ZERO_ALLOWED_PARTS = new Set(['hour', 'minute'])
const DATE_PART_KEYS = ['year', 'month', 'day']

const toDigits = (value) => String(value ?? '').replace(/\D/g, '')

const trimLeadingZeroIntegerText = (value) => {
  const digits = toDigits(value)
  if (!digits) return ''
  return digits.replace(/^0+/, '') || '0'
}

const normalizeYearInputPart = (value, nowParts) => {
  const digits = toDigits(value).slice(0, 4)
  if (!digits) return ''
  if (/^0+$/.test(digits)) return ''

  const currentYearText = toDigits(nowParts?.year)
  const currentYear = Number.parseInt(currentYearText, 10)
  const numeric = Number.parseInt(digits, 10)
  if (!Number.isInteger(numeric)) return ''

  if (
    Number.isInteger(currentYear) &&
    currentYearText.length > 0 &&
    digits.length < currentYearText.length
  ) {
    const lowerBound = Number.parseInt(digits.padEnd(currentYearText.length, '0'), 10)
    const upperBound = Number.parseInt(digits.padEnd(currentYearText.length, '9'), 10)
    return upperBound >= currentYear && lowerBound > 0 ? digits : ''
  }

  if (
    Number.isInteger(currentYear) &&
    currentYearText.length > 0 &&
    digits.length >= currentYearText.length &&
    numeric < currentYear
  ) {
    return ''
  }

  return digits
}

export const formatDateTimeInputPart = (partKey, value) => {
  const digits = toDigits(value)
  if (!digits) return ''
  if (TWO_DIGIT_PARTS.has(partKey)) return digits.padStart(2, '0')
  return digits
}

export const normalizeDateTimeInputPart = (partKey, value, { nowParts } = {}) => {
  if (partKey === 'year') return normalizeYearInputPart(value, nowParts)

  const maxValue = PART_MAX_VALUES[partKey]
  const text = trimLeadingZeroIntegerText(value)
  if (!text) return ''

  const numeric = Number.parseInt(text, 10)
  if (!Number.isInteger(numeric)) return ''
  if (numeric <= 0 && !ZERO_ALLOWED_PARTS.has(partKey)) return ''
  if (Number.isFinite(maxValue) && numeric > maxValue) return ''
  return formatDateTimeInputPart(partKey, String(numeric))
}

export const normalizeDateTimeInputParts = (parts, { nowParts } = {}) =>
  Object.fromEntries(
    DATE_TIME_PART_KEYS.map((partKey) => [
      partKey,
      normalizeDateTimeInputPart(partKey, parts?.[partKey], { nowParts }),
    ]),
  )

export const hasCompleteDateTimeInputParts = (parts) =>
  DATE_TIME_PART_KEYS.every((partKey) => String(parts?.[partKey] ?? '').trim() !== '')

export const parseDateTimeInputParts = (parts, { nowParts } = {}) => {
  if (!hasCompleteDateTimeInputParts(parts)) return null
  const parsed = Object.fromEntries(
    DATE_TIME_PART_KEYS.map((partKey) => [partKey, Number.parseInt(parts?.[partKey], 10)]),
  )
  if (Object.values(parsed).some((value) => !Number.isInteger(value))) return null

  const currentYearText = toDigits(nowParts?.year)
  const currentYear = Number.parseInt(currentYearText, 10)
  const yearText = toDigits(parts?.year)
  if (parsed.year <= 0) return null
  if (currentYearText && yearText.length < currentYearText.length) return null
  if (Number.isInteger(currentYear) && parsed.year < currentYear) return null
  if (parsed.month < 1 || parsed.month > 12) return null
  if (parsed.day < 1 || parsed.day > 31) return null
  if (parsed.hour < 0 || parsed.hour > 23) return null
  if (parsed.minute < 0 || parsed.minute > 59) return null
  return parsed
}

export const isMeaningfulDateTimeInputParts = (parts, { nowParts } = {}) => {
  const parsed = parseDateTimeInputParts(parts, { nowParts })
  if (!parsed) return false
  return isMeaningfulDateInputParts(parsed)
}

export const isMeaningfulDateInputParts = (parts) => {
  if (!DATE_PART_KEYS.every((partKey) => String(parts?.[partKey] ?? '').trim() !== '')) {
    return true
  }

  const parsed = Object.fromEntries(
    DATE_PART_KEYS.map((partKey) => [partKey, Number.parseInt(parts?.[partKey], 10)]),
  )
  if (Object.values(parsed).some((value) => !Number.isInteger(value))) return false
  const date = new Date(Date.UTC(parsed.year, parsed.month - 1, parsed.day))
  return (
    date.getUTCFullYear() === parsed.year &&
    date.getUTCMonth() === parsed.month - 1 &&
    date.getUTCDate() === parsed.day
  )
}

export const buildDateTimeInputHandler = (partKey, targetRef, getNowParts, getParts) => (event) => {
  const normalized = normalizeDateTimeInputPart(partKey, event?.target?.value, {
    nowParts: getNowParts?.(),
  })
  targetRef.value = normalized
  if (event?.target) event.target.value = normalized

  const parts = getParts?.()
  if (parts && DATE_PART_KEYS.includes(partKey) && !isMeaningfulDateInputParts(parts)) {
    targetRef.value = ''
    if (event?.target) event.target.value = ''
    return
  }

  if (
    parts &&
    hasCompleteDateTimeInputParts(parts) &&
    !isMeaningfulDateTimeInputParts(parts, { nowParts: getNowParts?.() })
  ) {
    targetRef.value = ''
    if (event?.target) event.target.value = ''
  }
}

export const preventNonDigitDateTimePartInput = (event) => {
  if (event?.data && /\D/.test(event.data)) {
    event.preventDefault()
  }
}

export const handleDateTimeInputPartArrowNavigation = (
  event,
  partKey,
  { order = DATE_TIME_PART_KEYS } = {},
) => {
  const input = event?.currentTarget
  if (!input || !['ArrowLeft', 'ArrowRight'].includes(event?.key)) return
  if (!Number.isInteger(input.selectionStart) || input.selectionStart !== input.selectionEnd) return

  const isLeft = event.key === 'ArrowLeft'
  const cursor = input.selectionStart
  const valueLength = String(input.value ?? '').length
  if (isLeft ? cursor > 0 : cursor < valueLength) return

  const fieldIndex = order.indexOf(partKey)
  if (fieldIndex < 0) return

  const nextIndex = isLeft
    ? (fieldIndex - 1 + order.length) % order.length
    : (fieldIndex + 1) % order.length
  const nextKey = order[nextIndex]
  const container =
    input.closest?.('[data-date-time-parts-input]') || input.closest?.('.scheduled-time-container')
  const target = container?.querySelector?.(`[data-date-time-part="${nextKey}"]`)
  if (!target || target.disabled) return

  event.preventDefault()
  const focusTarget = () => {
    target.focus()
    const nextCursor = isLeft ? String(target.value ?? '').length : 0
    target.setSelectionRange?.(nextCursor, nextCursor)
  }
  if (typeof window !== 'undefined' && typeof window.requestAnimationFrame === 'function') {
    window.requestAnimationFrame(focusTarget)
    return
  }
  setTimeout(focusTarget, 0)
}

export const handleDateTimeInputPartBackspaceNavigation = (
  event,
  partKey,
  { order = DATE_TIME_PART_KEYS } = {},
) => {
  const input = event?.currentTarget
  if (!input || event?.key !== 'Backspace') return
  if (!Number.isInteger(input.selectionStart) || input.selectionStart !== input.selectionEnd) return

  const cursor = input.selectionStart
  const inputText = String(input.value ?? '')
  if (cursor > 0 && /^0+$/.test(inputText)) {
    event.preventDefault()
    const nextCursor = Math.max(0, cursor - 1)
    input.setSelectionRange?.(nextCursor, nextCursor)
    return
  }
  if (cursor > 0) return

  const fieldIndex = order.indexOf(partKey)
  if (fieldIndex <= 0) return

  const prevKey = order[fieldIndex - 1]
  const container =
    input.closest?.('[data-date-time-parts-input]') || input.closest?.('.scheduled-time-container')
  const target = container?.querySelector?.(`[data-date-time-part="${prevKey}"]`)
  if (!target || target.disabled) return

  event.preventDefault()
  const focusTarget = () => {
    target.focus()
    const nextCursor = String(target.value ?? '').length
    target.setSelectionRange?.(nextCursor, nextCursor)
  }
  if (typeof window !== 'undefined' && typeof window.requestAnimationFrame === 'function') {
    window.requestAnimationFrame(focusTarget)
    return
  }
  setTimeout(focusTarget, 0)
}
