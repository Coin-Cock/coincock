import { computed, ref } from 'vue'

export const SOCIAL_MONITOR_RECORD_PAGE_SIZE_DEFAULT = 20
export const SOCIAL_MONITOR_RECORD_PAGE_SIZE_MAX = 100000

function createPreference(platform, defaultSize = SOCIAL_MONITOR_RECORD_PAGE_SIZE_DEFAULT) {
  const key = `social_monitor_${platform}_record_page_size`
  const read = () => {
    try {
      return localStorage.getItem(key) || ''
    } catch {
      return ''
    }
  }
  const normalize = (value) => {
    const digits = String(value ?? '').replace(/\D/g, '')
    return digits ? String(Math.min(Number(digits), SOCIAL_MONITOR_RECORD_PAGE_SIZE_MAX)) : ''
  }
  const input = ref(normalize(read()))
  const size = computed(() => input.value === '' ? defaultSize : Number(input.value))
  function set(value) {
    input.value = normalize(value)
    try {
      if (input.value === '') localStorage.removeItem(key)
      else localStorage.setItem(key, input.value)
    } catch {
      // 本地存储不可用时，当前会话仍可调整每页数量。
    }
  }
  return { input, size, set, defaultSize }
}

export const telegramRecordPageSize = createPreference('telegram')
export const telegramPastMessagesPageSize = createPreference('telegram_past_messages', 50)
export const discordRecordPageSize = createPreference('discord')
export const twitterRecordPageSize = createPreference('twitter')
export const twitterPastPostsPageSize = createPreference('twitter_past_posts', 50)
export const kolCallsPageSize = createPreference('kol_calls')
export const kolStatsPageSize = createPreference('kol_stats', 10)
