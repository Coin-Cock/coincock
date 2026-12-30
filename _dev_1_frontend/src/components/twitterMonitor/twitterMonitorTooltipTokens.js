const createTwitterMonitorTooltipTokenSegment = (value) => {
  const text = String(value || '')
  if (text.startsWith('$white:')) {
    return { type: 'white', text: text.slice(7) }
  }
  return { type: 'token', text }
}

export const getTwitterMonitorTooltipTokenSegmentClass = (
  segment,
  tokenClass = 'twitter-monitor-tooltip-token',
) => {
  if (segment?.type === 'white') return 'twitter-monitor-tooltip-token--white'
  if (segment?.type === 'token') return tokenClass
  return 'twitter-monitor-tooltip-token--plain'
}

export const getTwitterMonitorTooltipTokenSegments = (value) => {
  const text = String(value || '')
  const segments = []
  const tokenPattern = /\[([^\]]+)\]/g
  let cursor = 0
  let match = tokenPattern.exec(text)
  while (match) {
    if (match.index > cursor) {
      segments.push({ type: 'text', text: text.slice(cursor, match.index) })
    }
    segments.push(createTwitterMonitorTooltipTokenSegment(match[1]))
    cursor = tokenPattern.lastIndex
    match = tokenPattern.exec(text)
  }
  if (cursor < text.length) {
    segments.push({ type: 'text', text: text.slice(cursor) })
  }
  return segments
}
