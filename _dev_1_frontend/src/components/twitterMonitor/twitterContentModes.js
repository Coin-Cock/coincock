import { tGlobal } from '@/i18n'

export const twitterContentModeOptions = Object.freeze([
  { id: 'all', labelKey: 'ui.app.text.twitter_monitor_content_mode_all' },
  { id: 'post', englishLabel: 'Post', labelKey: 'ui.app.text.twitter_monitor_content_mode_post' },
  { id: 'reply', englishLabel: 'Reply', labelKey: 'ui.app.text.twitter_monitor_content_mode_reply' },
  { id: 'quote', englishLabel: 'Quote', labelKey: 'ui.app.text.twitter_monitor_content_mode_quote' },
  { id: 'retweet', englishLabel: 'Repost', labelKey: 'ui.app.text.twitter_monitor_content_mode_retweet' },
])

export function toggleTwitterFilteredMode(current, id) {
  if (id === 'all') return []
  const selected = new Set(current)
  if (selected.has(id)) selected.delete(id)
  else selected.add(id)
  const next = twitterContentModeOptions
    .map(option => option.id)
    .filter(mode => mode !== 'all' && selected.has(mode))
  if (next.includes('post') && next.length > 1) {
    window.alert(tGlobal('ui.app.text.twitter_monitor_content_mode_post_exclusive'))
    return null
  }
  return next
}

export function getTwitterContentModeLabel(contentMode) {
  const option = twitterContentModeOptions.find(({ id }) => id === String(contentMode || 'all').trim())
  if (!option) return '--'
  const label = tGlobal(option.labelKey)
  return option.englishLabel ? `${option.englishLabel} ( ${label} )` : label
}
