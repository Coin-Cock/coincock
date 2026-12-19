<script setup>
import { computed } from 'vue'
import { sanitizeFloatingPointArtifactText } from '@/utils/plainNumberText'
import { formatTimeInAppTimeZone } from '@/utils/appDateTime'
import { getAlertTaskBannerClass } from '@/components/strategies/alert/alertTaskBanner'
import { isInfoMessage, isWarningMessage } from './TaskCard_Banners.helpers'
import { getBackendI18nPayloadKey } from '@/i18n/backendI18nPayload'
import { tGlobal } from '@/i18n'
import { isWebhookMessageBanner } from '@/components/strategies/alert/objects/webhook/webhookDisplay'
import WebhookMessageBanners from './TaskCard_StrategyDetails/alert/WebhookMessageBanners.vue'

const props = defineProps({
  task: { type: Object, required: true },
  showPostFactoHint: { type: Boolean, default: false },
})

const taskErrorField = computed(() =>
  Object.hasOwn(props.task, 'terminal_banner') ? 'terminal_banner' : 'error',
)
const taskErrorBackendKey = computed(() => getBackendI18nPayloadKey(props.task, taskErrorField.value))
const taskError = computed(() => props.task[taskErrorField.value])

const bannerClass = computed(() => {
  const alertBannerClass = getAlertTaskBannerClass(props.task, taskErrorBackendKey.value)
  if (alertBannerClass) return alertBannerClass

  if (
    isInfoMessage(taskError.value, taskErrorBackendKey.value) ||
    (props.task?.status === 'PARTIAL' && props.task?.params?.action === 'CLOSE')
  ) {
    return 'info-message'
  }
  if (
    props.task?.status === 'SETTLING' ||
    (props.task?.status === 'PARTIAL' && props.task?.params?.action !== 'CLOSE') ||
    isWarningMessage(taskError.value, taskErrorBackendKey.value)
  ) {
    return 'warning-message'
  }
  return 'error-message'
})

const bannerPrefix = computed(() => {
  if (bannerClass.value === 'info-message') return 'ℹ️ '
  if (props.task?.status === 'SETTLING') return '⏳ '
  return '⚠️ '
})

const parseBannerTimestamp = (value) => {
  if (value === null || value === undefined || value === '') return null
  const numeric = Number(value)
  if (Number.isFinite(numeric) && numeric > 0) {
    return new Date(numeric > 1e12 ? numeric : numeric * 1000)
  }
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return null
  return date
}

const getTaskLastTriggerDate = (task) => {
  const rawTs =
    task?.realtime_stats?.last_trigger_ts ||
    task?.realtime_stats?.last_trigger_time ||
    task?.last_trigger_ts ||
    task?.last_trigger_time
  return parseBannerTimestamp(rawTs)
}

const formatTaskBannerTime = (text, task) => {
  const normalizedText = String(text || '')
  if (!/^(?:[⚡⏰]\s*)?\d{2}:\d{2}:\d{2}\s+/.test(normalizedText)) return text
  const triggerDate = getTaskLastTriggerDate(task)
  if (!triggerDate) return text
  const timeText = formatTimeInAppTimeZone(triggerDate, { fallback: '', includeSeconds: true })
  if (!timeText) return text
  return normalizedText.replace(/^((?:[⚡⏰]\s*)?)\d{2}:\d{2}:\d{2}(\s+)/, `$1${timeText}$2`)
}

const displayErrorText = computed(() =>
  formatTaskBannerTime(sanitizeFloatingPointArtifactText(taskError.value), props.task),
)

const insufficientFundsBannerStrategies = new Set(['signal', 'twap', 'twbp', 'pm_twap', 'pm_twbp'])
const insufficientFundsErrorKeys = new Set([
  'ui.backend.text.insufficient_funds',
  'ui.backend.text.order_failed_insufficient_funds',
  'ui.backend.text.order_failed_insufficient_balance',
  'ui.backend.text.order_failed_insufficient_margin',
  'ui.backend.text.pm_insufficient_position_or_allowance',
  'ui.backend.text.pm_signal_insufficient_funds_continue',
  'ui.backend.text.pm_signal_partial_insufficient_funds',
])

const insufficientFundsMissCount = computed(() => {
  if (!insufficientFundsBannerStrategies.has(String(props.task?.strategy_name || '').trim())) return 0
  const numericValue = Number(props.task?.realtime_stats?.insufficient_funds_miss_count)
  return Number.isFinite(numericValue) ? Math.max(0, Math.trunc(numericValue)) : 0
})

const isInsufficientFundsErrorText = (text) => {
  const normalizedText = String(text || '').trim().toLowerCase()
  if (!normalizedText) return false
  const translatedFragments = [
    tGlobal('ui.backend.text.insufficient_funds'),
    tGlobal('ui.backend.text.order_failed_insufficient_funds'),
    tGlobal('ui.backend.text.pm_signal_partial_insufficient_funds'),
  ]
    .map((item) => String(item || '').trim().toLowerCase())
    .filter(Boolean)

  return (
    translatedFragments.some((item) => normalizedText.includes(item)) ||
    normalizedText.includes('余额不足') ||
    normalizedText.includes('资金不足') ||
    normalizedText.includes('保证金不足') ||
    normalizedText.includes('insufficient balance') ||
    normalizedText.includes('insufficient funds') ||
    normalizedText.includes('insufficient margin') ||
    normalizedText.includes('not enough balance')
  )
}

const isInsufficientFundsError = computed(() => {
  const errorKey = taskErrorBackendKey.value
  if (insufficientFundsErrorKeys.has(errorKey)) return true
  const statsErrorKey = getBackendI18nPayloadKey(
    props.task?.realtime_stats,
    'last_insufficient_funds_error',
  )
  if (statsErrorKey && errorKey === statsErrorKey) return true
  return isInsufficientFundsErrorText(taskError.value)
})

const shouldShowHlRateLimitBanner = computed(() =>
  Boolean(
    props.task?.hlRateLimited ||
      props.task?.hl_rate_limited ||
      props.task?.realtime_stats?.hl_rate_limited ||
      props.task?.realtime_stats?.hlRateLimited,
  ),
)

const shouldShowErrorBanner = computed(
  () =>
    Boolean(taskError.value) &&
    !isWebhookMessageBanner(props.task, taskErrorBackendKey.value) &&
    !(insufficientFundsMissCount.value > 0 && isInsufficientFundsError.value),
)
</script>

<template>
  <div v-if="showPostFactoHint" class="hl-warning-box yellow-mode">
    <span class="info-icon">⚠️</span>
    <span>{{
      $t(
        'ui.task_card.text.hyperliquid_one_way_mode_position_opening_actually_gives_priority_closing_original_reverse_position',
      )
    }}</span>
  </div>

  <div v-if="shouldShowHlRateLimitBanner" class="hl-rate-limit-message">
    <span>⚠️ </span>
    {{ $t('ui.task_card.text.hl_rate_limit_order_cancel_risk') }}
  </div>

  <WebhookMessageBanners :task="task" />

  <div v-if="shouldShowErrorBanner" :class="bannerClass">
    <span>{{ bannerPrefix }}</span>
    {{ displayErrorText }}
  </div>

  <div v-if="insufficientFundsMissCount > 0" class="warning-message">
    <span>⚠️ </span>
    {{ $t('ui.task_card.text.insufficient_funds_skipped_order_count', { p0: insufficientFundsMissCount }) }}
  </div>
</template>

<style scoped src="@/assets/styles/tasklist.css"></style>
