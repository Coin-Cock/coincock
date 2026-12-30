import api from '@/services/api/client'
import { tGlobal } from '@/i18n'
import { getTwitterContentModeLabel } from './twitterContentModes'
import { formatDateTimeInAppTimeZone, getAppTimeZone } from '@/utils/appDateTime'

export const pastKey = 'ui.app.text.twitter_past_'
export const pastPath = cardId => `/twitter-monitor/past-posts/${encodeURIComponent(cardId)}`

export function pastBatchSize(remaining) {
  if (remaining < 10) return 0
  if (remaining <= 500) return remaining
  return Math.min(500, remaining - 10)
}

export function confirmPastSearch(query, balance) {
  const cost = query.count * 5 / 1000
  const time = query.start_time
    ? formatDateTimeInAppTimeZone(query.start_time) + ' (' + getAppTimeZone() + ')'
    : tGlobal(pastKey + 'creation')
  const prompt = tGlobal(pastKey + 'confirm', {
    target: '@' + query.username,
    id: query.user_id,
    boundary: query.until_id ? tGlobal(pastKey + 'before', { id: query.until_id }) : tGlobal(pastKey + 'latest'),
    time,
    scope: query.modes.map(getTwitterContentModeLabel).join(', '),
    count: query.count,
    amount: cost.toFixed(3),
  })
  const warning = Number.isFinite(balance) ? '' : '\n\n' + tGlobal(pastKey + 'balance_missing')
  if (!window.confirm(prompt + warning)) return false
  if (!Number.isFinite(balance) || cost <= balance) return true
  return window.confirm(tGlobal(pastKey + 'over_balance', { amount: cost.toFixed(3), balance }))
}

export async function fetchPastPages(path, query, progress, signal) {
  const tokens = new Set()
  let nextToken = null
  let start = query.start_time
  while (!signal.aborted) {
    const count = pastBatchSize(query.count - progress.received)
    if (!count) {
      if (progress.received < query.count) progress.issue = 'short'
      break
    }
    const { data } = await api.post(path + '/fetch', {
      twitter_account_id: query.accountId,
      count,
      modes: query.modes,
      start_time: start,
      until_id: query.until_id,
      expected_username: query.username,
      expected_author: query.user_id,
      next_token: nextToken,
    }, { timeout: 90000, signal })
    progress.received += data.received
    progress.added += data.added
    if (data.partial) {
      progress.issue = 'partial'
      break
    }
    nextToken = data.next_token
    if (!nextToken || progress.received >= query.count) break
    if (tokens.has(nextToken)) {
      progress.issue = 'partial'
      break
    }
    tokens.add(nextToken)
    start = data.start_time
  }
}

export function pastError(error) {
  const code = error.response?.data?.detail
  const messages = {
    twitter_author_changed: 'changed',
    twitter_creation_missing: 'creation_missing',
    twitter_search_busy: 'busy',
    twitter_invalid_time: 'invalid_time',
    twitter_monitor_credit_insufficient: 'credit',
    twitter_monitor_user_lookup_unauthorized: 'access',
    twitter_monitor_user_lookup_rate_limited: 'rate_limit',
    twitter_monitor_user_not_found: 'unknown',
  }
  return messages[code] || 'failed'
}
