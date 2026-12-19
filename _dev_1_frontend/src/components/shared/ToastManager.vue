<!-- src/components/common/ToastManager.vue -->
<script setup>
import { computed } from 'vue'
import { useToast } from '@/composables/shared/useToast'

const { toasts, removeToast, globalToastPosition } = useToast()

function activateToast(toast) {
  if (toast.onClick?.() !== false) removeToast(toast.id)
}

function handleToastKey(event, toast) {
  if (!toast.onClick || (event.key !== 'Enter' && event.key !== ' ')) return
  event.preventDefault()
  activateToast(toast)
}

const toastContainerClass = computed(() => {
  const normalizedPosition = String(globalToastPosition.value || 'BOTTOM_RIGHT')
    .trim()
    .toLowerCase()
    .replace(/_/g, '-')
  return `toast-container--${normalizedPosition}`
})
</script>

<template>
  <div class="toast-container" :class="toastContainerClass">
    <TransitionGroup name="toast-slide">
      <div
        v-for="toast in toasts"
        :key="toast.id"
        class="toast-card"
        :class="[toast.type, { small: toast.size === 'small' }]"
        @click="activateToast(toast)"
      >
        <!-- 图标区 -->
        <div class="toast-icon">
          <!-- Small Mode Icons -->
          <template v-if="toast.size === 'small'">
            <!-- Warning: Circle + ? -->
            <svg
              v-if="toast.type === 'warning'"
              xmlns="http://www.w3.org/2000/svg"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="2"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <circle cx="12" cy="12" r="10"></circle>
              <path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3"></path>
              <line x1="12" y1="17" x2="12.01" y2="17"></line>
            </svg>
            <!-- Error: Circle + X (Same as large error) -->
            <svg
              v-else-if="toast.type === 'error'"
              xmlns="http://www.w3.org/2000/svg"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="2"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <circle cx="12" cy="12" r="10"></circle>
              <line x1="15" y1="9" x2="9" y2="15"></line>
              <line x1="9" y1="9" x2="15" y2="15"></line>
            </svg>
            <!-- Success: Circle + Check -->
            <svg
              v-else-if="toast.type === 'success'"
              xmlns="http://www.w3.org/2000/svg"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="2"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <circle cx="12" cy="12" r="10"></circle>
              <polyline points="16 9 10 15 8 13"></polyline>
            </svg>
            <!-- Default -->
            <svg
              v-else
              xmlns="http://www.w3.org/2000/svg"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="2"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <circle cx="12" cy="12" r="10"></circle>
              <line x1="12" y1="16" x2="12" y2="12"></line>
              <line x1="12" y1="8" x2="12.01" y2="8"></line>
            </svg>
          </template>

          <!-- Normal Mode Icons -->
          <template v-else>
            <svg
              v-if="toast.type === 'warning'"
              xmlns="http://www.w3.org/2000/svg"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="2"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <path
                d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"
              ></path>
              <line x1="12" y1="9" x2="12" y2="13"></line>
              <line x1="12" y1="17" x2="12.01" y2="17"></line>
            </svg>
            <svg
              v-else-if="toast.type === 'error'"
              xmlns="http://www.w3.org/2000/svg"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="2"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <circle cx="12" cy="12" r="10"></circle>
              <line x1="15" y1="9" x2="9" y2="15"></line>
              <line x1="9" y1="9" x2="15" y2="15"></line>
            </svg>
            <svg
              v-else-if="toast.type === 'success'"
              xmlns="http://www.w3.org/2000/svg"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="2"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <polyline points="20 6 9 17 4 12"></polyline>
            </svg>
            <svg
              v-else
              xmlns="http://www.w3.org/2000/svg"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="2"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <circle cx="12" cy="12" r="10"></circle>
              <line x1="12" y1="16" x2="12" y2="12"></line>
              <line x1="12" y1="8" x2="12.01" y2="8"></line>
            </svg>
          </template>
        </div>

        <!-- 内容区 -->
        <div
          class="toast-content"
          :role="toast.onClick ? 'button' : undefined"
          :tabindex="toast.onClick ? 0 : undefined"
          @keydown.self="handleToastKey($event, toast)"
        >
          <template v-if="toast.plainText">
            <div class="toast-title">{{ toast.title }}</div>
            <div class="toast-message">{{ toast.message }}</div>
          </template>
          <template v-else>
            <div class="toast-title" v-html="toast.title"></div>
            <div class="toast-message" v-html="toast.message"></div>
          </template>
        </div>
        <button class="toast-close" type="button" :aria-label="$t('ui.authorization.close')" @click.stop="removeToast(toast.id)">
          <svg
            width="1em"
            height="1em"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="1.7"
            stroke-linecap="round"
            stroke-linejoin="round"
          >
            <line x1="18" y1="6" x2="6" y2="18"></line>
            <line x1="6" y1="6" x2="18" y2="18"></line>
          </svg>
        </button>
        <!-- 进度条 -->
        <!-- @animationend: 只有当动画自然播放结束时才销毁 -->
        <div
          v-if="toast.duration > 0"
          class="progress-bar"
          :style="{ animationDuration: toast.duration + 'ms' }"
          @animationend="removeToast(toast.id)"
        ></div>
      </div>
    </TransitionGroup>
  </div>
</template>

<style scoped>
.toast-container {
  position: fixed;
  z-index: 10000;
  display: flex;
  flex-direction: column;
  gap: 12px;
  pointer-events: none;
}

.toast-container--bottom-right {
  right: 24px;
  bottom: 24px;
  align-items: flex-end;
}

.toast-container--top-right {
  right: 24px;
  top: 24px;
  align-items: flex-end;
}

