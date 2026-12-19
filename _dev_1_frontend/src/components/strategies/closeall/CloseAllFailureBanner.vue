<script setup>
import { computed } from 'vue'
import { fmtQty } from '@/components/tasks/taskDisplayFormatters'
import { closeAllText as text } from './closeAllConfig'
const props = defineProps({ task: Object })
const failures = computed(() => props.task.closeall_state?.rows.filter((row) => row.failure) || [])
</script>
<template>
  <div v-if="['FAILED', 'PARTIAL'].includes(task.status)" class="error-message">
    <div>{{ text(task.status === 'PARTIAL' ? 'failure_partial_title' : 'failure_title') }}</div>
    <div v-if="task.closeall_state?.failure">{{ task.closeall_state.failure }}</div>
    <div v-for="row in failures" :key="row.symbol">
      {{
        text('child_failure_detail', {
          pair: `${row.base}${task.params.marketType === 'SPOT' ? '/' : '-'}${row.quote}`,
          filled: fmtQty(row.filled),
          quantity: fmtQty(row.quantity),
          reason: row.failure,
        })
      }}
    </div>
  </div>
</template>
<style scoped src="@/assets/styles/tasklist.css"></style>
