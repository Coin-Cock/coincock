<script setup>
import {
  getCondValueText,
  getCondIntentText,
  getCondOrderTypeText,
  getCondProgressText,
  getCondSummaryText,
} from './TaskCard_Detail_Cond.helpers'

defineProps({
  task: { type: Object, required: true },
})
</script>

<template>
  <div class="info-row">
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.value_label') }}</strong
      ><span
        >{{ getCondValueText(task)
        }}<span class="task-subtext" style="margin-left: 8px">{{
          getCondOrderTypeText(task)
        }}</span></span
      >
    </div>
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.intention') }}</strong
      ><span>{{ getCondIntentText(task) }}</span>
    </div>
  </div>

  <div class="info-row">
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.summary') }}</strong
      ><span v-html="getCondSummaryText(task)"></span>
    </div>
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.schedule') }}</strong
      ><span style="font-size: inherit" v-html="getCondProgressText(task)"></span>
    </div>
  </div>
</template>

<style scoped src="@/assets/styles/tasklist.css"></style>
