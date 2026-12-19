<script setup>
import { getWickIntent, getWickStatus, getWickValue } from './TaskCard_Detail_Wick.helpers'

defineProps({
  task: { type: Object, required: true },
})
</script>

<template>
  <div class="info-row">
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.intention') }}</strong>
      <span style="font-size: 11px" v-html="getWickIntent(task.params)"></span>
    </div>
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.value_per_step') }}</strong>
      <span style="font-size: 11px" v-html="getWickValue(task.params)"></span>
    </div>
  </div>

  <div class="info-row">
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.swimming_frequency') }}</strong>
      <span>
        {{ task.params.frequency }}s
        <span
          v-if="
            task.params.priceReqValue !== undefined &&
            task.params.priceReqValue !== null &&
            String(task.params.priceReqValue).trim() !== ''
          "
          class="task-subtext"
          style="margin-left: 8px"
        >
          {{ $t('ui.task_card.text.required_change_threshold') }}
          {{ (task.params.priceReqCondition || '>=') === '<=' ? '≤' : '≥' }}
          {{ task.params.priceReqValue }}
        </span>
      </span>
    </div>
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.pin_offset_ratio') }}</strong>
      <span v-if="String(task.params.offsetMode || 'PCT').toUpperCase() === 'DIST'">
        {{ task.params.offsetDistance ?? '--' }} USD
      </span>
      <span v-else>{{ task.params.offsetPct }}%</span>
    </div>
  </div>

  <div class="info-row">
    <div
      class="info-item left-col-fix"
      style="display: flex; flex-direction: row; align-items: baseline; overflow: visible"
    >
      <strong style="white-space: nowrap; margin-right: 4px">{{
        $t('ui.task_card.text.departure_progress')
      }}</strong>
      <span
        style="white-space: normal; line-height: 1.2"
        v-html="getWickStatus(task, 'S1')"
      ></span>
    </div>
    <div
      class="info-item right-col-fix"
      style="display: flex; flex-direction: row; align-items: baseline; overflow: visible"
    >
      <strong style="white-space: nowrap; margin-right: 4px">{{
        $t('ui.task_card.text.entry_progress')
      }}</strong>
      <span
        style="white-space: normal; line-height: 1.2"
        v-html="getWickStatus(task, 'S2')"
      ></span>
    </div>
  </div>
</template>

<style scoped src="@/assets/styles/tasklist.css"></style>
