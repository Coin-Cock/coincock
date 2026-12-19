<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { tGlobal } from '@/i18n'
import PlanSettingsBase, { SettingsSaveFooter } from '@/components/plans/base/Base_PlanSettings.vue'
import CustomSelect from '@/components/shared/CustomSelect.vue'
import AvatarRemoveButton from '@/components/shared/AvatarRemoveButton.vue'
import { useHotkeys } from './useHotkeys'
import { HOTKEY_PAGES } from './hotkeyPages'
import { formatHotkey, hotkeyInitials, isHotkeyNameValid, readHotkey } from './hotkeyRules'
import { resolveStrategyTypeDisplayLabel } from '@/composables/user/useTradingPanelTabCustomNames'

const emit = defineEmits(['configure-task'])
const { settings, draft, busy, deletingId, error, save, remove, resetDraft, recording } =
  useHotkeys()
const imageInput = ref(null)
const imageLoading = ref(false)
const typeOptions = computed(() =>
  settings.value.functions.map((value) => ({ value, label: tGlobal(`ui.hotkeys.type_${value}`) })),
)
const pageOptions = computed(() =>
  HOTKEY_PAGES.map((page) => ({
    value: page.value,
    label: page.parentKey
      ? tGlobal('ui.hotkeys.page_path', {
          page: tGlobal(page.parentKey),
          section: tGlobal(page.labelKey),
        })
      : tGlobal(page.labelKey),
  })),
)
const valid = computed(
  () =>
    draft.value &&
    isHotkeyNameValid(draft.value.name) &&
    settings.value.functions.includes(draft.value.type) &&
    (draft.value.type === 'page'
      ? HOTKEY_PAGES.some((page) => page.value === draft.value.page)
      : !!draft.value.task),
)
const changeType = () => {
  error.value = ''
}
const configuredTaskName = computed(() =>
  draft.value.task ? resolveStrategyTypeDisplayLabel(draft.value.task.strategy_name) : '',
)
const handleTaskConfigClick = () => {
  emit('configure-task')
}
const removeImage = () => {
  if (busy.value || imageLoading.value || !draft.value?.image) return
  if (window.confirm(tGlobal('ui.hotkeys.image_remove_confirm'))) draft.value.image = ''
}
const uploadImage = async (event) => {
  const file = event.target.files?.[0]
  if (!file) return
  event.target.value = ''
  if (
    !['image/png', 'image/jpeg', 'image/webp'].includes(file.type) ||
    file.size > 8 * 1024 * 1024
  ) {
    error.value = tGlobal('ui.hotkeys.image_invalid')
    return
  }
  imageLoading.value = true
  const editing = draft.value
  try {
    const bitmap = await createImageBitmap(file)
    const canvas = document.createElement('canvas')
    canvas.width = 128
    canvas.height = 128
    const side = Math.min(bitmap.width, bitmap.height)
    canvas
      .getContext('2d')
      .drawImage(
        bitmap,
        (bitmap.width - side) / 2,
        (bitmap.height - side) / 2,
        side,
        side,
        0,
        0,
        128,
        128,
      )
    bitmap.close()
    if (draft.value === editing) draft.value.image = canvas.toDataURL('image/png')
  } catch {
    error.value = tGlobal('ui.hotkeys.image_invalid')
  } finally {
    imageLoading.value = false
  }
}
const stopRecording = () => {
  recording.value = false
}
const recordKey = (event) => {
  if (!recording.value || document.querySelector('dialog:modal')) return
  event.preventDefault()
  event.stopImmediatePropagation()
  if (['Control', 'Alt', 'Shift'].includes(event.key)) return
  const value = readHotkey(event)
  if (value) draft.value.hotkey = value
  stopRecording()
}
onMounted(() => {
  window.addEventListener('keydown', recordKey, true)
  window.addEventListener('blur', stopRecording)
  document.addEventListener('visibilitychange', stopRecording)
})
onBeforeUnmount(() => {
  stopRecording()
  window.removeEventListener('keydown', recordKey, true)
  window.removeEventListener('blur', stopRecording)
  document.removeEventListener('visibilitychange', stopRecording)
})
</script>

