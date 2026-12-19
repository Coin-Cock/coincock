<script setup>
import { computed } from 'vue'
import { fmtQty } from '@/components/tasks/taskDisplayFormatters'
import { closeAllText as text, closeAllDirectionText, readCloseAllConfig } from './closeAllConfig'
const props = defineProps({ task: Object })
const state = computed(() => props.task.closeall_state)
const config = computed(() => readCloseAllConfig(props.task.params.closeAllConfig))
const columns = computed(() =>
  ['value', 'profit', 'loss'].filter((key) => config.value.bases.includes(key)),
)
</script>
<template>
  <div v-if="state" class="info-message task-order-table">
    <div v-if="state.busy">{{ text(state.revision ? 'updating' : 'scanning') }}</div>
    <div v-else-if="state.scanError" class="text-red">{{ text('scan_failed') }}</div>
    <div v-else-if="state.awaitingConfirmation">{{ text('waiting') }}</div>
    <table v-if="state.revision">
      <thead>
        <tr>
          <th>{{ text('pair') }}</th>
          <th>{{ text('direction') }}</th>
          <th>{{ text('quantity') }}</th>
          <th v-for="key in columns" :key="key">{{ text(key) }}</th>
          <th v-if="!state.awaitingConfirmation">{{ text('filled') }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in state.rows" :key="row.symbol">
          <td>{{ row.base }}{{ task.params.marketType === 'SPOT' ? '/' : '-' }}{{ row.quote }}</td>
          <td :class="row.direction === 'SHORT' ? 'text-green' : 'text-red'">
            {{ closeAllDirectionText(row.direction) }}
          </td>
          <td>{{ fmtQty(row.quantity) }}</td>
          <td
            v-for="key in columns"
            :key="key"
            :class="key === 'loss' ? 'text-red' : key === 'profit' ? 'text-green' : ''"
          >
            {{ row[key] === undefined ? '--' : fmtQty(row[key]) }} {{ row[key + 'Unit'] }}
          </td>
          <td v-if="!state.awaitingConfirmation">{{ fmtQty(row.filled) }}</td>
        </tr>
      </tbody>
    </table>
    <div v-if="state.revision && !state.rows.length && !state.busy">{{ text('empty') }}</div>
  </div>
</template>
<style scoped src="@/assets/styles/tasklist.css"></style>
<style scoped src="@/assets/styles/task-order-table.css"></style>
