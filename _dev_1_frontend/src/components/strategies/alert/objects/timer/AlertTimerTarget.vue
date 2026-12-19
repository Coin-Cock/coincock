<script setup>
import { toRefs } from 'vue'
import {
  handleDateTimeInputPartArrowNavigation,
  handleDateTimeInputPartBackspaceNavigation,
  preventNonDigitDateTimePartInput,
} from '@/utils/dateTimePartsInput'

defineOptions({ inheritAttrs: false })

const props = defineProps([
  'alertHandleTimerIntervalPartInput',
  'isLocked',
  'lockClass',
  'timerHours',
  'timerIntervalPartOrder',
  'timerMinutes',
  'timerSeconds',
])

const {
  alertHandleTimerIntervalPartInput,
  isLocked,
  lockClass,
  timerHours,
  timerIntervalPartOrder,
  timerMinutes,
  timerSeconds,
} = toRefs(props)
</script>

<template>
  <div class="label-row order-entry-row-label">
    <label>{{ $t('strategy.strategy_alert.text.trigger_every_time') }}</label>
  </div>
  <div class="split-inputs-row" data-date-time-parts-input>
    <div class="input-wrapper suffix-input flex-1" :class="lockClass('timerHours')">
      <input
        autocomplete="off"
        type="text"
        inputmode="numeric"
        data-date-time-part="hours"
        :value="timerHours"
        placeholder="0"
        class="no-border"
        :disabled="isLocked('timerHours')"
        @beforeinput="preventNonDigitDateTimePartInput"
        @input="alertHandleTimerIntervalPartInput('hours', $event)"
        @keydown.left.exact="
          handleDateTimeInputPartArrowNavigation($event, 'hours', { order: timerIntervalPartOrder })
        "
        @keydown.right.exact="
          handleDateTimeInputPartArrowNavigation($event, 'hours', { order: timerIntervalPartOrder })
        "
        @keydown.backspace.exact="
          handleDateTimeInputPartBackspaceNavigation($event, 'hours', {
            order: timerIntervalPartOrder,
          })
        "
      />
      <span class="suffix">{{ $t('strategy.strategy_alert.text.hour_2') }}</span>
    </div>
    <div class="input-wrapper suffix-input flex-1" :class="lockClass('timerMinutes')">
      <input
        autocomplete="off"
        type="text"
        inputmode="numeric"
        data-date-time-part="minutes"
        :value="timerMinutes"
        placeholder="0"
        class="no-border"
        :disabled="isLocked('timerMinutes')"
        @beforeinput="preventNonDigitDateTimePartInput"
        @input="alertHandleTimerIntervalPartInput('minutes', $event)"
        @keydown.left.exact="
          handleDateTimeInputPartArrowNavigation($event, 'minutes', {
            order: timerIntervalPartOrder,
          })
        "
        @keydown.right.exact="
          handleDateTimeInputPartArrowNavigation($event, 'minutes', {
            order: timerIntervalPartOrder,
          })
        "
        @keydown.backspace.exact="
          handleDateTimeInputPartBackspaceNavigation($event, 'minutes', {
            order: timerIntervalPartOrder,
          })
        "
      />
      <span class="suffix">{{ $t('strategy.strategy_alert.text.point') }}</span>
    </div>
    <div class="input-wrapper suffix-input flex-1" :class="lockClass('timerSeconds')">
      <input
        autocomplete="off"
        type="text"
        inputmode="numeric"
        data-date-time-part="seconds"
        :value="timerSeconds"
        placeholder="0"
        class="no-border"
        :disabled="isLocked('timerSeconds')"
        @beforeinput="preventNonDigitDateTimePartInput"
        @input="alertHandleTimerIntervalPartInput('seconds', $event)"
        @keydown.left.exact="
          handleDateTimeInputPartArrowNavigation($event, 'seconds', {
            order: timerIntervalPartOrder,
          })
        "
        @keydown.right.exact="
          handleDateTimeInputPartArrowNavigation($event, 'seconds', {
            order: timerIntervalPartOrder,
          })
        "
        @keydown.backspace.exact="
          handleDateTimeInputPartBackspaceNavigation($event, 'seconds', {
            order: timerIntervalPartOrder,
          })
        "
      />
      <span class="suffix">{{ $t('strategy.strategy_alert.text.second') }}</span>
    </div>
  </div>
</template>

<style scoped src="@/components/strategies/alert/StrategyAlert.css"></style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