<template>
  <Teleport to="body">
    <PlanSettingsBase
      class="hotkey-config-modal"
      :title="$t('ui.hotkeys.config')"
      @close="!busy && resetDraft()"
    >
      <template #title>
        <div class="hotkey-config-title">
          <h3>{{ $t('ui.hotkeys.config') }}</h3>
          <button
            type="button"
            class="hotkey-enabled-toggle"
            :class="{ 'is-enabled': draft.enabled }"
            :disabled="busy"
            :aria-label="$t('ui.hotkeys.initial')"
            :aria-pressed="draft.enabled"
            @mousedown.stop
            @click="draft.enabled = !draft.enabled"
          >
            <span class="hotkey-enabled-knob"></span>
          </button>
        </div>
      </template>
      <template #actions>
        <div class="hotkey-config-actions" @mousedown.stop>
          <button
            v-if="draft.id"
            type="button"
            class="modal-action-btn cancel"
            :disabled="busy"
            :aria-busy="deletingId === draft.id"
            @click="remove(draft)"
          >
            {{ $t('ui.hotkeys.delete') }}
          </button>
          <button
            type="button"
            class="modal-action-btn cancel"
            :disabled="busy"
            @click="resetDraft"
          >
            {{ $t('plan.base_plan_settings.text.cancel') }}
          </button>
        </div>
      </template>
      <div class="hotkey-identity">
        <div class="hotkey-avatar">
          <button
            type="button"
            class="hotkey-avatar-select"
            :disabled="imageLoading || busy"
            :aria-label="$t('ui.hotkeys.image')"
            @click="imageInput.click()"
          >
            <img v-if="draft.image" :src="draft.image" alt="" /><span v-else>{{
              hotkeyInitials(draft.name) || '+'
            }}</span>
          </button>
          <AvatarRemoveButton
            v-if="draft.image"
            :disabled="imageLoading || busy"
            :aria-label="$t('ui.hotkeys.image_remove')"
            @click="removeImage"
          />
        </div>
        <input
          ref="imageInput"
          type="file"
          accept="image/png,image/jpeg,image/webp"
          hidden
          @change="uploadImage"
        />
        <div class="hotkey-identity-fields">
          <label
            ><span>{{ $t('ui.hotkeys.name') }}</span
            ><span class="input-wrapper hotkey-name-input"
              ><input v-model="draft.name" class="no-border" :disabled="busy" required /></span
          ></label>
          <label
            ><span>{{ $t('ui.hotkeys.hotkey') }}</span
            ><button
              type="button"
              class="hotkey-field"
              :class="{ 'hotkey-configured-value': draft.hotkey && !recording }"
              :disabled="busy"
              @click.stop="recording = true"
            >
              {{
                recording
                  ? $t('ui.hotkeys.recording')
                  : formatHotkey(draft.hotkey) || $t('ui.hotkeys.record')
              }}
            </button></label
          >
        </div>
      </div>
      <div class="hotkey-command-fields">
        <div>
          <label>{{ $t('ui.hotkeys.type') }}</label
          ><CustomSelect
            v-model="draft.type"
            :options="typeOptions"
            storage-key="trade_hotkey_type"
            :disabled="busy"
            @select="changeType"
          />
        </div>
        <div v-if="draft.type === 'page'">
          <label>{{ $t('ui.hotkeys.page') }}</label
          ><CustomSelect v-model="draft.page" :options="pageOptions" :disabled="busy" />
        </div>
        <div v-else-if="draft.type === 'task'">
          <label>{{ $t('ui.hotkeys.task') }}</label
          ><button
            type="button"
            class="hotkey-field"
            :class="{ 'hotkey-configured-value': draft.task }"
            :disabled="busy"
            @click="handleTaskConfigClick"
          >
            {{
              draft.task
                ? $t('ui.hotkeys.task_configured', { task: configuredTaskName })
                : $t('ui.hotkeys.task_configure')
            }}
          </button>
        </div>
      </div>
      <p v-if="error" class="hotkey-error" role="alert">{{ error }}</p>
      <div class="hotkey-config-footer">
        <span v-if="draft.id" class="id-text hotkey-config-id">{{
          $t('ui.hotkeys.config_id', { id: draft.id })
        }}</span>
        <SettingsSaveFooter :disabled="!valid || busy || imageLoading" @save="save" />
      </div>
    </PlanSettingsBase>
    <div
      v-if="recording"
      class="hotkey-recording-overlay"
      @pointerdown.prevent.stop="stopRecording"
    >
      <div>{{ $t('ui.hotkeys.record_instructions') }}</div>
    </div>
  </Teleport>
