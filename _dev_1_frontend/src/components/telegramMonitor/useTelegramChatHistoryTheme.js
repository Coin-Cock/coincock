import { computed, ref } from 'vue'
import { getNextTheme, useBaseData } from '@/composables/app/useBaseData'

const STORAGE_KEY = 'telegram-monitor-chat-history-theme'
const THEMES = ['dark', 'light', 'hyperliquid']

function readThemeOverride() {
  try {
    const saved = localStorage.getItem(STORAGE_KEY)
    return THEMES.includes(saved) ? saved : null
  } catch {
    return null
  }
}

export function useTelegramChatHistoryTheme() {
  const { currentTheme } = useBaseData()
  const override = ref(readThemeOverride())
  const chatHistoryTheme = computed(() => override.value ?? currentTheme.value)

  function cycleChatHistoryTheme() {
    override.value = getNextTheme(chatHistoryTheme.value)
    try {
      localStorage.setItem(STORAGE_KEY, override.value)
    } catch {
      // 本地存储不可用时，仍可在当前页面切换主题。
    }
  }

  return { chatHistoryTheme, cycleChatHistoryTheme }
}
