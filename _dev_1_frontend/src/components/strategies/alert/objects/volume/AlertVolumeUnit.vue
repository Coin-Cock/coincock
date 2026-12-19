<script setup>
import { toRefs } from 'vue'

defineOptions({ inheritAttrs: false })

const props = defineProps([
  'alertVolumeUnitLocked',
  'alertVolumeUnitSelectorOptions',
  'isLocked',
  'lockClass',
])

const { alertVolumeUnitLocked, alertVolumeUnitSelectorOptions, isLocked, lockClass } = toRefs(props)

const volumeUnit = defineModel('volumeUnit')
</script>

<template>
  <div class="sub-setting order-entry-field flex-1">
    <label>{{ $t('strategy.strategy_alert.text.volume_unit') }}</label>
    <div
      class="alert-volume-unit-toggle"
      :class="[
        lockClass('volumeUnit'),
        { 'disabled-mode': isLocked('volumeUnit') || alertVolumeUnitLocked },
      ]"
    >
      <button
        v-for="option in alertVolumeUnitSelectorOptions"
        :key="option.value"
        type="button"
        class="alert-volume-unit-toggle__btn"
        :class="{ active: volumeUnit === option.value }"
        :disabled="isLocked('volumeUnit') || alertVolumeUnitLocked"
        @click="volumeUnit = option.value"
      >
        {{ option.label }}
      </button>
    </div>
  </div>
</template>

<style scoped src="@/components/strategies/alert/StrategyAlert.css"></style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
