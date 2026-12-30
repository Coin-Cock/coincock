<script setup>
import { toRefs } from 'vue'
import {
  handleDateTimeInputPartArrowNavigation,
  handleDateTimeInputPartBackspaceNavigation,
  preventNonDigitDateTimePartInput,
} from '@/utils/dateTimePartsInput'

defineOptions({ inheritAttrs: false })

const props = defineProps([
  'alertFillScheduledByTab',
  'alertFocusInputAtEnd',
  'alertHandleScheduledPartInput',
  'isLocked',
  'lockClass',
  'scheduledDay',
  'scheduledHour',
  'scheduledMinute',
  'scheduledMonth',
  'scheduledNowPlaceholders',
  'scheduledYear',
  'hideMonthLabel',
])

const {
  alertFillScheduledByTab,
  alertFocusInputAtEnd,
  alertHandleScheduledPartInput,
  isLocked,
  lockClass,
  scheduledDay,
  scheduledHour,
  scheduledMinute,
  scheduledMonth,
  scheduledNowPlaceholders,
  scheduledYear,
} = toRefs(props)
</script>

<template>
  <div class="dual-input-container scheduled-time-container order-entry-aligned-fields" style="grid-template-columns: minmax(0, 3fr) repeat(4, minmax(0, 2fr))" data-date-time-parts-input>
    <div class="sub-group scheduled-sub order-entry-field">
      <label>
        <slot name="year-label">{{ $t('strategy.strategy_alert.text.year') }}</slot>
      </label>
      <div
        class="input-wrapper small-input"
        :class="lockClass('scheduledYear')"
        @click="alertFocusInputAtEnd"
      >
        <input
          autocomplete="off"
          data-date-time-part="year"
          type="text"
          inputmode="numeric"
          :aria-label="$t('strategy.strategy_alert.text.year')"
          :value="scheduledYear"
          :placeholder="scheduledNowPlaceholders.year"
          class="no-border"
          :disabled="isLocked('scheduledYear')"
          @beforeinput="preventNonDigitDateTimePartInput"
          @input="alertHandleScheduledPartInput.year"
          @keydown.left.exact="handleDateTimeInputPartArrowNavigation($event, 'year')"
          @keydown.right.exact="handleDateTimeInputPartArrowNavigation($event, 'year')"
          @keydown.backspace.exact="handleDateTimeInputPartBackspaceNavigation($event, 'year')"
          @keydown.tab.exact="alertFillScheduledByTab('year')"
        />
      </div>
    </div>
    <div class="sub-group scheduled-sub order-entry-field">
      <label v-if="!hideMonthLabel">{{ $t('strategy.strategy_alert.text.moon') }}</label>
      <div
        class="input-wrapper small-input"
        :class="lockClass('scheduledMonth')"
        @click="alertFocusInputAtEnd"
      >
        <input
          autocomplete="off"
          data-date-time-part="month"
          type="text"
          inputmode="numeric"
          :aria-label="$t('strategy.strategy_alert.text.moon')"
          :value="scheduledMonth"
          :placeholder="scheduledNowPlaceholders.month"
          class="no-border"
          :disabled="isLocked('scheduledMonth')"
          @beforeinput="preventNonDigitDateTimePartInput"
          @input="alertHandleScheduledPartInput.month"
          @keydown.left.exact="handleDateTimeInputPartArrowNavigation($event, 'month')"
          @keydown.right.exact="handleDateTimeInputPartArrowNavigation($event, 'month')"
          @keydown.backspace.exact="handleDateTimeInputPartBackspaceNavigation($event, 'month')"
          @keydown.tab.exact="alertFillScheduledByTab('month')"
        />
      </div>
    </div>
    <div class="sub-group scheduled-sub order-entry-field">
      <label>{{ $t('strategy.strategy_alert.text.day') }}</label>
      <div
        class="input-wrapper small-input"
        :class="lockClass('scheduledDay')"
        @click="alertFocusInputAtEnd"
      >
        <input
          autocomplete="off"
          data-date-time-part="day"
          type="text"
          inputmode="numeric"
          :aria-label="$t('strategy.strategy_alert.text.day')"
          :value="scheduledDay"
          :placeholder="scheduledNowPlaceholders.day"
          class="no-border"
          :disabled="isLocked('scheduledDay')"
          @beforeinput="preventNonDigitDateTimePartInput"
          @input="alertHandleScheduledPartInput.day"
          @keydown.left.exact="handleDateTimeInputPartArrowNavigation($event, 'day')"
          @keydown.right.exact="handleDateTimeInputPartArrowNavigation($event, 'day')"
          @keydown.backspace.exact="handleDateTimeInputPartBackspaceNavigation($event, 'day')"
          @keydown.tab.exact="alertFillScheduledByTab('day')"
        />
      </div>
    </div>
    <div class="sub-group scheduled-sub order-entry-field">
      <label>{{ $t('strategy.strategy_alert.text.hour_2') }}</label>
      <div
        class="input-wrapper small-input"
        :class="lockClass('scheduledHour')"
        @click="alertFocusInputAtEnd"
      >
        <input
          autocomplete="off"
          data-date-time-part="hour"
          type="text"
          inputmode="numeric"
          :value="scheduledHour"
          :placeholder="scheduledNowPlaceholders.hour"
          class="no-border"
          :disabled="isLocked('scheduledHour')"
          @beforeinput="preventNonDigitDateTimePartInput"
          @input="alertHandleScheduledPartInput.hour"
          @keydown.left.exact="handleDateTimeInputPartArrowNavigation($event, 'hour')"
          @keydown.right.exact="handleDateTimeInputPartArrowNavigation($event, 'hour')"
          @keydown.backspace.exact="handleDateTimeInputPartBackspaceNavigation($event, 'hour')"
          @keydown.tab.exact="alertFillScheduledByTab('hour')"
        />
      </div>
    </div>
    <div class="sub-group scheduled-sub order-entry-field">
      <label>{{ $t('strategy.strategy_alert.text.point') }}</label>
      <div
        class="input-wrapper small-input"
        :class="lockClass('scheduledMinute')"
        @click="alertFocusInputAtEnd"
      >
        <input
          autocomplete="off"
          data-date-time-part="minute"
          type="text"
          inputmode="numeric"
          :value="scheduledMinute"
          :placeholder="scheduledNowPlaceholders.minute"
          class="no-border"
          :disabled="isLocked('scheduledMinute')"
          @beforeinput="preventNonDigitDateTimePartInput"
          @input="alertHandleScheduledPartInput.minute"
          @keydown.left.exact="handleDateTimeInputPartArrowNavigation($event, 'minute')"
          @keydown.right.exact="handleDateTimeInputPartArrowNavigation($event, 'minute')"
          @keydown.backspace.exact="handleDateTimeInputPartBackspaceNavigation($event, 'minute')"
          @keydown.tab.exact="alertFillScheduledByTab('minute')"
        />
      </div>
    </div>
  </div>
</template>

<style scoped src="@/components/strategies/alert/StrategyAlert.css"></style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
<style scoped>
.scheduled-sub > .input-wrapper:only-child { grid-row: 2; }
</style>
