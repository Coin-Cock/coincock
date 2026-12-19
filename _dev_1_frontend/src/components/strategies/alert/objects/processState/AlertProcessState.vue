<script setup>
import { reactive } from 'vue'
import CustomSelect from '@/components/shared/CustomSelect.vue'
import GuardedActionButton from '@/components/shared/GuardedActionButton.vue'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import ControlProcessTargetPicker from '@/components/strategies/controlProcess/ControlProcessTargetPicker.vue'
import AlertExpirySelect from '../../shared/AlertExpirySelect.vue'
import AlertDurationInput from '../../shared/AlertDurationInput.vue'
import AlertTriggerCount from '../../shared/AlertTriggerCount.vue'
import AlertNotificationButton from '../../AlertNotificationButton.vue'
import { useProcessStateAlert } from './useProcessStateAlert'
import { processStateText } from './processStateDisplay'

const props = defineProps(['form', 'presetData', 'presetParams', 'mode', 'isSubmitting'])
const emit = defineEmits(['submitTask'])
const f = reactive(props.form)
const s = reactive(useProcessStateAlert(props, emit, f))
</script>

<template>
  <div class="form-row order-entry-aligned-row compact-row">
    <div class="form-item-group">
      <label>{{ $t('strategy.strategy_alert.text.monitoring_object') }}</label>
      <div class="custom-select-wrapper" :class="f.lockClass('alertMode')">
        <CustomSelect v-model="f.alertMode" :options="f.alertModeOptions" storage-key="alert_mode_default" :disabled="f.isLocked('alertMode')" />
      </div>
    </div>
    <div class="form-item-group">
      <label>{{ processStateText('target') }}</label>
      <ControlProcessTargetPicker :options="s.targets" :selected-ids="s.selectedTarget ? [s.targetId] : []"
        :multiple="false" label-only :placeholder="processStateText(s.targets.length ? 'select_target' : 'no_targets')"
        :empty-text="processStateText('no_targets')" :disabled="f.isLocked('processTargetId')"
        @before-open="s.refresh" @toggle-item="s.chooseTarget" />
    </div>
  </div>
  <div class="form-row order-entry-aligned-row compact-row">
    <div v-for="side in ['before', 'after']" :key="side" class="form-item-group">
      <label>{{ s.stateLabel(side) }}</label>
      <ControlProcessTargetPicker :options="side === 'before' ? s.stateOptions : s.afterOptions"
        class="process-state-picker"
        :selected-ids="s.selectedTarget ? s[side] : []" label-only :show-scope="false" :highlight="false"
        :selection-separator="processStateText('state_separator')"
        :class="[f.lockClass(side === 'before' ? 'processBeforeStates' : 'processAfterStates'), { 'disabled-mode': !s.selectedTarget }]"
        :placeholder="processStateText('select_states')" :empty-text="processStateText('no_states')"
        :disabled="!s.selectedTarget || f.isLocked(side === 'before' ? 'processBeforeStates' : 'processAfterStates')"
        @toggle-item="s[side] = s.toggleStateSelection(s[side], $event.id)" />
    </div>
  </div>
  <div class="form-row order-entry-aligned-row compact-row">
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
      <div class="split-settings order-entry-aligned-fields alert-delay-fields">
        <div class="sub-setting order-entry-field flex-15">
          <div class="label-row sub-setting-label-row">
            <label>{{ processStateText('compare_delay') }}</label>
            <InfoIcon width="300px"><div class="tt-desc">{{ processStateText('compare_tooltip') }}</div></InfoIcon>
          </div>
          <div class="input-wrapper suffix-input" :class="f.lockClass('processCompareSeconds')">
            <input v-model="s.compareSeconds" v-number-input type="number" min="0.001" step="any" class="no-border" :disabled="f.isLocked('processCompareSeconds')" />
            <span class="suffix alert-duration-unit">{{ $t('strategy.strategy_alert.text.second') }}</span>
          </div>
        </div>
        <div class="sub-setting order-entry-field flex-8">
          <label>{{ $t('strategy.strategy_alert.text.number_of_triggers') }}</label>
          <AlertTriggerCount :lock-class="f.alertTriggerCountLockClass" />
        </div>
        <div class="sub-setting order-entry-field flex-15">
          <label>{{ $t('strategy.strategy_alert.text.trigger_cooldown_2') }}</label>
          <div class="input-wrapper suffix-input" :class="[f.lockClass('triggerFreq'), { disabled: f.alertEffectiveIsOnce }]">
            <AlertDurationInput v-model="f.triggerFreq" mode="PROCESS_STATE" kind="cooldown" base-unit="S" :disabled="f.alertEffectiveIsOnce || f.isLocked('triggerFreq')" />
          </div>
        </div>
      </div>
    </div>
  </div>
  <div class="form-row compact-row bottom-row">
    <div class="form-item-group" aria-hidden="true"></div>
    <div class="form-item-group">
      <GuardedActionButton :button-class="['action-btn', 'btn-purple', 'full-height-btn']"
        :disabled="isSubmitting || Boolean(s.blockedReason)" :disabled-reason="s.blockedReason" @click="s.submit">
        {{ f.alertSubmitButtonText }}
      </GuardedActionButton>
    </div>
  </div>
</template>

<style scoped src="../../StrategyAlert.css"></style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
<style scoped src="./processStateColors.css"></style>
