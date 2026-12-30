<script setup>
import { tGlobal } from '@/i18n'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import { kolText } from './useKolHistory'

const props = defineProps({ summary: { type: Object, required: true } })
const fields = ['wins', 'losses', 'avg_win', 'avg_loss', 'payoff', 'expectancy']
const percent = { style: 'percent', minimumFractionDigits: 2, maximumFractionDigits: 2, signDisplay: 'exceptZero' }
function ratio(field) {
  const stats = props.summary
  if (stats.wins && !stats.losses) return tGlobal(kolText + 'infinity')
  return stats[field] == null ? '--' : Number(stats[field]).toFixed(2)
}
function tone(field) {
  if (field === 'payoff') return ''
  if (field === 'wins') return 'kol-bull'
  if (field === 'losses') return 'kol-bear'
  const value = Number(props.summary[field])
  return value > 0 ? 'kol-bull' : value < 0 ? 'kol-bear' : ''
}
</script>

<template>
  <div class="stats-totals">
    <div v-for="field in fields" :key="field">
      <div class="metric-label">
        {{ $t(kolText + field) }}
        <InfoIcon v-if="field !== 'wins' && field !== 'losses'" tabindex="0"
          :aria-label="$t(kolText + field)" width="min(340px, 90vw)">
          <div class="tt-desc">{{ $t(kolText + field + '_hint') }}</div>
          <template v-if="field === 'payoff'">
            <div class="tt-title">{{ $t(kolText + 'factor', { value: ratio('factor') }) }}</div>
            <div class="tt-desc">{{ $t(kolText + 'factor_hint') }}</div>
          </template>
        </InfoIcon>
      </div>
      <strong :class="tone(field)">
        <template v-if="field === 'wins' || field === 'losses'">
          {{ $t(kolText + 'count', { countValue: summary[field], percent: summary.priced ? (summary[field] * 100 / summary.priced).toFixed(2) : '0.00' }) }}
        </template>
        <template v-else-if="field === 'payoff'">
          {{ summary.payoff == null ? ratio(field) : $t(kolText + 'ratio', { value: ratio(field) }) }}
        </template>
        <template v-else>{{ summary[field] == null ? '--' : $n(Number(summary[field]), percent) }}</template>
      </strong>
    </div>
  </div>
</template>

<style scoped>
.stats-totals { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px 10px;
  margin-top: 12px; padding-top: 12px; border-top: 1px solid var(--border-color);
  font-size: 12px; color: var(--text-secondary); overflow-wrap: anywhere; }
.metric-label { display: flex; align-items: center; gap: 4px; }
.stats-totals > :nth-child(even) { text-align: end; }
.stats-totals > :nth-child(even) .metric-label { justify-content: flex-end; }
.stats-totals strong { display: block; font-size: 20px; margin-top: 5px; font-variant-numeric: tabular-nums; }
.stats-totals strong:not(.kol-bull, .kol-bear) { color: var(--text-primary); }
</style>
