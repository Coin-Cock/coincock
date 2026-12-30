export const TWITTER_ACTIVITY_POST_CREATE = 'post.create'
export const TWITTER_ACTIVITY_POST_TYPES = ['post', 'reply', 'quote', 'retweet']
export const TWITTER_ACTIVITY_IDENTITY_TYPES = ['username', 'user_id', 'display_name']
export const TWITTER_ACTIVITY_POST_FILTER_I18N = 'ui.app.text.twitter_monitor_activity_post_filter_'
export const TWITTER_ACTIVITY_POST_TYPE_LABEL_KEYS = {
  all: 'ui.app.text.twitter_monitor_content_mode_all',
  post: 'ui.app.text.twitter_monitor_content_mode_post',
  reply: 'ui.app.text.twitter_monitor_content_mode_reply',
  quote: 'ui.app.text.twitter_monitor_content_mode_quote',
  retweet: TWITTER_ACTIVITY_POST_FILTER_I18N + 'retweet',
}

export function getTwitterActivityPostTypes(postType) {
  const selected = String(postType ?? '').split(',')
  const types = TWITTER_ACTIVITY_POST_TYPES.filter((type) => selected.includes(type))
  return !types.length || types.length === TWITTER_ACTIVITY_POST_TYPES.length ? ['all'] : types
}

export function canFilterTwitterActivityIdentity(postType) {
  const [first, second] = getTwitterActivityPostTypes(postType)
  return first !== 'post' || Boolean(second)
}

export function normalizeTwitterActivityPostFilter(filter) {
  const postType = getTwitterActivityPostTypes(filter?.post_type).join(',')
  const identityType = TWITTER_ACTIVITY_IDENTITY_TYPES.includes(filter?.identity_type) ? filter.identity_type : 'username'
  const rawValue = canFilterTwitterActivityIdentity(postType) ? String(filter?.identity_value ?? '').trim() : ''
  return {
    post_type: postType,
    identity_type: identityType,
    identity_value: identityType === 'username' ? rawValue.replace(/^@/, '') : rawValue,
  }
}

export function isTwitterActivityPostIdentityValid(filter) {
  const { identity_type: type, identity_value: value } = normalizeTwitterActivityPostFilter(filter)
  if (canFilterTwitterActivityIdentity(filter?.post_type) && type === 'username' && filter?.identity_value?.trim() === '@') return false
  if (!value) return true
  if (type === 'username') return /^[A-Za-z0-9_]{1,15}$/.test(value)
  if (type === 'user_id') return /^[0-9]{1,19}$/.test(value)
  return Array.from(value).length <= 50
}
