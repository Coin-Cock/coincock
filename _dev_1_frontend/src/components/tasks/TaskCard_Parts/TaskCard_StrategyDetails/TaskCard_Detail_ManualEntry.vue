<script setup>
import { fmtVal, getActionLabel } from '@/components/tasks/taskDisplayFormatters'
import { getManualAvgPrice, getManualEntryProgressText } from './TaskCard_Detail_Manual.helpers'

defineProps({
  task: { type: Object, required: true },
})
</script>

<template>
  <div class="info-row">
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.value_label') }}</strong>
      <span>{{ fmtVal(task.params) }}</span>
    </div>
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.intention') }}</strong>
      <span>{{ getActionLabel(task.params) }}</span>
    </div>
  </div>

  <div class="info-row">
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.average_opening_price') }}</strong
      ><span>{{ getManualAvgPrice(task) }}</span>
    </div>
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.schedule') }}</strong>
      <span style="font-size: inherit">{{ getManualEntryProgressText(task) }}</span>
    </div>
  </div>
</template>

<style scoped src="@/assets/styles/tasklist.css"></style>