.toast-container--bottom-left {
  left: 24px;
  bottom: 24px;
  align-items: flex-start;
}

.toast-container--top-left {
  left: 24px;
  top: 24px;
  align-items: flex-start;
}

.toast-card {
  pointer-events: auto;
  width: 320px;
  background-color: var(--bg-card);
  border: 1px solid var(--border-color);
  border-radius: 6px;
  padding: 16px;
  padding-bottom: 20px;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.2);
  display: flex;
  align-items: flex-start;
  gap: 12px; /* Default gap for normal toasts */
  cursor: pointer;
  position: relative;
  overflow: hidden;
  backdrop-filter: blur(10px);
  transition:
    transform 0.2s,
    opacity 0.2s;
}

.toast-card:hover {
  transform: translateY(-2px);
  box-shadow: 0 12px 32px rgba(0, 0, 0, 0.3);
}

/* === [核心] 悬停时暂停所有动画 (包括进度条) === */
.toast-card:hover .progress-bar {
  animation-play-state: paused;
}

.toast-icon {
  flex-shrink: 0;
  width: 20px;
  height: 20px;
  margin-top: 2px;
}

.toast-icon svg {
  width: 100%;
  height: 100%;
}

.toast-content {
  flex: 1;
  min-width: 0;
}

.toast-title {
  font-size: 14px;
  font-weight: 600;
  color: var(--text-primary);
  margin-bottom: 4px;
  line-height: 1.4;
}

.toast-message {
  font-size: 12px;
  color: var(--text-secondary);
  line-height: 1.5;
  white-space: pre-line;
  overflow-wrap: anywhere;
}

.toast-close {
  position: absolute;
  top: 6px;
  right: 8px;
  font-size: 20px;
  color: var(--text-tertiary);
  cursor: pointer;
  line-height: 1;
  padding: 0 4px;
  border: 0;
  background: transparent;
  transition: all 0.2s ease;
  z-index: 5;
  font-family: Arial, sans-serif; /* 确保 × 显示为标准的叉号 */
}

.toast-close:hover {
  color: var(--text-primary);
  transform: scale(1.1);
  text-shadow: 0 0 5px rgba(255, 255, 255, 0.3);
}

/* === 进度条 === */
.progress-bar {
  position: absolute;
  bottom: 0;
  left: 0;
  height: 3px; /* 稍微加粗一点点，显得更有质感 */
  background-color: var(--accent-gold);
  width: 100%;
  animation-name: shrink;
  animation-timing-function: linear;
  animation-fill-mode: forwards;
  opacity: 0.8;
}

/* === 颜色变体 === */
.toast-card.warning .toast-icon {
  color: var(--accent-gold);
}
.toast-card.warning .progress-bar {
  background-color: var(--accent-gold);
}

.toast-card.error .toast-icon {
  color: var(--accent-red);
}
.toast-card.error .progress-bar {
  background-color: var(--accent-red);
}
.toast-card.error {
  border-left: 3px solid var(--accent-red);
}

.toast-card.success .toast-icon {
  color: var(--accent-green);
}
.toast-card.success .progress-bar {
  background-color: var(--accent-green);
}

/* Hyperliquid 主题专属微调 */
[data-theme='hyperliquid'] .toast-card {
  border: 1px solid var(--border-color);
  background-color: rgba(27, 36, 41, 0.95);
}

@keyframes shrink {
  from {
    width: 100%;
  }
  to {
    width: 0%;
  }
}

/* === 进出场动画 === */
.toast-slide-enter-active,
.toast-slide-leave-active {
  transition: all 0.4s cubic-bezier(0.25, 0.8, 0.25, 1);
}
.toast-slide-enter-from {
  opacity: 0;
  transform: translateX(30px) scale(0.9);
}
.toast-slide-leave-to {
  opacity: 0;
  transform: translateX(30px) scale(0.9);
}

/* === Small Size Variant === */
.toast-card.small {
  padding: 8px 16px;
  width: auto;
  min-width: 167px;
  max-width: 320px;
  align-items: center;
  border-radius: 12px; /* Slightly sharper radius to match Binance reference */
  min-height: 45px;
  background-color: #333333;
  border-color: #333333;
  gap: 8px; /* [1] 减小图标和文字间距 (原12px -> 8px) */
}

.toast-card.small .toast-icon {
  width: 19px;
  height: 19px;
  margin-top: 0;
  margin-left: -4px;
  margin-right: -4px;
}

.toast-card.small .toast-title {
  margin-bottom: 0;
  font-size: 14px; /* Slight increase for readability */
  font-weight: 400; /* [2] 取消加粗 (600 -> 400) */
  color: #ffffff; /* Ensure good contrast on dark bg */
}

.toast-card.small .toast-message {
  margin-top: 0;
  font-size: 12px;
  font-weight: 400;
}

/* [3] 小窗图标颜色微调 (更老/深沉一点) */
.toast-card.small.success .toast-icon {
  color: var(--accent-green);
}
.toast-card.small.error .toast-icon {
  color: var(--accent-red);
}
.toast-card.small.warning .toast-icon {
  color: #f0b90b; /* Binance-like Yellow/Gold */
}

.toast-card.small .toast-close {
  display: flex;
  align-items: center;
  position: static;
  order: 10;
  margin-left: 12px; /* Pull it slightly away */
  font-size: 22px; /* [4] 放大叉号 (18px -> 24px) */
  color: #7c7c7c; /* Muted close icon color */
  line-height: 0.8; /* Fix vertical alignment */
  margin-right: -8px;
}

.toast-card.small .toast-close:hover {
  color: #eaeaea;
  transform: none; /* Remove scale effect for cleaner feel */
  text-shadow: none;
}

.toast-card.small .progress-bar {
  display: none;
}
</style>
