<script setup>
import { reactive } from 'vue'
import CustomSelect from '@/components/shared/CustomSelect.vue'
import GuardedActionButton from '@/components/shared/GuardedActionButton.vue'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import AlertExpirySelect from '../../shared/AlertExpirySelect.vue'
import AlertDurationInput from '../../shared/AlertDurationInput.vue'
import AlertTriggerCount from '../../shared/AlertTriggerCount.vue'
import AlertNotificationButton from '../../AlertNotificationButton.vue'
import RelativeStrengthFormula from './RelativeStrengthFormula.vue'
import { strengthText, useRelativeStrengthForm } from './useRelativeStrengthForm'

const props = defineProps(['form', 'presetData', 'presetParams', 'mode', 'symbolHistory', 'isSubmitting'])
const emit = defineEmits(['submitTask'])
const f = reactive(props.form)
const s = reactive(useRelativeStrengthForm(props, emit, f))
const integerInput = (event, setValue) => {
  const value = event.target.value.replace(/[^0-9]/g, '')
  event.target.value = value
  setValue(value)
}
</script>

<template>
  <div class="form-row order-entry-aligned-row compact-row">
    <div v-for="group in ['A', 'B']" :key="group" class="form-item-group">
      <RelativeStrengthFormula
        :group="group" :symbol-history="symbolHistory" :exchange-id="f.selectedExchangeId"
        :is-locked="f.isLocked" :lock-class="f.lockClass"
        :model-value="s[`formula${group}`]" @update:model-value="s[`formula${group}`] = $event"
        :confirmed="s[`confirmed${group}`]" @update:confirmed="s[`confirmed${group}`] = $event"
      />
    </div>
  </div>
  <div class="form-row order-entry-aligned-row compact-row">
    <div class="form-item-group">
      <label>{{ strengthText('criterion') }}</label>
      <div class="input-wrapper prefix-wrapper suffix-input strength-criterion" :class="f.lockClass('triggerPrice')">
        <div class="strength-criterion-prefix">
          <span class="suffix strength-criterion-subject" data-order-entry-label>{{ strengthText('subject_a') }}</span>
          <button type="button" class="prefix-btn add-slot-hint-anchor" :disabled="f.isLocked('strengthDirection')"
            :class="s.directionClass"
            @click="s.toggleStrengthDirection">
            <span v-if="s.showDirectionHint" class="exclamation-icon" aria-hidden="true">{{ strengthText('direction_hint_symbol') }}</span>
            {{ s.directionText }}
          </button>
          <span class="suffix strength-criterion-subject" data-order-entry-label>{{ strengthText('subject_b') }}</span>
        </div>
        <input type="text" inputmode="numeric" class="no-border" :value="f.triggerValue"
          :disabled="f.isLocked('triggerPrice')" @input="integerInput($event, value => f.triggerValue = value)" />
        <span class="suffix">{{ strengthText('points') }}</span>
      </div>
    </div>
    <div class="form-item-group">
      <div class="split-settings order-entry-aligned-fields">
        <div class="sub-setting order-entry-field flex-1">
          <label>{{ strengthText(`required_${s.comparisonMode.toLowerCase()}`) }}</label>
          <div class="input-wrapper suffix-input" :class="f.lockClass('requiredCount')">
            <input type="text" inputmode="numeric" class="no-border" :value="s.requiredCount"
              :disabled="f.isLocked('requiredCount')" @input="integerInput($event, value => s.requiredCount = value)" />
            <span class="suffix">{{ strengthText('times') }}</span>
          </div>
        </div>
        <div class="sub-setting order-entry-field flex-1">
          <label>{{ strengthText('comparison_mode') }}</label>
          <CustomSelect v-model="s.comparisonMode"
            :options="['CONTINUOUS', 'CUMULATIVE'].map(value => ({ value, label: strengthText(value.toLowerCase()) }))"
            storage-key="alert_relative_strength_comparison_mode_default"
            :disabled="f.isLocked('comparisonMode')" />
        </div>
      </div>
    </div>
  </div>
  <div class="form-row strength-bottom">
    <div class="strength-explanation">
      <p>{{ strengthText('explain_initial') }}</p>
      <p>{{ strengthText('explain_query', s.explanationParams) }}</p>
      <ul>
        <li>{{ strengthText('explain_a', s.explanationParams) }}</li>
        <li>{{ strengthText('explain_b', s.explanationParams) }}</li>
      </ul>
      <p>{{ strengthText('explain_condition', s.explanationParams) }}</p>
      <p>
        <strong><span v-for="(segment, index) in s.explanationSegments" :key="index" :class="segment.class">{{ segment.text }}</span></strong>
      </p>
      <p>{{ strengthText('explain_trigger') }}</p>
      <p v-if="!f.alertEffectiveIsOnce" class="strength-footnote">{{ strengthText('explain_reset') }}</p>
    </div>
    <div class="form-item-group strength-controls">
      <div class="split-settings order-entry-field-row alert-delay-fields">
        <div class="sub-setting order-entry-field flex-15">
          <div class="label-row sub-setting-label-row">
            <label>{{ $t('strategy.strategy_alert.text.query_delay') }}</label>
            <InfoIcon width="300px">
              <div class="tt-desc alert-query-delay-tooltip">{{ strengthText('query_delay_tooltip') }}</div>
            </InfoIcon>
          </div>
          <div class="input-wrapper suffix-input" :class="f.lockClass('queryDelayMs')">
            <input v-model="s.delayValue" v-number-input type="number" min="0.001" step="any" class="no-border" :disabled="f.isLocked('queryDelayMs')" />
            <button type="button" class="inline-suffix-btn alert-duration-unit" :disabled="f.isLocked('queryDelayMs')" @click="s.cycleDelayUnit">{{ s.unitText }}</button>
          </div>
        </div>
        <div class="sub-setting order-entry-field flex-8">
          <label>{{ $t('strategy.strategy_alert.text.number_of_triggers') }}</label>
          <AlertTriggerCount :lock-class="f.alertTriggerCountLockClass" />
        </div>
        <div class="sub-setting order-entry-field flex-15">
          <div class="label-row sub-setting-label-row">
            <label>{{ $t('strategy.strategy_alert.text.trigger_cooldown_2') }}</label>
            <InfoIcon width="300px" align="right">
              <div class="tt-desc alert-query-delay-tooltip">{{ strengthText('cooldown_tooltip') }}</div>
            </InfoIcon>
          </div>
          <div class="input-wrapper suffix-input" :class="[f.lockClass('triggerFreq'), { disabled: f.alertEffectiveIsOnce }]">
            <AlertDurationInput v-model="f.triggerFreq" mode="RELATIVE_STRENGTH" kind="cooldown" base-unit="S" :disabled="f.alertEffectiveIsOnce || f.isLocked('triggerFreq')" />
          </div>
        </div>
      </div>
      <div class="mixed-group">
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
      <GuardedActionButton :button-class="['action-btn', 'btn-purple', 'full-height-btn']"
        :disabled="isSubmitting || Boolean(s.blockedReason)" :disabled-reason="s.blockedReason" @click="s.submit">
        {{ f.alertSubmitButtonText }}
      </GuardedActionButton>
    </div>
  </div>
</template>

<style scoped src="../../StrategyAlert.css"></style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
<style scoped src="./relativeStrength.css"></style>
