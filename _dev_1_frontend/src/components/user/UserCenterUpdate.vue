<script setup>
import { computed, onActivated, onMounted, onUnmounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { isDesktopFrontendUpdate, useSoftwareUpdate } from '@/composables/app/useSoftwareUpdate'
import { systemPowerLocked } from '@/composables/app/systemPowerState'
import { authorizationState } from '@/services/api/connection'
import { isAppleWebBuild } from '@/services/api/clientPlatform'

const { t } = useI18n()
const emit = defineEmits(['preview'])
const { job, plan, desktop, checking, busy, check, download, discard, openMobileDownload } = useSoftwareUpdate()
const dots = ref('.')
const error = ref(null)
const downloaded = computed(() => job.value?.status === 'downloaded' &&
  (!job.value.apple_web || isAppleWebBuild) &&
  (!isDesktopFrontendUpdate(job.value) || desktop.value?.downloaded))
const installing = computed(() => ['installing', 'restarting', 'awaiting_frontend', 'rolling_back'].includes(job.value?.status))
const available = computed(() => plan.value?.available && plan.value?.enabled)
const different = computed(() => plan.value?.latest && plan.value.latest !== plan.value.current)

const message = (key, values) => t(`ui.software_update.${key}`, values)
const type = (source) => source.frontend && source.backend ? 'combined'
  : source.backend ? 'backend' : source.frontend ? 'frontend' : 'metadata'
const params = computed(() => ({
  version: plan.value?.latest,
  type: plan.value?.apple_web && !plan.value.backend
    ? message('frontend')
    : type(plan.value ?? {}) === 'metadata'
      ? message('metadata')
      : message('restart_type', { type: message(type(plan.value)) }),
}))

async function act(action) {
  error.value = null
  try {
    await action()
  } catch (cause) {
    const code = cause?.response?.data?.detail?.code ?? cause
    error.value = code === 'UPDATE_INSTALL_LOCATION' ? 'install_location'
      : code === 'UPDATE_ANDROID_INSTALL_PERMISSION' ? 'mobile_android_permission'
        : code === 'UPDATE_SIGNATURE_INVALID' ? 'invalid_signature'
          : code === 'UPDATE_RELEASE_DOWNGRADE' ? 'release_downgrade' : 'failed'
  }
}

function refresh() {
  if (authorizationState.value === 'authorized' && !systemPowerLocked.value) void act(check)
}

function confirmDiscard() {
  if (!downloaded.value || busy.value || systemPowerLocked.value) return
  const current = job.value
  const components = [current.frontend && message('frontend_component'), current.backend && message('backend_component')].filter(Boolean)
  const lines = [message('discard_confirm'), message('discard_components', { components: components.join(' ') })]
  if (current.frontend) lines.push(message('frontend_directory', {
    directory: current.apple_web ? current.frontend_directory : desktop.value?.directory ?? '',
  }))
  if (current.backend) lines.push(message('backend_directory', { directory: current.backend_directory }))
  if (!window.confirm(lines.join('\n'))) return
  void act(discard)
}

let interval
onMounted(() => {
  refresh()
  interval = window.setInterval(() => {
    dots.value = dots.value.length === 3 ? '.' : `${dots.value}.`
  }, 420)
})
onActivated(refresh)
onUnmounted(() => window.clearInterval(interval))
watch([authorizationState, systemPowerLocked], refresh)
</script>

<template>
  <div class="user-center-update" :aria-busy="checking || busy || installing">
    <template v-if="downloaded">
      <span>{{ message('pending_version') }}</span>
      <span class="user-center-update__new">v{{ job.version }}</span>
      <button type="button" class="update-text-action" :disabled="busy || systemPowerLocked" @click="emit('preview', job)">
        {{ message('install_update') }}
      </button>
      <button
        type="button"
        class="user-center-update__discard"
        :aria-label="message('discard_button')"
        :title="message('discard_button')"
        :disabled="busy || systemPowerLocked"
        @click="confirmDiscard"
      >
        <svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.5">
          <path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 10v7m4-7v7" />
        </svg>
      </button>
    </template>
    <template v-else>
      <button
        type="button"
        class="user-center-update__check"
        :disabled="checking || busy || installing || systemPowerLocked || authorizationState !== 'authorized'"
        @click="refresh"
      >{{ message('latest_version') }}</button>
      <span class="user-center-update__version" :class="{ 'user-center-update__new': different && !checking }">
        {{ checking ? dots : plan?.latest ? `v${plan.latest}` : t('ui.authorization.unknown') }}
      </span>
      <span v-if="installing">{{ message('installing') }}</span>
      <span v-else-if="job?.status === 'downloading' || (busy && !checking)">{{ message('downloading') }}</span>
      <button
        v-else-if="available"
        type="button"
        class="update-text-action"
        :disabled="checking || systemPowerLocked"
        :title="message('download_tip', params)"
        @click="act(download)"
      >{{ message('download_button') }}</button>
    </template>
    <button
      v-if="plan?.mobile_update && !checking"
      type="button"
      class="update-text-action"
      :disabled="busy"
      :title="message('mobile_android_install')"
      @click="act(openMobileDownload)"
    >{{ message('mobile_download', { platform: message(plan.mobile_update.platform), version: plan.latest }) }}</button>
    <span v-if="error || job?.status === 'failed'" class="user-center-update__error" role="status">{{ message(error ?? 'failed') }}</span>
  </div>
</template>

<style scoped>
.user-center-update {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: 7px;
  margin-inline-start: auto;
  color: var(--text-secondary);
}

.user-center-update__version {
  min-width: 2ch;
}

.user-center-update .user-center-update__check,
.user-center-update .user-center-update__discard {
  padding: 0;
  border: 0;
  background: none;
  font: inherit;
}

.user-center-update__check {
  color: var(--accent-primary);
  text-decoration: underline dashed;
  text-underline-offset: 3px;
}

.user-center-update__discard {
  color: var(--text-secondary);
}

.user-center-update__discard svg {
  display: block;
  width: 16px;
  height: 16px;
}

.user-center-update button:disabled {
  opacity: 0.55;
}

.user-center-update__new {
  color: var(--accent-green);
}

.user-center-update__error {
  color: var(--accent-red);
}
</style>
