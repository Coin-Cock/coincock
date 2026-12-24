<script setup>
import { computed, onActivated, onDeactivated, onMounted, reactive } from 'vue'
import CustomSelect from '@/components/shared/CustomSelect.vue'
import GuardedActionButton from '@/components/shared/GuardedActionButton.vue'
import RefreshBtn from '@/components/shared/RefreshBtn.vue'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import { useToast } from '@/composables/shared/useToast'
import { SlotIconCopy } from '@/components/plans/base/Base_PlanSlot.vue'
import AlertExpirySelect from '../../shared/AlertExpirySelect.vue'
import AlertDurationInput from '../../shared/AlertDurationInput.vue'
import AlertTriggerCount from '../../shared/AlertTriggerCount.vue'
import AlertNotificationButton from '../../AlertNotificationButton.vue'
import { useWebhookAlert } from './useWebhookAlert'
import { webhookText } from './webhookDisplay'

const props = defineProps(['form', 'presetData', 'presetParams', 'mode', 'isSubmitting'])
const emit = defineEmits(['submitTask'])
const f = reactive(props.form)
const s = reactive(useWebhookAlert(props, emit, f))
const { addToast } = useToast()
let warnedOnEntry = false

function warnOnEntry() {
  if (warnedOnEntry) return
  warnedOnEntry = true
  addToast({
    preference: 'alert_webhook_link_warning',
    title: webhookText('link_warning_title'),
    message: webhookText('link_warning_message'),
    type: 'warning',
    duration: 5000,
  })
}

onMounted(warnOnEntry)
onActivated(warnOnEntry)
onDeactivated(() => { warnedOnEntry = false })

const linkText = computed(() =>
  s.reservation?.url || webhookText(s.portConflict ? 'port_443_in_use' : 'get_link'),
)
defineExpose({ onSubmitSuccess: () => s.onSubmitSuccess() })
</script>

