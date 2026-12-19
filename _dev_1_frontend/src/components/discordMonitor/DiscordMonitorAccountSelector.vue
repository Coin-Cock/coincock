<script setup>
import { computed } from 'vue'

const props = defineProps({
  accounts: { type: Array, default: () => [] },
  rows: { type: Array, default: () => [] },
  selectedAccountId: { type: String, default: '' },
})

const emit = defineEmits(['select'])

const accountMap = computed(
  () => new Map(props.accounts.map((account) => [String(account?.id || ''), account])),
)

const normalizedRows = computed(() => {
  const used = new Set()
  const rows = props.rows.map((row, index) => ({
    id: String(row?.id || `discord-monitor-account-row-${index + 1}`),
    items: (Array.isArray(row?.items) ? row.items : [])
      .map((item) => String(item || '').trim())
      .filter((id) => id && accountMap.value.has(id) && !used.has(id) && Boolean(used.add(id))),
  }))
  const missing = props.accounts
    .map((account) => String(account?.id || '').trim())
    .filter((id) => id && !used.has(id))
  if (!rows.length || missing.length)
    rows.push({ id: 'discord-monitor-account-row-missing', items: missing })
  return rows
})

const getAccountLabel = (account) =>
  account?.nickname || account?.botDisplayName || account?.botUsername || account?.id
</script>

<template>
  <div class="discord-monitor-account-panel">
    <div class="form-item account-header discord-monitor-account-panel__header">
      <div class="account-selector-group full-width discord-monitor-account-selector">
        <template v-for="(row, rowIndex) in normalizedRows" :key="row.id">
          <div v-if="rowIndex > 0 || row.items.length === 0" class="flex-break"></div>
          <template v-for="accountId in row.items" :key="accountId">
            <input
              :id="`discord-monitor-account-${accountId}`"
              class="account-radio-input"
              type="radio"
              name="discord-monitor-account"
              :checked="selectedAccountId === accountId"
              @change="emit('select', accountId)"
            />
            <label
              :for="`discord-monitor-account-${accountId}`"
              class="account-radio-label discord-monitor-account-selector__chip"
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
.discord-monitor-account-panel {
  padding: 0 6px 6px;
}
.discord-monitor-account-panel__header {
  margin-bottom: 0;
  padding: 0;
}
.discord-monitor-account-selector {
  --account-selector-inline-end-reserve: 0;
}
.discord-monitor-account-selector__chip {
  border-color: color-mix(in srgb, #5865f2 72%, var(--border-color));
  background: color-mix(in srgb, #5865f2 10%, var(--bg-input));
  color: var(--text-primary);
}
</style>
