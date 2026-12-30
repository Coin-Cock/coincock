import { positiveKeywordTerms } from '@/components/socialMedia/socialMonitorKeywordRules.js'

function getFoldedTextBoundaries(text) {
  const starts = []
  const ends = []
  let offset = 0
  for (const character of text) {
    const end = offset + character.length
    for (let index = 0; index < character.toLowerCase().length; index += 1) {
      starts.push(offset)
      ends.push(end)
    }
    offset = end
  }
  return { starts, ends }
}

export function buildTelegramMonitorMessageHighlights(text, whitelist = []) {
  if (!whitelist.length) return [{ text, highlighted: false }]

  const folded = text.toLowerCase()
  const boundaries = folded.length === text.length ? null : getFoldedTextBoundaries(text)
  const highlights = new Uint8Array(text.length)
  const terms = new Set(whitelist.flatMap(positiveKeywordTerms))

  for (const term of terms) {
    const needle = term.toLowerCase()
    let match = folded.indexOf(needle)
    while (match !== -1) {
      const start = boundaries ? boundaries.starts[match] : match
      const end = boundaries ? boundaries.ends[match + needle.length - 1] : match + needle.length
      highlights.fill(1, start, end)
      match = folded.indexOf(needle, match + 1)
    }
  }

  const segments = []
  let start = 0
  for (let index = 1; index <= text.length; index += 1) {
    if (highlights[index] === highlights[start]) continue
    segments.push({ text: text.slice(start, index), highlighted: Boolean(highlights[start]) })
    start = index
  }
  return segments
}
