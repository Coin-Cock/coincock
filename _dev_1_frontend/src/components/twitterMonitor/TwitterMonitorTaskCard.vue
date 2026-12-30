<script setup>
import { computed } from 'vue'
import { TWITTER_ACCOUNT_LOGO_MASK_URL } from '@/components/account/socialAccounts/twitterLogoIcon'
import MonitorTaskKeywordField from '@/components/socialMedia/MonitorTaskKeywordField.vue'
import SocialMonitorTaskHeaderActions from '@/components/socialMedia/SocialMonitorTaskHeaderActions.vue'
import { updateTwitterMonitorTask } from './twitterMonitorTaskService'

const props = defineProps({
  task: { type: Object, required: true },
  focused: Boolean,
  disabled: Boolean,
  dragging: Boolean,
  collapsed: Boolean,
  dropBefore: Boolean,
  dropAfter: Boolean,
  activity: Boolean,
  optimistic: Boolean,
  editingAlias: Boolean,
  settingsSaving: Boolean,
  limitReached: Boolean,
  startBlocked: Boolean,
  toggling: Boolean,
  summary: { type: Object, default: null },
})

const alias = defineModel('alias', { type: String, required: true })
const emit = defineEmits([
  'drag-over', 'drop', 'drag-start', 'toggle-collapsed', 'open-settings', 'edit-alias',
  'cancel-alias', 'alias-input', 'save-alias', 'copy-to-form', 'copy-id', 'toggle-enabled',
  'delete', 'updated',
])

const taskId = computed(() => props.task.twitter_monitor_task_id)
const taskAlias = computed(() => String(props.task.twitter_task_alias || '').trim())
const identityTooltip = computed(() => taskId.value ? 'ID: ' + taskId.value : '')
const setAliasInput = (element) => emit('alias-input', element)
const twitterTaskLogoMaskStyle = Object.freeze({
  '--twitter-monitor-task-logo-mask': TWITTER_ACCOUNT_LOGO_MASK_URL,
})

const twitterTaskStatusLabels = {
  loading: 'ui.formatters.text.loading',
  paused: 'ui.app.text.telegram_monitor_task_state_disabled',
  failed: 'ui.formatters.text.failed',
  pending: 'ui.formatters.text.pending',
  running: 'ui.app.text.telegram_monitor_task_state_enabled',
}

const twitterTaskStatusHints = {
  pending: 'ui.app.text.twitter_monitor_task_status_pending_hint',
  failed: 'ui.app.text.twitter_monitor_task_status_failed_hint',
}

const statusClass = computed(() => {
  if (props.optimistic) return 'loading'
  if (props.task?.enabled === false) return 'paused'
  if (props.task?.twitter_task_runtime_status === 'failed') return 'failed'
  return props.task?.twitter_task_runtime_ready ? 'running' : 'pending'
})
</script>