</template>

<style scoped>
.hotkey-config-modal {
  z-index: 10100;
}
.hotkey-config-modal :deep(.modal-content) {
  max-width: calc(100vw - 32px);
}
.hotkey-config-title {
  display: flex;
  align-items: center;
  gap: 12px;
}
.hotkey-config-actions {
  display: flex;
  align-items: center;
  gap: 6px;
}
.hotkey-config-footer {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 12px;
}
.hotkey-config-id {
  padding-bottom: 5px;
}
.hotkey-config-footer :deep(.modal-footer) {
  margin-left: auto;
}
.hotkey-enabled-toggle {
  position: relative;
  width: 28px;
  height: 15px;
  flex: 0 0 28px;
  padding: 0;
  border: none;
  border-radius: 999px;
  background: var(--bg-segment);
  box-shadow: inset 0 0 0 1px var(--border-color);
  cursor: pointer;
}
.hotkey-enabled-toggle.is-enabled {
  background: var(--accent-green);
}
.hotkey-enabled-knob {
  position: absolute;
  top: 2px;
  left: 2px;
  width: 11px;
  height: 11px;
  border-radius: 50%;
  background: #fff;
  opacity: 0.45;
  transition: transform 0.2s ease;
}
.is-enabled .hotkey-enabled-knob {
  transform: translateX(13px);
  opacity: 1;
}
.hotkey-identity {
  display: flex;
  gap: 20px;
  align-items: stretch;
}
.hotkey-avatar {
  position: relative;
  flex: 0 0 76.8px;
  width: 76.8px;
  height: 76.8px;
  border: 1px solid var(--border-color);
  background: var(--bg-input);
  border-radius: 50%;
  overflow: hidden;
  color: var(--text-primary);
}
.hotkey-avatar-select {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  display: grid;
  place-items: center;
  padding: 0;
  border: none;
  background: transparent;
  color: inherit;
  font-size: 24px;
  cursor: pointer;
}
.hotkey-avatar img {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.hotkey-identity-fields {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 20px;
  justify-content: space-between;
  min-width: 0;
}
.hotkey-identity-fields label {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 0;
}
.hotkey-identity-fields label > span:first-child {
  flex-shrink: 0;
  color: var(--text-secondary);
  font-size: 12px;
}
.hotkey-name-input {
  flex: 1;
  min-width: 0;
  height: 28px;
  padding: 0 8px;
}
.hotkey-name-input input.no-border {
  font-size: 12px;
}
.hotkey-field {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 100%;
  height: 28px;
  border: 1px solid var(--border-color);
  border-radius: 4px;
  background: var(--bg-input);
  color: var(--text-primary);
  font-size: 12px;
  cursor: pointer;
}
.hotkey-configured-value {
  font-family: var(--font-code-example);
  font-weight: 400;
  letter-spacing: normal;
}
.hotkey-command-fields {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
  margin-top: 16px;
}
.hotkey-command-fields label {
  display: block;
  margin-bottom: 8px;
  font-size: 12px;
  color: var(--text-secondary);
}
.hotkey-command-fields :deep(.custom-dropdown-container) {
  height: 28px;
}
.hotkey-command-fields :deep(.dropdown-item) {
  min-height: 30px;
  padding: 7px 10px;
  font-size: 12px;
}
.hotkey-command-fields :deep(.custom-dropdown-list) {
  max-height: 240px;
  overflow-y: auto;
}
.hotkey-command-fields :deep(.custom-select-trigger) {
  font-size: 12px;
  padding: 0 10px;
}
.hotkey-error {
  color: var(--accent-red);
  font-size: 12px;
}
.hotkey-recording-overlay {
  position: fixed;
  inset: 0;
  z-index: 10200;
  display: grid;
  place-items: center;
  background: rgb(0 0 0 / 75%);
  backdrop-filter: blur(8px);
}
.hotkey-recording-overlay > div {
  white-space: pre-line;
  text-align: left;
  font-size: clamp(30px, 4vw, 64px);
  line-height: 1.3;
  font-family: 'SourceHanSans', sans-serif;
  font-weight: 400;
  font-synthesis: none;
  color: transparent;
  -webkit-text-fill-color: transparent;
  -webkit-text-stroke: 0.65px #eee;
  pointer-events: none;
}
</style>
