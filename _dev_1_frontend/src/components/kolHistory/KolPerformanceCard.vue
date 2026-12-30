<script setup>
import { computed, onScopeDispose, ref } from 'vue'
import FloatingTooltip from '@/components/shared/FloatingTooltip.vue'
import api from '@/services/api/client'
import { formatDateTimeInAppTimeZone } from '@/utils/appDateTime'
import { formatKolPrice } from './kolCallPriceDisplay'
import { kolText } from './useKolHistory'
import KolCandleChart from './KolCandleChart.vue'

const props = defineProps({ row: Object, minute: Number, url: String })
const emit = defineEmits(['expired'])
const roiLabel = computed(() => kolText + (props.row.exit_at ? 'closed_roi' : 'latest_roi'))
const chart = ref(null)
const fetching = ref(false)
const failed = ref(false)
let controller
const fields = computed(() => {
  const { entries, price, exit_at, exit_price, latest } = props.row
  const multiple = entries.length > 1
  return [
    ...entries.map((entry, index) => ({
      label: multiple ? 'numbered_entry_price' : 'entry_price',
      index: index + 1,
      price: entry.price,
    })),
    ...(multiple ? [{ label: 'average_price', price }] : []),
    ...(exit_at ? [{ label: 'exit_price', price: exit_price }] : []),
    { label: 'latest_price', price: latest },
  ]
})
let pending
function load() {
  if (chart.value || disposed || props.row.awaiting_close) return
  if (pending) return pending
  pending = fetchChart()
  return pending
}
async function fetchChart() {
  fetching.value = true
  controller = new AbortController()
  try {
    const { data } = await api.get(props.url, { signal: controller.signal, timeout: 45000 })
    if (!data.bars.length) failed.value = true
    else chart.value = data
  } catch (error) {
    if (disposed) return
    if (error.response?.status === 410) emit('expired')
    else failed.value = true
  } finally {
    fetching.value = false
    pending = null
  }
}
let disposed = false
onScopeDispose(() => {
  disposed = true
  controller?.abort()
})
defineExpose({ load })
</script>

<template>
  <article class="trade-panel performance">
    <div class="metrics">
      <div class="instrument">
        <span>{{ formatDateTimeInAppTimeZone(row.called_at, { includeSeconds: false }) }}</span>
        <strong>{{ row.market === 'PM' ? row.market_question : row.base + (row.market === 'SPOT' ? '/' : '-') + row.quote }}
          {{ $t(kolText + (row.market === 'FUTURES' ? 'open_' + row.side.toLowerCase() : 'buy')) }}
          <template v-if="row.market === 'PM'">{{ $t(kolText + row.side.toLowerCase()) }}</template>
        </strong>
      </div>
      <div v-for="{ label, price, index } in fields" :key="label + (index || '')">
        <span>{{ $t(kolText + label, { index }) }}</span>
        <strong>{{ price == null ? '--' : formatKolPrice(price, row.market) }}</strong>
      </div>
      <div>
        <FloatingTooltip v-if="row.entries.length > 1" width="min(320px, 90vw)">
          <span class="roi-label" tabindex="0">{{ $t(roiLabel) }}</span>
          <template #content><div class="tt-desc">{{ $t(kolText + 'multi_entry_roi_hint') }}</div></template>
        </FloatingTooltip>
        <span v-else>{{ $t(roiLabel) }}</span>
        <strong :class="{ 'kol-bull': Number(row.roi) > 0, 'kol-bear': Number(row.roi) < 0 }">
          {{ row.roi == null ? '--' : $n(Number(row.roi), { style: 'percent', minimumFractionDigits: 2, maximumFractionDigits: 2 }) }}
        </strong>
      </div>
    </div>
    <div class="chart">
      <KolCandleChart v-if="chart" :chart="chart" :row="row" :minute="minute" />
      <div v-else-if="row.awaiting_close" class="chart-notice">
        {{ $t(kolText + 'awaiting_close') }}
      </div>
      <button v-else type="button" :disabled="fetching" @click="load">
        {{ $t(kolText + (fetching ? 'fetching' : failed ? 'chart_retry' : 'chart_load')) }}
      </button>
    </div>
  </article>
</template>

<style scoped>
.performance { min-width: 0; padding: 14px; }
.metrics { display: flex; flex-wrap: wrap; gap: 12px 20px; font-size: 12px; color: var(--text-secondary); }
.metrics > div { flex: 1 0 auto; max-width: 100%; min-width: 0; overflow-wrap: anywhere; }
.roi-label { cursor: help; text-decoration: underline dotted; text-underline-offset: 3px; }
.metrics .instrument { flex: 2 1 150px; }
.metrics strong { display: block; margin-top: 4px; font-size: 14px; font-variant-numeric: tabular-nums; }
.metrics strong:not(.kol-bull, .kol-bear) { color: var(--text-primary); }
.chart { margin-top: 12px; border-radius: 8px; background: var(--bg-input); overflow: hidden; }
.chart button { display: block; width: 100%; padding: 20px; border: 0; background: none; color: var(--text-secondary); cursor: pointer; }
.chart-notice { padding: 16px; color: var(--text-secondary); font-size: 12px; text-align: center; }
.chart button:hover:enabled { color: var(--accent-gold); }
.chart button:disabled { cursor: wait; }
</style>
