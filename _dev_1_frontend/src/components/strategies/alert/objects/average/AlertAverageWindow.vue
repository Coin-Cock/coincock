<script setup>
import { toRefs } from 'vue'
import {
  handleDateTimeInputPartArrowNavigation,
  handleDateTimeInputPartBackspaceNavigation,
  preventNonDigitDateTimePartInput,
} from '@/utils/dateTimePartsInput'

defineOptions({ inheritAttrs: false })

const props = defineProps([
  'alertAveragePartInput',
  'alertFocusInputAtEnd',
  'averageWindowPartOrder',
  'averageWindowParts',
  'isLocked',
  'lockClass',
])

const {
  alertAveragePartInput,
  alertFocusInputAtEnd,
  averageWindowPartOrder,
  averageWindowParts,
  isLocked,
  lockClass,
} = toRefs(props)
</script>

<template>
  <label class="order-entry-row-label">{{ $t('strategy.strategy_alert.text.average_window') }}</label>
  <div class="split-inputs-row" data-date-time-parts-input>
    <div
      v-for="(unit, key) in { days: 'day', hours: 'hour_2', minutes: 'point' }"
      :key="key"
      class="input-wrapper suffix-input flex-1"
      :class="lockClass('averageWindowSeconds')"
      style="min-width: 0"
      @click="alertFocusInputAtEnd"
    >
      <input
        type="text"
        inputmode="numeric"
        autocomplete="off"
        class="no-border"
        :data-date-time-part="key"
        :value="averageWindowParts[key]"
        :disabled="isLocked('averageWindowSeconds')"
        @beforeinput="preventNonDigitDateTimePartInput"
        @input="alertAveragePartInput(key, $event)"
        @keydown.left.exact="
          handleDateTimeInputPartArrowNavigation($event, key, { order: averageWindowPartOrder })
        "
        @keydown.right.exact="
          handleDateTimeInputPartArrowNavigation($event, key, { order: averageWindowPartOrder })
        "
        @keydown.backspace.exact="
          handleDateTimeInputPartBackspaceNavigation($event, key, { order: averageWindowPartOrder })
        "
      />
      <span class="suffix">{{ $t(`strategy.strategy_alert.text.${unit}`) }}</span>
    </div>
  </div>
</template>

<style scoped src="@/components/strategies/alert/StrategyAlert.css"></style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
