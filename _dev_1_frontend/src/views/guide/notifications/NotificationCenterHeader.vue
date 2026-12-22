<script setup>
import { ref } from 'vue'
import TelegramLogoIcon from '@/components/account/socialAccounts/TelegramLogoIcon.vue'
import DiscordCommunityIcon from '@/components/account/socialAccounts/DiscordCommunityIcon.vue'
import AlertApplePushSettings from '@/components/strategies/alert/notifications/AlertApplePushSettings.vue'
import AlertAndroidMonitorSettings from '@/components/strategies/alert/notifications/AlertAndroidMonitorSettings.vue'

defineProps({ markAllDisabled: Boolean })
const emit = defineEmits(['mark-all'])
const supportEmail = 'support@coincock.app'
const emailButton = ref(null)
const copyStatus = ref('')

async function copyEmail() {
  copyStatus.value = ''
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(supportEmail)
    } else {
      const range = document.createRange()
      const selection = window.getSelection()
      if (!selection) throw new Error('Clipboard unavailable')
      range.selectNodeContents(emailButton.value)
      selection.removeAllRanges()
      selection.addRange(range)
      try {
        if (!document.execCommand('copy')) throw new Error('Clipboard unavailable')
      } finally {
        selection.removeAllRanges()
      }
    }
    copyStatus.value = 'copied'
  } catch {
    copyStatus.value = 'copy_failed'
  }
}
</script>

<template>
  <header class="notice-header">
    <div class="notice-header__top">
      <h1 id="notification-center-title">{{ $t('ui.notification_center.title') }}</h1>
      <button type="button" class="notification-center__read-button" :disabled="markAllDisabled" @click="emit('mark-all')">
        {{ $t('ui.notification_center.mark_all_read') }}
      </button>
    </div>
    <AlertApplePushSettings />
    <AlertAndroidMonitorSettings />
    <div class="notice-header__bottom">
      <div class="notice-header__contact">
        <span>{{ $t('ui.notification_center.contact') }}</span>
        <button ref="emailButton" class="notice-header__email" type="button"
          :title="$t('ui.notification_center.copy_email')" @click="copyEmail">{{ supportEmail }}</button>
        <span v-if="copyStatus" class="notice-header__status" role="status">
          {{ $t(`ui.notification_center.${copyStatus}`) }}
        </span>
      </div>
      <div class="notice-header__links">
      <a href="https://t.me/coincock_app" target="_blank" rel="noopener noreferrer"
        :aria-label="$t('ui.twitter_recommendations.telegram')" :title="$t('ui.twitter_recommendations.telegram')">
        <TelegramLogoIcon />
      </a>
      <a class="notice-header__discord" href="https://discord.gg/H3ZWZ7kBwy" target="_blank" rel="noopener noreferrer"
        :aria-label="$t('ui.twitter_recommendations.discord')" :title="$t('ui.twitter_recommendations.discord')">
        <DiscordCommunityIcon />
      </a>
      <a href="https://github.com/Coin-Cock/coincock" target="_blank" rel="noopener noreferrer"
        :aria-label="$t('ui.notification_center.github')" :title="$t('ui.notification_center.github')">
        <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
          <path d="M10.226 17.284c-2.965-.36-5.054-2.493-5.054-5.256 0-1.123.404-2.336 1.078-3.144-.292-.741-.247-2.314.09-2.965.898-.112 2.111.36 2.83 1.01.853-.269 1.752-.404 2.853-.404 1.1 0 1.999.135 2.807.382.696-.629 1.932-1.1 2.83-.988.315.606.36 2.179.067 2.942.72.854 1.101 2 1.101 3.167 0 2.763-2.089 4.852-5.098 5.234.763.494 1.28 1.572 1.28 2.807v2.336c0 .674.561 1.056 1.235.786 4.066-1.55 7.255-5.615 7.255-10.646C23.5 6.188 18.334 1 11.978 1 5.62 1 .5 6.188.5 12.545c0 4.986 3.167 9.12 7.435 10.669.606.225 1.19-.18 1.19-.786V20.63a2.9 2.9 0 0 1-1.078.224c-1.483 0-2.359-.808-2.987-2.313-.247-.607-.517-.966-1.034-1.033-.27-.023-.359-.135-.359-.27 0-.27.45-.471.898-.471.652 0 1.213.404 1.797 1.235.45.651.921.943 1.483.943.561 0 .92-.202 1.437-.719.382-.381.674-.718.944-.943"/>
        </svg>
      </a>
      </div>
    </div>
  </header>
</template>

<style scoped>
.notice-header {
  display: grid;
  gap: 9px;
  padding: var(--notice-action-inset);
  padding-inline-start: var(--notice-content-inset);
  border: 1px solid var(--border-color);
  border-radius: 14px;
  background: linear-gradient(135deg, color-mix(in srgb, var(--text-primary) 4%, transparent), transparent 70%), var(--bg-card);
}

.notice-header__top, .notice-header__bottom, .notice-header__contact, .notice-header__links {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}

.notice-header__top { justify-content: space-between; align-items: start; }
.notice-header__bottom { justify-content: space-between; column-gap: 12px; }
.notice-header__contact { color: var(--text-secondary); font-size: 0.8rem; }
.notice-header__links { margin-inline-start: auto; flex: none; }
.notice-header h1 { margin: 0; font-size: clamp(1.35rem, 2.4vw, 1.75rem); font-weight: 750; line-height: 1.2; }

.notice-header__email {
  color: var(--text-primary);
  background: transparent;
  font: inherit;
  cursor: pointer;
  border: 0;
  padding: 2px 0;
}

.notice-header__email:hover { text-decoration: underline; }
.notice-header__status { color: var(--text-secondary); font-size: 0.75rem; }
.notice-header__links a { display: grid; place-items: center; width: 22px; height: 24px; color: var(--text-primary); }
.notice-header__links a:hover { opacity: 0.72; }
.notice-header__links a > * { width: 17px; height: 17px; }
.notice-header__links .notice-header__discord { color: #5865f2; }
</style>
