<script setup>
import { toRefs } from 'vue'
import CustomSelect from '@/components/shared/CustomSelect.vue'

defineOptions({ inheritAttrs: false })

const props = defineProps([
  'alertVolatilityWindowUnitMeta',
  'isLocked',
  'lockClass',
  'volDirectionOptions',
])

const { alertVolatilityWindowUnitMeta, isLocked, lockClass, volDirectionOptions } = toRefs(props)

const volatilityDirection = defineModel('volatilityDirection')

const volatilityMin = defineModel('volatilityMin')

const volatilitySec = defineModel('volatilitySec')
</script>

<template>
  <div class="split-settings order-entry-aligned-fields" style="grid-template-columns: minmax(0, 3fr) repeat(2, minmax(0, 2fr))">
    <!-- 第一列：波动方向 (Flex 3) -->
    <div class="sub-setting order-entry-field">
      <label>{{ $t('strategy.strategy_alert.text.fluctuation_direction') }}</label>
      <div class="custom-select-wrapper" :class="lockClass('volatilityDirection')">
        <CustomSelect
          v-model="volatilityDirection"
          :options="volDirectionOptions"
          storage-key="alert_volatility_direction"
          :disabled="isLocked('volatilityDirection')"
        />
      </div>
    </div>
    <!-- 第二列：分 (Flex 2) -->
    <div class="sub-setting order-entry-field">
      <label>{{ $t('strategy.strategy_alert.text.time_window') }}</label>
      <div class="input-wrapper suffix-input" :class="lockClass('volatilityTime')">
        <input
          autocomplete="off"
          v-number-input
          min="0"
          type="number"
          v-model="volatilityMin"
          placeholder="0"
          class="no-border"
          :disabled="isLocked('volatilityTime')"
        />
        <span class="suffix">{{ alertVolatilityWindowUnitMeta.primaryUnitText }}</span>
      </div>
    </div>
    <!-- 第三列：秒 (Flex 2) -->
    <div class="sub-setting order-entry-field">
      <label>&nbsp;</label>
      <div class="input-wrapper suffix-input" :class="lockClass('volatilityTime')">
        <input
          autocomplete="off"
          v-number-input
          min="0"
          type="number"
          v-model="volatilitySec"
          placeholder="60"
          class="no-border"
          :disabled="isLocked('volatilityTime')"
        />
        <span class="suffix">{{ alertVolatilityWindowUnitMeta.secondaryUnitText }}</span>
      </div>
    </div>
  </div>
</template>

<style scoped src="@/components/strategies/alert/StrategyAlert.css"></style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