<template>
  <div class="form-row order-entry-aligned-row compact-row">
    <div class="form-item-group">
      <label>{{ $t('strategy.strategy_alert.text.monitoring_object') }}</label>
      <div class="custom-select-wrapper" :class="f.lockClass('alertMode')">
        <CustomSelect v-model="f.alertMode" :options="f.alertModeOptions"
          storage-key="alert_mode_default" :disabled="f.isLocked('alertMode')" />
      </div>
    </div>
    <div class="form-item-group">
      <label>{{ $t('ui.task_card.tooltip.set_alias') }}</label>
      <div class="input-wrapper" :class="f.lockClass('taskAlias')">
        <input v-model="s.alias" type="text" maxlength="32" class="no-border"
          :placeholder="webhookText('nickname_placeholder')" :disabled="f.isLocked('taskAlias')" />
      </div>
    </div>
  </div>
  <div class="form-row order-entry-aligned-row compact-row">
    <div class="form-item-group">
      <div class="label-row">
        <label>{{ webhookText('url_label') }}</label>
        <div class="webhook-url-actions">
          <button v-if="s.reservation" type="button" class="webhook-copy-btn copy-press-feedback"
            :title="webhookText('copy_url')" :aria-label="webhookText('copy_url')" @click="s.activateLink">
            <SlotIconCopy />
          </button>
          <RefreshBtn inline @click="s.refresh" />
          <InfoIcon width="360px">
            <div class="tt-desc webhook-instructions">{{ webhookText('instructions') }}</div>
            <div class="tt-desc">{{ webhookText('shared_url_hint') }}</div>
            <div class="tt-note">{{ webhookText('private_url_hint') }}</div>
            <div class="tt-note">{{ webhookText('port_443_note') }}</div>
            <div class="webhook-link-warning">
              <strong>{{ webhookText('link_warning_title') }}</strong>
              {{ webhookText('link_warning_message') }}
            </div>
          </InfoIcon>
        </div>
      </div>
      <div class="input-wrapper read-only-wrapper webhook-url-wrapper" role="button" tabindex="0"
        :class="{ 'copy-press-feedback': Boolean(s.reservation) }"
        :aria-label="webhookText('url_label')" :title="linkText"
        @click="s.activateLink" @keydown.enter.prevent="s.activateLink" @keydown.space.prevent="s.activateLink">
        <span class="price-value scheduled-time-preview webhook-url-text">
          {{ s.loading ? s.dots : linkText }}
        </span>
      </div>
    </div>
    <div class="form-item-group">
      <div class="split-settings order-entry-aligned-fields" style="grid-template-columns: minmax(0, 8fr) minmax(0, 15fr)">
        <div class="sub-setting order-entry-field flex-8">
          <label>{{ $t('strategy.strategy_alert.text.number_of_triggers') }}</label>
          <AlertTriggerCount :lock-class="f.alertTriggerCountLockClass" />
        </div>
        <div class="sub-setting order-entry-field flex-15">
          <label>{{ $t('strategy.strategy_alert.text.trigger_cooldown_2') }}</label>
          <div class="input-wrapper suffix-input" :class="[f.lockClass('triggerFreq'), { disabled: f.alertEffectiveIsOnce }]">
            <AlertDurationInput v-model="f.triggerFreq" mode="WEBHOOK" kind="cooldown" base-unit="S"
              :disabled="f.alertEffectiveIsOnce || f.isLocked('triggerFreq')" />
          </div>
        </div>
      </div>
    </div>
  </div>
  <div class="form-row order-entry-aligned-row compact-row bottom-row">
    <div class="form-item-group mixed-group">
      <label class="split-labels-row">
        <span class="flex-2">{{ $t('strategy.strategy_alert.text.expiry_label') }}</span>
        <span class="flex-1">{{ $t('strategy.strategy_alert.text.average_notification_settings') }}</span>
        <span class="flex-1" aria-hidden="true"></span>
      </label>
      <div class="mixed-row">
        <div class="mixed-col flex-2">
          <AlertExpirySelect v-model="f.expiry" v-model:expiry-time-i-s-o="f.expiryTimeISO"
            :options="f.expiryOptions" :storage-key="f.alertExpiryDefaultStorageKey" :disabled="f.isLocked('expiry')" />
        </div>
        <AlertNotificationButton v-for="kind in ['audio', 'notify']" :key="kind" :kind="kind"
          :active="kind === 'audio' ? f.enableAudio : f.enableNotify"
          :disabled="f.isLocked(kind === 'audio' ? 'enableAudio' : 'enableNotify')"
          :locked-class="f.lockClass(kind === 'audio' ? 'enableAudio' : 'enableNotify')"
          @toggle="kind === 'audio' ? f.alertToggleAudio() : f.alertToggleNotify()" />
      </div>
    </div>
    <div class="form-item-group">
      <div class="split-settings order-entry-aligned-fields monitoring-object-row" style="grid-template-columns: minmax(0, 2fr) minmax(0, 3fr)">
        <div class="sub-setting order-entry-field flex-2">
          <label>{{ $t('strategy.strategy_alert.text.alert_audio') }}</label>
          <div class="custom-select-wrapper" :class="f.lockClass('selectedAudio')">
            <CustomSelect v-model="f.selectedAudio" :options="f.audioOptions"
              :storage-key="f.alertSelectedAudioDefaultStorageKey" :disabled="f.isLocked('selectedAudio')" />
          </div>
        </div>
        <div class="sub-setting order-entry-field flex-3">
          <GuardedActionButton class="order-entry-row-control" :button-class="['action-btn', 'btn-purple', 'full-height-btn']"
            :disabled="isSubmitting || Boolean(s.blockedReason)" :disabled-reason="s.blockedReason" @click="s.submit">
            {{ f.alertSubmitButtonText }}
          </GuardedActionButton>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped src="../../StrategyAlert.css"></style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
<style scoped>
.webhook-url-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}
.webhook-url-wrapper {
  cursor: pointer;
}
.webhook-copy-btn {
  border: 0;
  background: none;
  color: var(--text-tertiary);
  cursor: pointer;
  padding: 2px;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 18px;
  height: 18px;
}
.webhook-copy-btn:hover {
  color: var(--accent-gold);
}
.webhook-url-text {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.webhook-instructions {
  white-space: pre-line;
}
.webhook-link-warning {
  color: var(--accent-red);
  font-size: 12px;
}
</style>
