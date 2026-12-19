<script setup>
import { computed, onActivated, onDeactivated, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import PlanSettingsBase from '@/components/plans/base/Base_PlanSettings.vue'
import ReleaseNotes from '@/components/shared/ReleaseNotes.vue'
import UpdateConfirmation from '@/components/user/UpdateConfirmation.vue'
import { useSoftwareUpdate } from '@/composables/app/useSoftwareUpdate'
import { systemPowerLocked } from '@/composables/app/systemPowerState'

const props = defineProps({ job: { type: Object, required: true } })
const emit = defineEmits(['close'])
const { t } = useI18n()
const { busy, loadPreview, install } = useSoftwareUpdate()
const active = ref(true)
const closeButton = ref(null)
const preview = ref(null)
const loading = ref(false)
const error = ref(null)
const confirming = ref(false)
const type = computed(() => props.job.backend
  ? (props.job.frontend ? 'combined' : 'backend')
  : (props.job.frontend ? 'frontend' : 'metadata'),
)
const text = (key, params) => t(`ui.software_update.${key}`, params)

async function load() {
  loading.value = true
  error.value = null
  try {
    preview.value = await loadPreview(props.job.id)
  } catch {
    error.value = 'preview_failed'
  } finally {
    loading.value = false
  }
}

async function confirmInstall() {
  confirming.value = false
  if (!preview.value || busy.value || systemPowerLocked.value) return
  error.value = null
  try {
    await install(props.job.id)
  } catch (cause) {
    error.value = cause === 'UPDATE_INSTALL_LOCATION' ? 'install_location' : 'failed'
  }
}

onMounted(() => {
  closeButton.value?.focus()
  void load()
})
onActivated(() => { active.value = true })
onDeactivated(() => {
  active.value = false
  confirming.value = false
})
</script>

<template>
  <Teleport to="body">
    <PlanSettingsBase
      v-show="active"
      class="update-install-preview"
      :title="text('preview_title')"
      :dim-background="false"
      role="dialog"
      :aria-label="text('preview_title')"
      @keydown.esc.stop="emit('close')"
    >
      <template #actions>
        <button ref="closeButton" type="button" class="modal-action-btn cancel" @click="emit('close')">
          {{ $t('plan.base_plan_settings.text.cancel') }}
        </button>
      </template>
      <div v-if="preview" class="update-install-preview__summary">
        <strong>{{ text('preview_versions', { current: preview.current, version: preview.release.version }) }}</strong>
        <span>{{ text('preview_type', { type: text(type) }) }}</span>
      </div>
      <div class="update-install-preview__scroll simple-scrollbar" :aria-busy="loading">
        <ReleaseNotes v-if="preview" :logs="preview.release.version_logs" />
        <p v-else-if="loading" role="status">{{ text('preview_loading') }}</p>
        <template v-else>
          <p role="status">{{ text('preview_failed') }}</p>
          <button type="button" @click="load">{{ $t('ui.authorization.retry') }}</button>
        </template>
      </div>
      <p v-if="error && preview" class="update-install-preview__error" role="status">{{ text(error) }}</p>
      <div class="modal-footer">
        <button
          type="button"
          class="update-text-action"
          :disabled="!preview || busy || systemPowerLocked"
          @click="confirming = true"
        >{{ text('install_update') }}</button>
      </div>
    </PlanSettingsBase>
  </Teleport>
  <UpdateConfirmation
    v-if="confirming"
    :title="text('install_confirm')"
    :description="text(`install_${type}`)"
    :action="text('install_update')"
    :disabled="busy || systemPowerLocked"
    @close="confirming = false"
    @confirm="confirmInstall"
  />
</template>

<style scoped>
.update-install-preview { pointer-events: none; }
.update-install-preview :deep(.modal-content) {
  pointer-events: auto;
  width: min(640px, calc(100vw - 32px));
  height: min(620px, calc(100dvh - 64px));
}
.update-install-preview :deep(.modal-body) {
  flex: 1;
  min-height: 0;
}
.update-install-preview :deep(.modal-footer) { padding-top: 8px; }
.update-install-preview__summary { display: grid; gap: 4px; }
.update-install-preview__scroll {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  overscroll-behavior: contain;
}
.update-install-preview__error { margin: 0; color: var(--accent-red); }
</style>
