<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { TELEGRAM_MONITOR_LOGO_MASK_URL } from '@/components/telegramMonitor/telegramMonitorIcon'

const props = defineProps({
  taskId: { type: String, default: '' },
  alias: { type: String, default: '' },
  enabled: { type: Boolean, default: true },
  runtimeReady: { type: Boolean, default: false },
  collapsed: { type: Boolean, default: false },
  loading: { type: Boolean, default: false },
  settingsPending: { type: Boolean, default: false },
  aliasMaxLength: { type: Number, default: 32 },
})

const emit = defineEmits([
  'copy-id',
  'copy-task',
  'delete-task',
  'drag-start',
  'open-settings',
  'save-alias',
  'toggle-collapsed',
  'toggle-enabled',
])

const showAliasInput = ref(false)
const aliasInputValue = ref('')
const aliasInputRef = ref(null)

const normalizedTaskId = computed(() => String(props.taskId || '').trim())
const normalizedAlias = computed(() => String(props.alias || '').trim())
const hasAlias = computed(() => Boolean(normalizedAlias.value))
const identityText = computed(() =>
  normalizedAlias.value || (normalizedTaskId.value ? `ID: ${normalizedTaskId.value}` : 'ID: --'),
)
const identityTooltip = computed(() =>
  normalizedTaskId.value ? `ID: ${normalizedTaskId.value}` : '',
)
const statusLabelKey = computed(() => {
  if (props.loading) return 'ui.formatters.text.loading'
  if (!props.enabled) return 'ui.app.text.telegram_monitor_task_state_disabled'
  return props.runtimeReady
    ? 'ui.app.text.telegram_monitor_task_state_enabled'
    : 'ui.formatters.text.pending'
})
const statusClass = computed(() => {
  if (props.loading) return 'loading'
  if (!props.enabled) return 'paused'
  return props.runtimeReady ? 'running' : 'pending'
})
const logoMaskStyle = computed(() => ({
  '--telegram-monitor-task-logo-mask': TELEGRAM_MONITOR_LOGO_MASK_URL,
}))

watch(
  () => props.alias,
  (value) => {
    if (!showAliasInput.value) aliasInputValue.value = String(value || '')
  },
)

const openAliasInput = async () => {
  aliasInputValue.value = normalizedAlias.value
  showAliasInput.value = true
  await nextTick()
  aliasInputRef.value?.focus?.()
  aliasInputRef.value?.select?.()
}

const closeAliasInput = () => {
  showAliasInput.value = false
  aliasInputValue.value = normalizedAlias.value
}

const saveAlias = () => {
  emit('save-alias', String(aliasInputValue.value || '').trim())
  showAliasInput.value = false
}
</script>

