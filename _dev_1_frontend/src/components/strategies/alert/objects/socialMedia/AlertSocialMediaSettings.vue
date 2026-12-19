<script setup>
import { toRefs } from 'vue'
import CustomSelect from '@/components/shared/CustomSelect.vue'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import NativeLikePicker from '@/components/shared/NativeLikePicker.vue'
import AlertDurationInput from '../../shared/AlertDurationInput.vue'
import AlertTriggerCount from '../../shared/AlertTriggerCount.vue'

defineOptions({ inheritAttrs: false })

const props = defineProps([
  'alertDelayLabelKey',
  'alertDelayTooltipKey',
  'alertDelayUnitKey',
  'alertEffectiveIsOnce',
  'alertMode',
  'alertNormalizeDelayInput',
  'alertSelectedAudioDefaultStorageKey',
  'alertSelectedSocialMediaPlatform',
  'alertTriggerCooldownLocked',
  'alertTriggerCountLockClass',
  'alertTriggerCountLockedToSingle',
  'alertUsesDelaySetting',
  'audioOptions',
  'isAlertTriggerCountSpecialLocked',
  'isLocked',
  'loadCurrentSocialMediaMonitorTasksForAlert',
  'lockClass',
  'socialMediaMonitorTaskOptions',
])

const {
  alertDelayLabelKey,
  alertDelayTooltipKey,
  alertEffectiveIsOnce,
  alertMode,
  alertNormalizeDelayInput,
  alertSelectedAudioDefaultStorageKey,
  alertSelectedSocialMediaPlatform,
  alertTriggerCooldownLocked,
  alertTriggerCountLockClass,
  alertTriggerCountLockedToSingle,
  alertUsesDelaySetting,
  audioOptions,
  isAlertTriggerCountSpecialLocked,
  isLocked,
  loadCurrentSocialMediaMonitorTasksForAlert,
  lockClass,
  socialMediaMonitorTaskOptions,
} = toRefs(props)

const socialMediaMonitorTaskId = defineModel('socialMediaMonitorTaskId')

const selectedAudio = defineModel('selectedAudio')

const alertDelayInput = defineModel('alertDelayInput')

const triggerFreq = defineModel('triggerFreq')

defineModel('isOnce')
</script>

<template>
  <div class="form-row order-entry-aligned-row compact-row">
    <div class="form-item-group">
      <div class="split-settings order-entry-aligned-fields" style="grid-template-columns: minmax(0, 3fr) minmax(0, 2fr)">
        <div class="sub-setting order-entry-field flex-3">
          <label>{{ $t('strategy.strategy_alert.text.social_media_monitor_task') }}</label>
          <NativeLikePicker
            v-model="socialMediaMonitorTaskId"
            :options="socialMediaMonitorTaskOptions"
            :placeholder="$t('strategy.strategy_alert.text.select_social_media_monitor_task')"
            :empty-text="$t('strategy.strategy_alert.text.no_social_media_monitor_tasks')"
            :disabled="
              isLocked('telegramMonitorTaskId') ||
              isLocked('twitterMonitorTaskId') ||
              isLocked('discordMonitorTaskId') ||
              !alertSelectedSocialMediaPlatform
            "
            :highlight-on-hover="false"
            @before-open="loadCurrentSocialMediaMonitorTasksForAlert"
          />
        </div>
        <div class="sub-setting order-entry-field flex-2">
          <label>{{ $t('strategy.strategy_alert.text.alert_audio') }}</label>
          <div class="custom-select-wrapper" :class="lockClass('selectedAudio')">
            <CustomSelect
              v-model="selectedAudio"
              :options="audioOptions"
              :storage-key="alertSelectedAudioDefaultStorageKey"
              :disabled="isLocked('selectedAudio')"
            />
          </div>
        </div>
      </div>
    </div>
    <div class="form-item-group">
      <div class="split-settings order-entry-aligned-fields alert-delay-fields">
        <div class="sub-setting order-entry-field flex-15">
          <div class="label-row sub-setting-label-row">
            <label>{{ $t(alertDelayLabelKey) }}</label>
            <InfoIcon width="360px" align="right">
              <div class="tt-desc alert-query-delay-tooltip">
                {{ $t(alertDelayTooltipKey) }}
              </div>
            </InfoIcon>
          </div>
          <div
            class="input-wrapper suffix-input"
            :class="[lockClass('queryDelayMs'), { 'disabled-mode': !alertUsesDelaySetting }]"
          >
            <AlertDurationInput
              v-model="alertDelayInput"
              :mode="alertMode"
              :disabled="isLocked('queryDelayMs') || !alertUsesDelaySetting"
              @blur="alertNormalizeDelayInput"
            />
          </div>
        </div>
        <div class="sub-setting order-entry-field flex-8">
          <label>{{ $t('strategy.strategy_alert.text.number_of_triggers') }}</label>
          <AlertTriggerCount :lock-class="alertTriggerCountLockClass"
            :soft-locked="isAlertTriggerCountSpecialLocked || alertTriggerCountLockedToSingle" />
        </div>
        <div class="sub-setting order-entry-field flex-15">
          <label>{{ $t('strategy.strategy_alert.text.trigger_cooldown_2') }}</label>
          <div
            class="input-wrapper suffix-input"
            :class="[
              lockClass('triggerFreq'),
              {
                disabled: alertEffectiveIsOnce,
                'disabled-mode': alertMode === 'SCHEDULED_TIME' || alertTriggerCooldownLocked,
              },
            ]"
          >
            <AlertDurationInput
              v-model="triggerFreq"
              :mode="alertMode" kind="cooldown" base-unit="S"
              :disabled="
                alertEffectiveIsOnce ||
                isLocked('triggerFreq') ||
                alertMode === 'SCHEDULED_TIME' ||
                alertTriggerCooldownLocked
              "
            />
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped src="@/components/strategies/alert/StrategyAlert.css"></style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
