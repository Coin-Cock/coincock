<script setup>
import { toRefs, useId } from 'vue'
import CustomSelect from '@/components/shared/CustomSelect.vue'
import GuardedActionButton from '@/components/shared/GuardedActionButton.vue'
import AlertNotificationButton from '@/components/strategies/alert/AlertNotificationButton.vue'
import AlertExpirySelect from './AlertExpirySelect.vue'

defineOptions({ inheritAttrs: false })

const timerInitialTriggerId = useId()

const props = defineProps([
  'alertExpiryDefaultStorageKey',
  'alertHandleSubmit',
  'alertIsAverageMode',
  'alertMode',
  'alertSubmitBlockedReason',
  'alertSubmitButtonText',
  'alertTimerInitialTriggerButtonText',
  'alertTimerInitialTriggerTooltip',
  'alertToggleAudio',
  'alertToggleNotify',
  'alertToggleTimerInitialTrigger',
  'averageEvaluationOptions',
  'enableAudio',
  'enableNotify',
  'expiryOptions',
  'isLocked',
  'isSubmitting',
  'lockClass',
  'timerInitialTrigger',
])

const {
  alertExpiryDefaultStorageKey,
  alertHandleSubmit,
  alertIsAverageMode,
  alertMode,
  alertSubmitBlockedReason,
  alertSubmitButtonText,
  alertTimerInitialTriggerButtonText,
  alertTimerInitialTriggerTooltip,
  alertToggleAudio,
  alertToggleNotify,
  alertToggleTimerInitialTrigger,
  averageEvaluationOptions,
  enableAudio,
  enableNotify,
  expiryOptions,
  isLocked,
  isSubmitting,
  lockClass,
  timerInitialTrigger,
} = toRefs(props)

const averageEvaluationMode = defineModel('averageEvaluationMode')

const expiry = defineModel('expiry')
const expiryTimeISO = defineModel('expiryTimeISO')
</script>

<template>
  <div class="form-row order-entry-aligned-row compact-row bottom-row">
    <div class="form-item-group mixed-group">
      <label v-if="alertIsAverageMode">{{
        $t('strategy.strategy_alert.text.average_evaluation_mode_label')
      }}</label>
      <label v-else class="split-labels-row">
        <span class="flex-2">{{ $t('strategy.strategy_alert.text.expiry_label') }}</span>
        <span class="flex-1">{{ $t('strategy.strategy_alert.text.average_notification_settings') }}</span>
        <span class="flex-1" aria-hidden="true"></span>
      </label>
      <div class="mixed-row">
        <div class="mixed-col flex-2">
          <div
            class="custom-select-wrapper small-select"
            :class="[
              lockClass(alertIsAverageMode ? 'averageEvaluationMode' : 'expiry'),
              { 'disabled-mode': alertMode === 'SCHEDULED_TIME' },
            ]"
          >
            <CustomSelect
              v-if="alertIsAverageMode"
              :aria-label="
                alertIsAverageMode
                  ? $t('strategy.strategy_alert.text.average_evaluation_mode_label')
                  : undefined
              "
              :model-value="alertIsAverageMode ? averageEvaluationMode : expiry"
              @update:model-value="
                alertIsAverageMode ? (averageEvaluationMode = $event) : (expiry = $event)
              "
              :options="alertIsAverageMode ? averageEvaluationOptions : expiryOptions"
              :storage-key="
                alertIsAverageMode ? 'alert_average_evaluation_mode' : alertExpiryDefaultStorageKey
              "
              :disabled="
                (alertIsAverageMode ? isLocked('averageEvaluationMode') : isLocked('expiry')) ||
                alertMode === 'SCHEDULED_TIME'
              "
            />
            <AlertExpirySelect
              v-else
              v-model="expiry"
              v-model:expiry-time-i-s-o="expiryTimeISO"
              :options="expiryOptions"
              :storage-key="alertExpiryDefaultStorageKey"
              :disabled="isLocked('expiry') || alertMode === 'SCHEDULED_TIME'"
            />
          </div>
        </div>
        <template v-if="!alertIsAverageMode">
          <AlertNotificationButton
            v-for="kind in ['audio', 'notify']"
            :key="kind"
            :kind="kind"
            :active="kind === 'audio' ? enableAudio : enableNotify"
            :disabled="isLocked(kind === 'audio' ? 'enableAudio' : 'enableNotify')"
            :locked-class="lockClass(kind === 'audio' ? 'enableAudio' : 'enableNotify')"
            @toggle="kind === 'audio' ? alertToggleAudio() : alertToggleNotify()"
          />
        </template>
      </div>
    </div>
    <div class="form-item-group mixed-group">
      <slot name="submit-label" />
      <label v-if="alertIsAverageMode">{{
        $t('strategy.strategy_alert.text.average_notification_settings')
      }}</label>
      <label v-else-if="alertMode === 'TIMER'" :for="timerInitialTriggerId">{{
        $t('strategy.strategy_alert.text.initial_trigger_once_label')
      }}</label>
      <div v-if="alertIsAverageMode" class="mixed-row">
        <AlertNotificationButton
          v-for="kind in ['audio', 'notify']"
          :key="kind"
          :kind="kind"
          :active="kind === 'audio' ? enableAudio : enableNotify"
          :disabled="isLocked(kind === 'audio' ? 'enableAudio' : 'enableNotify')"
          :locked-class="lockClass(kind === 'audio' ? 'enableAudio' : 'enableNotify')"
          @toggle="kind === 'audio' ? alertToggleAudio() : alertToggleNotify()"
        />
        <div class="mixed-col flex-2">
          <GuardedActionButton
            :button-class="['action-btn', 'btn-purple', 'full-height-btn']"
            :disabled="isSubmitting || Boolean(alertSubmitBlockedReason)"
            :disabled-reason="alertSubmitBlockedReason"
            @click="alertHandleSubmit"
          >
            {{ alertSubmitButtonText }}
          </GuardedActionButton>
        </div>
      </div>
      <div v-else-if="alertMode === 'TIMER'" class="alert-timer-submit-controls">
        <button
          :id="timerInitialTriggerId"
          type="button"
          class="smart-btn smart-btn-unified alert-timer-initial-trigger-btn"
          :class="[lockClass('timerInitialTrigger'), { active: timerInitialTrigger }]"
          :title="alertTimerInitialTriggerTooltip"
          :aria-pressed="timerInitialTrigger ? 'true' : 'false'"
          :disabled="isLocked('timerInitialTrigger')"
          @click="alertToggleTimerInitialTrigger"
        >
          {{ alertTimerInitialTriggerButtonText }}
        </button>
        <GuardedActionButton
          :button-class="['action-btn', 'btn-purple', 'full-height-btn']"
          :disabled="isSubmitting || Boolean(alertSubmitBlockedReason)"
          :disabled-reason="alertSubmitBlockedReason"
          @click="alertHandleSubmit"
        >
          {{ alertSubmitButtonText }}
        </GuardedActionButton>
      </div>
      <GuardedActionButton
        v-else
        class="order-entry-row-control"
        :button-class="['action-btn', 'btn-purple', 'full-height-btn']"
        :disabled="isSubmitting || Boolean(alertSubmitBlockedReason)"
        :disabled-reason="alertSubmitBlockedReason"
        @click="alertHandleSubmit"
      >
        {{ alertSubmitButtonText }}
      </GuardedActionButton>
    </div>
  </div>
</template>

<style scoped src="@/components/strategies/alert/StrategyAlert.css"></style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