<template>
  <header
    class="telegram-monitor-task-card-header"
    :class="{ 'is-collapsed': collapsed, 'is-loading': loading }"
    @click="emit('toggle-collapsed')"
  >
    <div class="telegram-monitor-task-card-header__left">
      <button
        type="button"
        class="telegram-monitor-task-card-header__drag-zone"
        :aria-label="$t('ui.app.text.telegram_monitor_task_drag_label')"
        :data-position-stats-tooltip="$t('ui.app.text.telegram_monitor_task_drag_label')"
        @click.stop
        @pointerdown.stop.prevent="emit('drag-start', normalizedTaskId, $event)"
      >
        <span
          class="telegram-monitor-task-card-header__logo"
          :style="logoMaskStyle"
          aria-hidden="true"
        ></span>
        <span class="telegram-monitor-task-card-header__drag" aria-hidden="true">
          <span></span><span></span><span></span><span></span>
        </span>
      </button>
      <button
        type="button"
        class="telegram-monitor-task-card-header__icon-btn telegram-monitor-task-card-header__gear"
        :data-position-stats-tooltip="$t('ui.app.text.telegram_monitor_task_settings_button')"
        :disabled="loading || settingsPending"
        @click.stop="emit('open-settings')"
      >
        <svg
          xmlns="http://www.w3.org/2000/svg"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="2"
          stroke-linecap="round"
          stroke-linejoin="round"
          aria-hidden="true"
        >
          <circle cx="12" cy="12" r="3"></circle>
          <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z"></path>
        </svg>
      </button>
      <span class="telegram-monitor-task-card-header__type-tag">WATCH</span>
      <span
        class="telegram-monitor-task-card-header__status-tag"
        :class="statusClass"
      >
        {{ $t(statusLabelKey) }}
      </span>
      <div class="telegram-monitor-task-card-header__alias-wrap">
        <button
          type="button"
          class="telegram-monitor-task-card-header__icon-btn telegram-monitor-task-card-header__alias-btn"
          :data-position-stats-tooltip="$t('ui.app.text.telegram_monitor_task_alias_button')"
          :disabled="loading"
          @click.stop="openAliasInput"
        >
          <svg
            xmlns="http://www.w3.org/2000/svg"
            viewBox="0.09 0.09 23 23"
            fill="none"
            stroke="currentColor"
            stroke-width="1.8"
            stroke-linecap="round"
            stroke-linejoin="round"
            aria-hidden="true"
          >
            <path d="M20.59 13.41l-7.17 7.17a2 2 0 0 1-2.83 0L2 12V2h10l8.59 8.59a2 2 0 0 1 0 2.82z"></path>
            <line x1="7" y1="7" x2="7.01" y2="7"></line>
          </svg>
        </button>
        <div
          v-if="showAliasInput"
          class="telegram-monitor-task-card-header__alias-popup"
          @click.stop
          @keydown.esc.stop="closeAliasInput"
        >
          <input
            ref="aliasInputRef"
            v-model="aliasInputValue"
            class="telegram-monitor-task-card-header__alias-input"
            type="text"
            :placeholder="$t('ui.app.text.telegram_monitor_task_alias_placeholder')"
            :maxlength="aliasMaxLength"
            @keydown.enter.stop.prevent="saveAlias"
          />
          <button
            type="button"
            class="telegram-monitor-task-card-header__alias-confirm"
            @click.stop="saveAlias"
          >
            OK
          </button>
        </div>
      </div>
      <button
        type="button"
        class="telegram-monitor-task-card-header__icon-btn telegram-monitor-task-card-header__copy-btn"
        :data-position-stats-tooltip="$t('ui.app.text.telegram_monitor_task_copy_button')"
        :disabled="loading"
        @click.stop="emit('copy-task')"
      >
        <svg
          xmlns="http://www.w3.org/2000/svg"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="1.8"
          stroke-linecap="round"
          stroke-linejoin="round"
          aria-hidden="true"
        >
          <rect x="9" y="9" width="13" height="13" rx="2" ry="2"></rect>
          <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path>
        </svg>
      </button>
      <slot name="end-actions" />
    </div>
    <div class="telegram-monitor-task-card-header__right">
      <button
        type="button"
        class="telegram-monitor-task-card-header__identity"
        :class="[
          hasAlias ? 'is-alias' : 'is-id',
          { 'fake-identity-text': loading },
        ]"
        :data-position-stats-tooltip="identityTooltip"
        :disabled="loading"
        @click.stop="emit('copy-id')"
      >
        {{ loading ? $t('ui.task_card.text.fake') : identityText }}
      </button>
      <button
        type="button"
        class="telegram-monitor-task-card-header__action"
        :class="enabled ? 'is-pause' : 'is-start'"
        :disabled="loading"
        @click.stop="emit('toggle-enabled')"
      >
        {{ enabled ? $t('ui.app.text.telegram_monitor_task_disable_button') : $t('ui.app.text.telegram_monitor_task_enable_button') }}
      </button>
      <button
        type="button"
        class="telegram-monitor-task-card-header__action is-delete"
        :disabled="loading"
        @click.stop="emit('delete-task')"
      >
        {{ $t('ui.app.text.telegram_monitor_task_delete_button') }}
      </button>
    </div>
  </header>
</template>

<style scoped>
.telegram-monitor-task-card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  min-width: 0;
  padding: 5px 8px 5px 5px;
  border-bottom: 1px solid var(--border-color);
  border-top-left-radius: 8px;
  border-top-right-radius: 8px;
  background: var(--bg-header);
  cursor: pointer;
  user-select: none;
}

.telegram-monitor-task-card-header__left,
.telegram-monitor-task-card-header__right {
  display: flex;
  align-items: center;
  min-width: 0;
}

.telegram-monitor-task-card-header__left {
  gap: var(--task-card-drawer-icon-gap);
}

.telegram-monitor-task-card-header__right {
  gap: 4px;
  margin-left: auto;
}

