// src/composables/useToast.js
import { ref } from 'vue'
import { tradingPanelPreferences } from '@/composables/user/tradingPanelPreferences'

const toasts = ref([])
const globalToastModes = tradingPanelPreferences.toastModes.model
const globalToastPosition = tradingPanelPreferences.toastPosition.model
const largeToastListExpanded = tradingPanelPreferences.largeToastListExpanded.model
const disabledLargeToasts = tradingPanelPreferences.disabledLargeToasts.model
const setLargeToastListExpanded = (value) => { largeToastListExpanded.value = value }
const setDisabledLargeToasts = (value) => { disabledLargeToasts.value = value }
let idCounter = 0

export function useToast() {
  /**
   * 添加通知
   * @param {Object} options
   * @param {string} options.title - 标题
   * @param {string} options.message - 内容
   * @param {string} options.type - 类型 (info, warning, error, success)
   * @param {number} options.duration - 持续时间 (毫秒)，默认 1000。传 0 则不自动关闭。
   * @param {string} options.size - 类型 (normal, small)
   * @param {string} options.preference - 大号浮窗对应的偏好项
   * @param {boolean} options.force - 是否忽略浮窗显示偏好
   * @param {boolean} options.plainText - 是否将标题和内容作为纯文本显示
   * @param {Function} options.onClick - 点击通知时调用
   */
  const addToast = ({
    title,
    message,
    type = 'info',
    duration,
    size = 'normal',
    preference,
    force = false,
    plainText = false,
    onClick,
  }) => {
    // 过滤逻辑
    if (size === 'small' && !force && !globalToastModes.value.includes('ORDER')) return
    if (size === 'normal' && !force) {
      if (!globalToastModes.value.includes('PROMPT')) return
      if (disabledLargeToasts.value.includes(preference)) return
    }

    // [独立计时逻辑]
    // 1. 如果用户未传 duration，则根据 size 决定默认时长 (小窗=2000ms, 大窗=1000ms)
    // 2. 如果用户传了 duration，则直接使用
    const defaultDuration = size === 'small' ? 2000 : 1000
    const finalDuration = duration !== undefined ? duration : defaultDuration

    const id = idCounter++
    const toast = { id, title, message, type, duration: finalDuration, size, plainText, onClick }
    toasts.value.push(toast)

    // [小窗独立计时器]
    // 小号弹窗不依赖 CSS 动画结束事件，而是拥有独立的 JS 计时器
    if (size === 'small' && finalDuration > 0) {
      setTimeout(() => {
        removeToast(id)
      }, finalDuration)
    }

    // [大窗] 继续依赖 UI 组件的 animationend 事件触发 removeToast
    return id
  }

  const removeToast = (id) => {
    const index = toasts.value.findIndex((t) => t.id === id)
    if (index !== -1) {
      toasts.value.splice(index, 1)
    }
  }

  return {
    toasts,
    globalToastModes,
    globalToastPosition,
    largeToastListExpanded,
    setLargeToastListExpanded,
    disabledLargeToasts,
    setDisabledLargeToasts,
    addToast,
    removeToast,
  }
}
