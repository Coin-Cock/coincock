<script setup>
import { fmtPrice, fmtQty } from '@/components/tasks/taskDisplayFormatters'
import { ladderText as text } from './useLadderForm'
const props = defineProps({ task: { type: Object, required: true } })
const price = (value) => Number(value) > 0 ? fmtPrice(Number(value) * (props.task.params.marketType === 'PM' ? 100 : 1)) : '--'
</script>
<template>
  <div v-if="task.realtime_stats?.rows?.length" class="info-message task-order-table">
    <table>
      <thead><tr><th>{{ text('pending_price') }}</th><th>{{ text('fill_state') }}</th><th>{{ text('actual_price') }}</th></tr></thead>
      <tbody>
        <tr v-for="row in task.realtime_stats.rows" :key="row.index">
          <td>{{ price(row.price) }}</td>
          <td><span :class="{ 'text-red': row.filled_qty > 0 && row.filled_qty < row.quantity * (1 - 1e-9) }">{{ fmtQty(row.filled_qty) }}</span> / {{ fmtQty(row.quantity) }}</td>
          <td>
            <div>{{ price(row.filled_price) }}</div>
            <div v-if="row.error" class="text-red ladder-order-error">
              {{ text(row.error.code === 'post_only_rejected' ? 'post_only_row_rejected' : 'order_failed') }}
              <template v-if="row.error.code !== 'post_only_rejected'">
                <div v-for="(detail, index) in row.error.details" :key="index">{{ detail }}</div>
              </template>
            </div>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
  <div v-if="task.ladder_error" class="error-message">
    {{ text(task.ladder_error.code) }}
  </div>
</template>
<style scoped src="@/assets/styles/tasklist.css"></style>
<style scoped src="@/assets/styles/task-order-table.css"></style>
<style scoped>
.ladder-order-error { margin-top: 4px; max-width: 320px; white-space: normal; overflow-wrap: anywhere; }
</style>