.telegram-monitor-task-card-header__logo {
  display: inline-flex;
  flex: 0 0 auto;
  width: 19px;
  height: 19px;
  margin-left: 0;
  margin-right: 0;
  opacity: 0.96;
  background:
    linear-gradient(
      135deg,
      rgba(255, 255, 255, 0.96) 0%,
      rgba(214, 220, 228, 0.94) 24%,
      rgba(168, 176, 187, 0.9) 52%,
      rgba(116, 124, 136, 0.86) 76%,
      rgba(228, 233, 240, 0.9) 100%
    );
  -webkit-mask-image: var(--telegram-monitor-task-logo-mask);
  mask-image: var(--telegram-monitor-task-logo-mask);
  -webkit-mask-repeat: no-repeat;
  mask-repeat: no-repeat;
  -webkit-mask-position: center;
  mask-position: center;
  -webkit-mask-size: 88% auto;
  mask-size: 88% auto;
  filter:
    drop-shadow(0 0 0.55px rgba(255, 255, 255, 0.55))
    drop-shadow(0 1px 1px rgba(0, 0, 0, 0.58))
    drop-shadow(0 0 8px rgba(255, 255, 255, 0.08));
}

.telegram-monitor-task-card-header__drag-zone {
  display: inline-flex;
  align-items: center;
  gap: 0.5px;
  height: 20px;
  margin-left: -5px;
  padding: 0 0 0 5px;
  border: none;
  border-radius: 3px;
  background: transparent;
  color: var(--text-tertiary);
  cursor: grab;
  touch-action: none;
  user-select: none;
}

.telegram-monitor-task-card-header__drag-zone:active {
  cursor: grabbing;
}

.telegram-monitor-task-card-header__drag {
  display: grid;
  grid-template-columns: repeat(2, 4px);
  grid-template-rows: repeat(2, 4px);
  place-content: center;
  place-items: center;
  gap: 3px;
  width: 20px;
  height: 20px;
}

.telegram-monitor-task-card-header__drag span {
  display: block;
  width: 4px;
  height: 4px;
  border-radius: 999px;
  background: currentColor;
}

.telegram-monitor-task-card-header__icon-btn {
  margin-left: 0;
  padding: 0;
  border: none;
  background: transparent;
  color: var(--text-tertiary);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  flex: 0 0 auto;
  transition: all 0.2s ease;
}

.telegram-monitor-task-card-header__icon-btn svg {
  width: 100%;
  height: 100%;
}

.telegram-monitor-task-card-header__icon-btn:hover {
  color: var(--text-primary);
  transform: scale(1.1);
}

.telegram-monitor-task-card-header__icon-btn:disabled,
.telegram-monitor-task-card-header__action:disabled {
  cursor: wait;
  opacity: 0.55;
  transform: none;
}

.telegram-monitor-task-card-header__gear {
  width: 16px;
  height: 16px;
  margin-left: -2px;
  margin-right: 0;
}

.telegram-monitor-task-card-header__gear:hover {
  color: var(--accent-gold);
  transform: rotate(30deg);
}

.telegram-monitor-task-card-header__type-tag {
  box-sizing: border-box;
  display: inline-flex;
  align-items: center;
  height: 20px;
  padding: 2px 6px;
  border: 1px solid var(--border-color);
  border-radius: 3px;
  background: var(--bg-segment);
  color: var(--text-primary);
  font-size: 10px;
  font-weight: 700;
  line-height: 1;
  letter-spacing: 0.5px;
}

.telegram-monitor-task-card-header__status-tag {
  box-sizing: border-box;
  display: inline-flex;
  align-items: center;
  height: 18px;
  padding: 2px 6px;
  border-radius: 3px;
  font-size: 10px;
  font-weight: 700;
  line-height: 1;
  text-transform: uppercase;
  opacity: 0.9;
}

.telegram-monitor-task-card-header__status-tag.running {
  background: var(--accent-green);
  color: #fff;
}

.telegram-monitor-task-card-header__status-tag.paused {
  background: var(--status-paused-bg);
  color: var(--status-paused-color);
}

.telegram-monitor-task-card-header__status-tag.pending {
  background: #455a64;
  color: #fff;
}

.telegram-monitor-task-card-header__status-tag.loading {
  background: #607d8b;
  color: #fff;
  animation: pulse-opacity 1.5s infinite;
}

@keyframes pulse-opacity {
  0% {
    opacity: 1;
  }

  50% {
    opacity: 0.6;
  }

  100% {
    opacity: 1;
  }
}

.telegram-monitor-task-card-header__alias-wrap {
  position: relative;
  display: inline-flex;
  align-items: center;
  flex: 0 0 auto;
}

.telegram-monitor-task-card-header__alias-btn {
  position: relative;
  width: 13px;
  height: 13px;
}

