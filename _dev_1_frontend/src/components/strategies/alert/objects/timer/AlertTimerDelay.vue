<script setup>
import { toRefs } from 'vue'

defineOptions({ inheritAttrs: false })

const props = defineProps([
  'alertAddTimerDelayHour24',
  'alertTimerDelayStartTimeHint',
  'isLocked',
  'lockClass',
])

const { alertAddTimerDelayHour24, alertTimerDelayStartTimeHint, isLocked, lockClass } =
  toRefs(props)

const timerDelayHour = defineModel('timerDelayHour')

const timerDelayMinute = defineModel('timerDelayMinute')
</script>

<template>
  <div class="form-item-group">
    <div class="label-row">
      <label>{{ $t('strategy.strategy_alert.text.delayed_start_optional') }}</label>
      <span class="input-hint-text">{{ alertTimerDelayStartTimeHint }}</span>
    </div>
    <div class="trigger-inputs trigger-delay-row alert-timer-delay-row">
      <div class="input-wrapper suffix-input" :class="lockClass('timerDelayHour')">
        <input
          autocomplete="off"
          v-number-input
          type="number"
          v-model="timerDelayHour"
          class="no-border"
          min="0"
          :disabled="isLocked('timerDelayHour')"
        />
        <span
          class="suffix hour-stepper"
          :class="{ 'hour-stepper-disabled': isLocked('timerDelayHour') }"
          @click="!isLocked('timerDelayHour') && alertAddTimerDelayHour24()"
        >
          {{ $t('strategy.strategy_alert.text.hour_2') }}
        </span>
      </div>
      <div class="input-wrapper suffix-input" :class="lockClass('timerDelayMinute')">
        <input
          autocomplete="off"
          v-number-input
          type="number"
          v-model="timerDelayMinute"
          class="no-border"
          min="0"
          :disabled="isLocked('timerDelayMinute')"
        />
        <span class="suffix">{{ $t('strategy.strategy_alert.text.point') }}</span>
      </div>
    </div>
  </div>
</template>

<style scoped src="@/components/strategies/alert/StrategyAlert.css"></style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
