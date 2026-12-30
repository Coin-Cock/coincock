<script setup>
import { useId } from 'vue'

defineProps({
  marketType: String,
  isPredictionMarket: Boolean,
  futuresAction: String,
  futuresSide: String,
  outcomeSide: String,
  pmOutcomeLabels: Object,
  isLocked: { type: Function, required: true },
  lockClass: { type: Function, required: true },
})
defineEmits(['change-futures-action', 'change-futures-side', 'change-spot-side', 'change-pm-side'])

const id = useId()
</script>

<template>
  <div class="form-item-group">
    <template v-if="isPredictionMarket">
      <div class="split-labels-row chase-pm-split-labels">
        <label class="flex-1">{{ $t('ui.app.text.prediction_markets_direction_label') }}</label>
        <label class="flex-1">{{ $t('ui.app.text.prediction_markets_outcome_label') }}</label>
      </div>
      <div class="split-inputs-row chase-pm-split-row">
        <div class="segmented-control pm-direction-control flex-1" :class="lockClass('futuresSide')">
          <input
            autocomplete="off"
            type="radio"
            :id="id + '-chase_pm_buy'"
            value="BUY"
            :checked="futuresSide === 'BUY'"
            @change="$emit('change-pm-side', 'BUY')"
            :disabled="isLocked('futuresSide')"
          />
          <label :for="id + '-chase_pm_buy'">{{ $t('ui.app.text.prediction_markets_side_buy') }}</label>
          <input
            autocomplete="off"
            type="radio"
            :id="id + '-chase_pm_sell'"
            value="SELL"
            :checked="futuresSide === 'SELL'"
            @change="$emit('change-pm-side', 'SELL')"
            :disabled="isLocked('futuresSide')"
          />
          <label :for="id + '-chase_pm_sell'">{{ $t('ui.app.text.prediction_markets_side_sell') }}</label>
        </div>
        <div class="segmented-control pm-outcome-control flex-1 disabled-mode">
          <input autocomplete="off" type="radio" :id="id + '-chase_pm_outcome_yes'" value="YES" :checked="outcomeSide === 'YES'" disabled />
          <label :for="id + '-chase_pm_outcome_yes'">{{ pmOutcomeLabels.left }}</label>
          <input autocomplete="off" type="radio" :id="id + '-chase_pm_outcome_no'" value="NO" :checked="outcomeSide === 'NO'" disabled />
          <label :for="id + '-chase_pm_outcome_no'">{{ pmOutcomeLabels.right }}</label>
        </div>
      </div>
    </template>
    <template v-else-if="marketType === 'SPOT'">
      <div class="label-row">
        <label>{{ $t('strategy.strategy_chase.text.spot_direction') }}</label>
      </div>
      <div class="segmented-control order-entry-direction" :class="lockClass('futuresSide')">
        <input
          autocomplete="off"
          type="radio"
          :id="id + '-chase_spot_buy'"
          value="BUY"
          :checked="futuresSide === 'BUY'"
          @change="$emit('change-spot-side', 'BUY')"
          :disabled="isLocked('futuresSide')"
        />
        <label :for="id + '-chase_spot_buy'" class="BUY">{{
          $t('strategy.strategy_chase.text.buy')
        }}</label>
        <input
          autocomplete="off"
          type="radio"
          :id="id + '-chase_spot_sell'"
          value="SELL"
          :checked="futuresSide === 'SELL'"
          @change="$emit('change-spot-side', 'SELL')"
          :disabled="isLocked('futuresSide')"
        />
        <label :for="id + '-chase_spot_sell'" class="SELL">{{
          $t('strategy.strategy_chase.text.sell')
        }}</label>
      </div>
    </template>
    <template v-else>
      <div class="split-labels-row">
        <label class="flex-1">{{ $t('strategy.strategy_chase.text.position') }}</label>
        <label class="flex-1">{{ $t('strategy.strategy_chase.text.direction') }}</label>
      </div>
      <div class="split-inputs-row">
        <div class="segmented-control flex-1" :class="lockClass('futuresAction')">
          <input
            autocomplete="off"
            type="radio"
            :id="id + '-fOpen'"
            value="OPEN"
            :checked="futuresAction === 'OPEN'"
            @change="$emit('change-futures-action', 'OPEN')"
            :disabled="isLocked('futuresAction')"
          /><label :for="id + '-fOpen'">{{ $t('strategy.strategy_chase.text.open_a_position') }}</label>
          <input
            autocomplete="off"
            type="radio"
            :id="id + '-fClose'"
            value="CLOSE"
            :checked="futuresAction === 'CLOSE'"
            @change="$emit('change-futures-action', 'CLOSE')"
            :disabled="isLocked('futuresAction')"
          /><label :for="id + '-fClose'">{{ $t('strategy.strategy_chase.text.close_position') }}</label>
        </div>

        <div class="segmented-control flex-1 order-entry-direction" :class="lockClass('futuresSide')">
          <input
            autocomplete="off"
            type="radio"
            :id="id + '-fBuy'"
            value="BUY"
            :checked="futuresSide === 'BUY'"
            @change="$emit('change-futures-side', 'BUY')"
            :disabled="isLocked('futuresSide')"
          /><label :for="id + '-fBuy'" :class="futuresSide">
            <span class="order-entry-side-text is-stacked">{{
              futuresAction === 'OPEN'
                ? $t('strategy.strategy_chase.text.open_long')
                : $t('strategy.strategy_chase.text.empty')
            }}</span>
          </label>
          <input
            autocomplete="off"
            type="radio"
            :id="id + '-fSell'"
            value="SELL"
            :checked="futuresSide === 'SELL'"
            @change="$emit('change-futures-side', 'SELL')"
            :disabled="isLocked('futuresSide')"
          /><label :for="id + '-fSell'" :class="futuresSide">
            <span class="order-entry-side-text is-stacked">{{
              futuresAction === 'OPEN'
                ? $t('strategy.strategy_chase.text.open_short')
                : $t('strategy.strategy_chase.text.pinduo')
            }}</span>
          </label>
        </div>
      </div>
    </template>
  </div>
</template>

<style scoped src="./orderEntryDirection.css"></style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