.telegram-monitor-task-card-header__alias-btn::after {
  content: '';
  position: absolute;
  inset: -8px;
}

.telegram-monitor-task-card-header__alias-btn svg {
  width: 11px;
  height: 11px;
}

.telegram-monitor-task-card-header__copy-btn {
  position: relative;
  width: 13px;
  height: 13px;
  margin-inline-start: -2px;
}

.telegram-monitor-task-card-header__copy-btn::after {
  content: '';
  position: absolute;
  inset: -8px;
}

.telegram-monitor-task-card-header__copy-btn svg {
  width: 11px;
  height: 11px;
}

.telegram-monitor-task-card-header__alias-popup {
  position: absolute;
  top: 130%;
  left: 50%;
  z-index: 1400;
  display: flex;
  align-items: center;
  gap: 4px;
  min-width: 190px;
  padding: 4px;
  border: 1px solid var(--border-color);
  border-radius: 4px;
  background-color: #2b3139;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.3);
  transform: translateX(-50%);
}

.telegram-monitor-task-card-header__alias-popup::after {
  content: '';
  position: absolute;
  bottom: 100%;
  left: 50%;
  margin-left: -5px;
  border-width: 5px;
  border-style: solid;
  border-color: transparent transparent #2b3139 transparent;
}

.telegram-monitor-task-card-header__alias-input {
  width: 150px;
  padding: 2px 6px;
  border: 1px solid #474d57;
  border-radius: 2px;
  outline: none;
  background-color: #1e2329;
  color: var(--text-primary);
  font-size: 12px;
}

.telegram-monitor-task-card-header__alias-input:focus {
  border-color: var(--accent-gold);
}

.telegram-monitor-task-card-header__alias-confirm {
  min-width: 24px;
  padding: 2px 4px;
  border: 1px solid var(--border-color);
  border-radius: 2px;
  background-color: transparent;
  color: var(--text-secondary);
  font-size: 10px;
  line-height: 1.2;
  text-align: center;
  cursor: pointer;
  transition: all 0.2s;
}

.telegram-monitor-task-card-header__alias-confirm:hover {
  border-color: var(--accent-gold);
  color: var(--accent-gold);
}

.telegram-monitor-task-card-header__identity {
  max-width: 180px;
  margin-right: 6px;
  padding: 0;
  border: none;
  background: transparent;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
}

.telegram-monitor-task-card-header__identity.is-alias {
  padding: 1px 6px;
  border-radius: 4px;
  background: rgba(255, 255, 255, 0.05);
  color: var(--text-primary);
  font-size: 13px;
  font-weight: 600;
  letter-spacing: 0.5px;
}

.telegram-monitor-task-card-header__identity.is-id {
  color: var(--text-tertiary);
  font-family: monospace;
  font-size: 12px;
}

.telegram-monitor-task-card-header__identity.fake-identity-text.is-alias,
.telegram-monitor-task-card-header__identity.fake-identity-text.is-id {
  color: var(--accent-gold);
  cursor: default;
}

.telegram-monitor-task-card-header__identity:active {
  transform: translateY(1px);
}

.telegram-monitor-task-card-header__action {
  display: inline-flex;
  align-items: center;
  padding: 2px 8px;
  border: 1px solid currentColor;
  border-radius: 4px;
  background: none;
  font-size: 11px;
  line-height: 1.2;
  cursor: pointer;
  transition: all 0.2s;
}

.telegram-monitor-task-card-header__action.is-pause {
  color: #3390ec;
}

.telegram-monitor-task-card-header__action.is-pause:hover {
  border-color: #3390ec;
  background: #3390ec;
  color: #fff;
}

.telegram-monitor-task-card-header__action.is-start {
  color: var(--accent-green);
}

.telegram-monitor-task-card-header__action.is-start:hover {
  border-color: var(--accent-green);
  background: var(--accent-green);
  color: #fff;
}

.telegram-monitor-task-card-header__action.is-delete {
  color: var(--accent-red);
}

.telegram-monitor-task-card-header__action.is-delete:hover {
  border-color: var(--accent-red);
  background: var(--accent-red);
  color: #fff;
}

@media (max-width: 640px) {
  .telegram-monitor-task-card-header {
    align-items: flex-start;
    flex-direction: column;
  }

  .telegram-monitor-task-card-header__right {
    width: 100%;
  }

  .telegram-monitor-task-card-header__identity {
    max-width: none;
    flex: 1 1 auto;
    text-align: left;
  }
}
</style>
