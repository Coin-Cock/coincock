<script setup>
import { ref, watch, onScopeDispose } from 'vue'
import KolStatsSummary from './KolStatsSummary.vue'
import AccountPagination from '@/components/account/AccountPagination.vue'
import FloatingTooltip from '@/components/shared/FloatingTooltip.vue'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import { kolText } from './useKolHistory'
import { useKolStats } from './useKolStats'
import KolPerformanceCard from './KolPerformanceCard.vue'

const props = defineProps({ kolId: { type: String, required: true }, alias: { type: String, required: true } })
const { path, order, sortBy, scope, saving, summary, busy, failed, expired, expire,
  loading, records, page, pages, loadPage, refresh, toggle } = useKolStats(props.kolId)
const sortKey = field => kolText + 'sort_' + field + (order[field] ? '_desc' : '_asc')
const parts = text => text.split(/\[([^\]]+)\]/)
const cards = ref([])
const batch = ref(null)
watch([loading, records], () => { batch.value = null }, { flush: 'sync' })
onScopeDispose(() => { batch.value = null })

async function loadCharts() {
  if (batch.value || loading.value || busy.value || expired.value) return
  const token = Symbol()
  batch.value = token
  const queue = [...cards.value]
  async function worker() {
    while (batch.value === token && !expired.value && queue.length) await queue.pop().load()
  }
  try {
    await Promise.all(Array.from({ length: Math.min(queue.length, 4) }, worker))
  } finally {
    if (batch.value === token) batch.value = null
  }
}
</script>

<template>
  <div class="kol-stats-actions">
    <div class="actions-group">
      <FloatingTooltip v-for="field in ['closed', 'unclosed']" :key="field" width="min(360px, 90vw)">
        <button type="button" class="smart-btn smart-btn-unified" :class="{ active: scope?.[field] }"
          :disabled="!scope || saving.has(field)" :aria-pressed="scope?.[field]" @click="toggle(field)">
          {{ $t(kolText + field) }}
        </button>
        <template #content>
          <div class="tt-desc stats-hint"><span v-for="(part, i) in parts($t(kolText + field + '_hint'))"
            :key="i" :class="{ 'twitter-monitor-tooltip-token': i % 2 }">{{ part }}</span></div>
        </template>
      </FloatingTooltip>
      <InfoIcon width="min(430px, 90vw)" tabindex="0" :aria-label="$t(kolText + 'stats')">
        <div class="tt-desc stats-hint"><span v-for="(part, i) in parts($t(kolText + 'match_hint', { alias: '[alias]' }))"
          :key="i" :class="{ 'twitter-monitor-tooltip-token': i % 2 }">{{ part === 'alias' ? alias : part }}</span></div>
      </InfoIcon>
    </div>
    <div class="actions-group actions-end">
      <button type="button" class="smart-btn smart-btn-unified"
        :disabled="!!batch || busy || loading || failed || expired || !records.some(row => !row.awaiting_close)" :aria-busy="!!batch"
        :title="$t(kolText + 'charts_hint')" @click="loadCharts">{{ $t(kolText + 'charts_all') }}</button>
      <FloatingTooltip width="min(300px, 90vw)">
        <button type="button" class="smart-btn smart-btn-unified" :disabled="busy || saving.size > 0"
          @click="refresh">{{ $t(kolText + 'refresh') }}</button>
        <template #content>
          <div class="tt-desc stats-hint"><span v-for="(part, i) in parts($t(kolText + 'refresh_hint'))"
            :key="i" :class="{ 'twitter-monitor-tooltip-token': i % 2 }">{{ part }}</span></div>
        </template>
      </FloatingTooltip>
      <FloatingTooltip v-for="field in ['time', 'roi']" :key="field" width="max-content">
        <button type="button" class="sort" :aria-pressed="order.active === field"
          :aria-label="$t(sortKey(field))" @click="sortBy(field)">
          <svg viewBox="0 0 34 24" aria-hidden="true" fill="currentColor">
            <path d="M5.7 1h2.7v22H6.3L.1 15.2l1.9-1.5 3.7 4.6Z"
              :transform="order[field] ? undefined : 'translate(0 24) scale(1 -1)'" />
            <path v-if="field === 'time'" d="M10 0h24v6.6h-1.3C32 2.8 31 1.5 27.8 1.5h-3.5v18.2c0 2.3.6 2.6 4.1 3V24H15.6v-1.3c3.5-.4 4.1-.7 4.1-3V1.5h-3.5C13 1.5 12 2.8 11.3 6.6H10Z" />
            <path v-else fill-rule="evenodd" d="M10 0h11.4c6 0 9.2 2.1 9.2 6.1 0 3.4-2.4 5.5-6.1 6.2l5.9 8c1.2 1.6 2.1 2.2 3.6 2.4V24h-6.9l-7.5-10.9h-2.1v6.7c0 2.2.4 2.5 3.3 2.9V24H10v-1.3c2.6-.4 3-.7 3-2.9V4.2c0-2.2-.4-2.5-3-2.9Zm7.5 1.6v10h2.2c4.1 0 6.1-1.7 6.1-5.2 0-3.3-1.8-4.9-5.7-4.9Z" />
          </svg>
        </button>
        <template #content>{{ $t(sortKey(field)) }}</template>
      </FloatingTooltip>
    </div>
  </div>
  <div v-if="busy" class="waiting" role="status">
    {{ $t(kolText + (!scope ? 'reading' : scope.unclosed ? 'waiting_prices' : 'waiting_history')) }}
  </div>
  <div v-else-if="expired" class="waiting" role="alert">{{ $t(kolText + 'stats_expired') }}</div>
  <KolStatsSummary v-else-if="summary" :summary="summary" />

  <Teleport defer to="#kol-stats-list">
    <section class="stats-list" :aria-busy="busy || loading">
      <button v-if="expired || failed" type="button" class="compact-gold-action" :disabled="saving.size > 0" @click="refresh">
        {{ $t(expired ? kolText + 'refresh' : 'ui.app.text.twitter_past_retry') }}
      </button>
      <div v-else-if="loading || busy || !records.length" class="stats-empty">
        {{ $t(loading || busy ? 'ui.app.text.loading' : kolText + 'empty_stats') }}
      </div>
      <template v-else>
        <KolPerformanceCard v-for="row in records" ref="cards" :key="row.id" :row="row" :minute="summary.minute"
          :url="path + '/' + summary.token + '/' + row.id + '/chart'" @expired="expire" />
      </template>
      <AccountPagination v-if="summary && pages > 1 && !failed && !expired" :model-value="page" :total-pages="pages"
        @update:model-value="loadPage($event)" />
    </section>
  </Teleport>
</template>

<style scoped src="../twitterMonitor/twitter-monitor-tooltip-tokens.css"></style>
<style scoped>
.kol-stats-actions, .actions-group { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.actions-end { margin-inline-start: auto; }
.sort { display: flex; align-items: center; justify-content: center; height: 24px; width: 24px;
  background: none; padding: 0; border: none; color: var(--text-secondary); cursor: pointer; }
.sort svg { display: block; height: 15px; width: 21.25px; }
.sort:hover { color: var(--text-primary); }
.sort[aria-pressed=true] { color: var(--accent-gold); }
.stats-hint { white-space: pre-line; line-height: 1.85; }
.waiting { color: var(--accent-red); margin-top: 10px; min-height: 24px; line-height: 24px; font-size: 12px; }
.stats-list { display: grid; gap: 12px; grid-template-columns: minmax(0, 1fr); }
.stats-empty { color: var(--text-secondary); text-align: center; padding: 20px; }
</style>
