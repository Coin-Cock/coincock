<script setup>
import { computed } from 'vue'

const props = defineProps({
  accounts: { type: Array, default: () => [] },
  rows: { type: Array, default: () => [] },
  selectedAccountId: { type: String, default: '' },
})

const emit = defineEmits(['select'])

const accountMap = computed(() => {
  const nextMap = new Map()
  props.accounts.forEach((account) => {
    if (account?.id) nextMap.set(String(account.id), account)
  })
  return nextMap
})

const normalizedRows = computed(() => {
  const used = new Set()
  const rows = (Array.isArray(props.rows) ? props.rows : []).map((row, index) => {
    const items = (Array.isArray(row?.items) ? row.items : [])
      .map((item) => String(item || '').trim())
      .filter((accountId) => {
        if (!accountMap.value.has(accountId) || used.has(accountId)) return false
        used.add(accountId)
        return true
      })
    return {
      id: String(row?.id || `twitter-monitor-account-row-${index + 1}`),
      items,
    }
  })
  const missingItems = props.accounts
    .map((account) => String(account?.id || '').trim())
    .filter((accountId) => accountId && !used.has(accountId))
  if (!rows.length || missingItems.length) {
    rows.push({
      id: 'twitter-monitor-account-row-missing',
      items: missingItems,
    })
  }
  return rows
})

const getAccountLabel = (account) => account?.nickname || account?.name || account?.accountId || account?.id
</script>

<template>
  <div class="twitter-monitor-account-panel">
    <div class="form-item account-header twitter-monitor-account-panel__header">
      <div class="account-selector-group full-width twitter-monitor-account-selector">
        <template v-for="(row, rowIndex) in normalizedRows" :key="row.id">
          <div
            v-if="rowIndex > 0 || row.items.length === 0"
            class="flex-break"
            :class="{ 'account-flex-empty-row': row.items.length === 0 }"
          ></div>
          <template v-for="accountId in row.items" :key="accountId">
            <input
              :id="`twitter-monitor-account-${accountId}`"
              class="account-radio-input"
              type="radio"
              name="twitter-monitor-account"
              :checked="selectedAccountId === accountId"
              @change="emit('select', accountId)"
            />
            <label
              :for="`twitter-monitor-account-${accountId}`"
              class="account-radio-label twitter-monitor-account-selector__chip"
            >
              {{ getAccountLabel(accountMap.get(accountId)) }}
            </label>
          </template>
        </template>
      </div>
    </div>
  </div>
</template>

<style scoped>
.twitter-monitor-account-panel {
  padding: 0 6px 6px;
}

.twitter-monitor-account-panel__header {
  margin-bottom: 0;
  padding: 0;
}

.twitter-monitor-account-selector {
  --account-selector-inline-end-reserve: 0;
}

.twitter-monitor-account-selector__chip {
  border-color: color-mix(in srgb, var(--text-primary) 62%, var(--border-color));
  background: color-mix(in srgb, var(--text-primary) 8%, var(--bg-input));
  color: var(--text-primary);
}

.account-radio-input:checked + .twitter-monitor-account-selector__chip {
  color: var(--text-primary);
  border-color: var(--text-primary);
  background: color-mix(in srgb, var(--text-primary) 12%, var(--bg-card));
  font-weight: 700;
}
</style>