<template>
  <article
    class="twitter-monitor-task-card"
    :data-twitter-monitor-task-id="taskId"
    :class="{
      'jump-highlight-outline': focused,
      'is-disabled': disabled,
      'is-dragging': dragging,
      'is-collapsed': collapsed,
      'has-drop-before': dropBefore,
      'has-drop-after': dropAfter,
    }"
    @dragover.stop.prevent="emit('drag-over', $event)"
    @drop.stop.prevent="emit('drop', $event)"
  >
    <header
      class="twitter-monitor-task-card-header"
      :class="{ 'is-collapsed': props.collapsed }"
      @click="emit('toggle-collapsed')"
    >
      <div class="twitter-monitor-task-card-header__left">
        <button
          type="button"
          class="twitter-monitor-task-card-header__drag-zone"
          :aria-label="$t('ui.app.text.telegram_monitor_task_drag_label')"
          :data-position-stats-tooltip="$t('ui.app.text.telegram_monitor_task_drag_label')"
          :disabled="props.optimistic"
          @click.stop
          @pointerdown.stop.prevent="emit('drag-start', $event)"
        >
          <span
            class="twitter-monitor-task-card-header__logo"
            :style="twitterTaskLogoMaskStyle"
            aria-hidden="true"
          ></span>
          <span class="twitter-monitor-task-card-header__drag" aria-hidden="true">
            <span></span><span></span><span></span><span></span>
          </span>
        </button>
        <button
          type="button"
          class="twitter-monitor-task-card-header__icon-btn twitter-monitor-task-card-header__gear"
          :class="{ 'add-slot-hint-anchor': props.limitReached }"
          :data-position-stats-tooltip="$t('ui.app.text.telegram_monitor_task_settings_button')"
          :disabled="props.settingsSaving || props.optimistic"
          @click.stop="emit('open-settings')"
        >
          <span v-if="props.limitReached" class="exclamation-icon">!</span>
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <circle cx="12" cy="12" r="3"></circle>
            <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z"></path>
          </svg>
        </button>
        <span class="twitter-monitor-task-card-header__type-tag">
          {{ $t(props.activity ? 'ui.app.text.twitter_monitor_task_type_activity' : 'ui.app.text.twitter_monitor_task_type_filtered') }}
        </span>
        <span
          class="twitter-monitor-task-card-header__status-tag"
          :class="statusClass"
          :title="twitterTaskStatusHints[statusClass] && $t(twitterTaskStatusHints[statusClass])"
        >
          {{ $t(twitterTaskStatusLabels[statusClass]) }}
        </span>
        <span
          v-if="props.task.twitter_task_remote_stop_pending"
          class="twitter-monitor-task-card-header__status-tag remote-stop"
          :title="$t('ui.app.text.twitter_monitor_remote_stop_pending_hint')"
        >
          {{ $t('ui.app.text.twitter_monitor_remote_stop_pending_label') }}
        </span>
        <div class="twitter-monitor-task-card-header__alias-wrap">
          <button
            type="button"
            class="twitter-monitor-task-card-header__icon-btn twitter-monitor-task-card-header__alias-btn"
            :data-position-stats-tooltip="$t('ui.app.text.telegram_monitor_task_alias_button')"
            :disabled="props.optimistic"
            @click.stop="emit('edit-alias')"
          >
            <svg viewBox="0.09 0.09 23 23" aria-hidden="true">
              <path d="M20.59 13.41l-7.17 7.17a2 2 0 0 1-2.83 0L2 12V2h10l8.59 8.59a2 2 0 0 1 0 2.82z"></path>
              <line x1="7" y1="7" x2="7.01" y2="7"></line>
            </svg>
          </button>
          <div
            v-if="props.editingAlias"
            class="twitter-monitor-task-card-header__alias-popup"
            @click.stop
            @keydown.esc.stop="emit('cancel-alias')"
          >
            <input
              :ref="setAliasInput"
              v-model="alias"
              class="twitter-monitor-task-card-header__alias-input"
              type="text"
              :placeholder="$t('ui.app.text.twitter_monitor_task_alias_placeholder')"
              maxlength="32"
              @keydown.enter.stop.prevent="emit('save-alias')"
            />
            <button
              type="button"
              class="twitter-monitor-task-card-header__alias-confirm"
              @click.stop="emit('save-alias')"
            >
              OK
            </button>
          </div>
        </div>
        <button
          type="button"
          class="twitter-monitor-task-card-header__icon-btn twitter-monitor-task-card-header__copy-btn"
          :data-position-stats-tooltip="$t('ui.app.text.telegram_monitor_task_copy_button')"
          @click.stop="emit('copy-to-form')"
        >
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <rect x="9" y="9" width="13" height="13" rx="2" ry="2"></rect>
            <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path>
          </svg>
        </button>
        <SocialMonitorTaskHeaderActions
          platform="twitter" :task="props.task" :save="updateTwitterMonitorTask"
          :disabled="props.optimistic" @updated="emit('updated', $event)"
        />
      </div>
      <div class="twitter-monitor-task-card-header__right">
        <button
          type="button"
          class="twitter-monitor-task-card-header__identity"
          :class="[
            taskAlias ? 'is-alias' : 'is-id',
            { 'fake-identity-text': props.optimistic },
          ]"
          :data-position-stats-tooltip="identityTooltip"
          :disabled="props.optimistic"
          @click.stop="emit('copy-id')"
        >
          {{ props.optimistic ? $t('ui.task_card.text.fake') : taskAlias || identityTooltip || 'ID: --' }}
        </button>
        <button
          type="button"
          class="twitter-monitor-task-card-header__action"
          :class="[
            props.task.enabled !== false ? 'is-pause' : 'is-start',
            {
              'is-limit-blocked': props.startBlocked,
              'is-pending': props.toggling,
            },
          ]"
          :data-position-stats-tooltip="$t(props.task.enabled !== false ? 'ui.app.text.telegram_monitor_task_disable_button' : 'ui.app.text.telegram_monitor_task_enable_button')"
          :disabled="props.optimistic || props.toggling"
          @click.stop="emit('toggle-enabled')"
        >
          {{ props.task.enabled !== false ? $t('ui.app.text.telegram_monitor_task_disable_button') : $t('ui.app.text.telegram_monitor_task_enable_button') }}
        </button>
        <button
          type="button"
          class="twitter-monitor-task-card-header__action is-delete"
          :data-position-stats-tooltip="$t('ui.app.text.telegram_monitor_task_delete_button')"
          :disabled="props.optimistic"
          @click.stop="emit('delete')"
        >
          {{ $t('ui.app.text.telegram_monitor_task_delete_button') }}
        </button>
      </div>
    </header>
    <div v-if="props.summary" class="twitter-monitor-task-card__body">
      <div class="twitter-monitor-task-card__meta-row">
        <div class="twitter-monitor-task-card__meta-item">
          <span class="twitter-monitor-task-card__label">{{ $t('ui.app.text.twitter_monitor_task_card_account_label') }}:</span>
          <strong>{{ props.summary.accountLabel }}</strong>
          <span class="task-subtext twitter-monitor-task-card__trigger-count">
            {{ $t('ui.app.text.twitter_monitor_push_engine_label') }}: {{ props.summary.pushEngineLabel }}
          </span>
        </div>
        <div class="twitter-monitor-task-card__meta-item">
          <span class="twitter-monitor-task-card__label">{{ $t('ui.app.text.twitter_monitor_rule_publisher') }}:</span>
          <strong>{{ props.summary.publisher }}</strong>
          <span
            v-if="props.activity && props.summary.publisherUserId"
            class="task-subtext twitter-monitor-task-card__trigger-count"
            :title="$t('ui.app.text.twitter_monitor_activity_publisher_user_id_tooltip')"
          >
            {{ props.summary.publisherUserId }}
          </span>
        </div>
      </div>
      <div class="twitter-monitor-task-card__meta-row">
        <div class="twitter-monitor-task-card__meta-item">
          <span class="twitter-monitor-task-card__label">{{ $t(props.summary.contentTypeLabelKey) }}:</span>
          <strong>{{ props.summary.contentType }}</strong>
          <span v-if="!props.activity" class="task-subtext twitter-monitor-task-card__trigger-count">
            {{ props.summary.triggerCountText }}
          </span>
        </div>
        <div v-if="props.summary.showPushLimit" class="twitter-monitor-task-card__meta-item">
          <span class="twitter-monitor-task-card__label">{{ $t('ui.app.text.twitter_monitor_task_card_pushed_amount') }}:</span>
          <strong :class="{ 'is-limit-reached': props.limitReached }">{{ props.summary.pushedLimitText }}</strong>
          <span class="task-subtext twitter-monitor-task-card__trigger-count">
            {{ props.summary.consumedSubtext }}
          </span>
        </div>
        <div v-else class="twitter-monitor-task-card__meta-item">
          <span class="twitter-monitor-task-card__label">{{ $t('ui.app.text.twitter_monitor_task_card_consumed_amount') }}:</span>
          <strong :class="{ 'is-limit-reached': !props.summary.countLimit && props.limitReached }">{{ props.summary.consumedBudgetText }}</strong>
        </div>
      </div>
      <div v-if="props.activity" class="twitter-monitor-task-card__meta-row">
        <div class="twitter-monitor-task-card__meta-item">
          <span class="twitter-monitor-task-card__label">{{ $t('ui.app.text.twitter_monitor_activity_task_card_received_event_count') }}:</span>
          <strong :class="{ 'is-limit-reached': props.summary.countLimit && props.limitReached }">{{ props.summary.activityPushCountText }}</strong>
        </div>
        <div class="twitter-monitor-task-card__meta-item">
          <span class="twitter-monitor-task-card__label">{{ $t('ui.app.text.twitter_monitor_activity_task_card_monitor_trigger_count') }}:</span>
          <strong>{{ props.summary.activityMatchedCount }}</strong>
        </div>
      </div>
      <div
        v-for="(row, rowIndex) in props.summary.conditionRows"
        :key="`${taskId}-condition-row-${rowIndex}`"
        class="twitter-monitor-task-card__meta-row"
        :class="{ 'has-keyword-fields': row[0]?.kind }"
      >
        <template v-for="field in row" :key="field.id">
          <MonitorTaskKeywordField
            v-if="field.kind"
            :kind="field.kind"
            :fields="field.fields"
            :global-fields="field.globalFields"
          />
          <div v-else class="twitter-monitor-task-card__meta-item">
            <span class="twitter-monitor-task-card__label">{{ $t(field.labelKey) }}:</span>
            <strong>{{ field.value }}</strong>
          </div>
        </template>
        <div
          v-if="row.length === 1"
          class="twitter-monitor-task-card__meta-item twitter-monitor-task-card__meta-item--empty"
          aria-hidden="true"
        ></div>
      </div>
    </div>
    <slot></slot>
  </article>
</template>

<style scoped src="./twitter-monitor-task-buttons.css"></style>
<style scoped src="./twitter-monitor-task-card.css"></style>
