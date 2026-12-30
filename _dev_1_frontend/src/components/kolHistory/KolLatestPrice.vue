<script setup>
import { computed, useId } from 'vue'
import FloatingTooltip from '@/components/shared/FloatingTooltip.vue'
import { benefitsFromRise, formatKolPrice } from './kolCallPriceDisplay'
import { kolText } from './useKolHistory'

const props = defineProps({
  row: { type: Object, required: true },
  price: String,
  performance: Object,
  alias: String,
  direction: { type: Array, required: true },
  updating: Boolean,
})
const faceId = useId()
const displayPrice = computed(() => props.price == null ? '--' : formatKolPrice(props.price, props.row.market))
</script>

<template>
  <span class="kol-latest-price">
    <FloatingTooltip v-if="performance" width="max-content" tooltip-class="kol-performance-tooltip">
      <span tabindex="0" class="kol-face" :class="performance.good ? 'kol-bull' : 'kol-bear'"
        :aria-label="$t(kolText + (performance.good ? 'performance_good' : 'performance_poor'))">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <defs>
            <radialGradient :id="`${faceId}-body`" cx="38%" cy="28%" r="74%">
              <stop offset="0%" class="kol-face__bright" />
              <stop offset="44%" class="kol-face__mid" />
              <stop offset="70%" stop-color="currentColor" />
              <stop offset="91%" class="kol-face__shade" />
              <stop offset="100%" class="kol-face__rim" />
            </radialGradient>
            <radialGradient :id="`${faceId}-shine`">
              <stop offset="0%" stop-color="white" stop-opacity=".82" />
              <stop offset="55%" stop-color="white" stop-opacity=".34" />
              <stop offset="100%" stop-color="white" stop-opacity="0" />
            </radialGradient>
          </defs>
          <circle cx="12" cy="12" r="11" :fill="`url(#${faceId}-body)`" />
          <ellipse cx="8.6" cy="6.1" rx="5.4" ry="2.9" transform="rotate(-31 8.6 6.1)"
            :fill="`url(#${faceId}-shine)`" />
          <path d="M9 9v1M15 9v1" stroke="black" stroke-width="2" stroke-linecap="round" />
          <path d="M18 13A6 6 0 0 1 6 13a1 1 0 0 1 2 0 4 4 0 0 0 8 0 1 1 0 0 1 2 0Z"
            :transform="performance.good ? undefined : 'translate(0 31) scale(1 -1)'" fill="black" />
        </svg>
      </span>
      <template #content>
        <i18n-t :keypath="kolText + 'performance_heading'" scope="global" tag="div" class="tt-title">
          <template #result><span :class="performance.good ? 'kol-bull' : 'kol-bear'">{{ $t(kolText + (performance.good ? 'performance_good' : 'performance_poor')) }}</span></template>
        </i18n-t>
        <i18n-t :keypath="kolText + 'performance_change'" scope="global" tag="div" class="tt-desc">
          <template #alias><span class="twitter-monitor-tooltip-token">{{ alias }}</span></template>
          <template #direction>
            <span class="twitter-monitor-tooltip-token">
              <span v-if="direction[0]">{{ direction[0] }}-</span>
              <span :class="benefitsFromRise(row) ? 'kol-bull' : 'kol-bear'">{{ direction[1] }}</span>
              <span v-if="direction[2]">-</span>
              <span v-if="direction[2]" :class="row.side === 'YES' ? 'kol-yes' : 'kol-no'">{{ direction[2] }}</span>
            </span>
          </template>
          <template #from>{{ formatKolPrice(row.price, row.market) }}</template>
          <template #to>{{ displayPrice }}</template>
          <template #change>{{ $t(kolText + (performance.rising ? 'performance_rise' : 'performance_fall')) }}<template v-if="performance.percent !== null"> {{ $n(performance.percent / 100, { style: 'percent', minimumFractionDigits: 2, maximumFractionDigits: 2 }) }}</template></template>
        </i18n-t>
      </template>
    </FloatingTooltip>
    <span>{{ updating && price === undefined ? $t(kolText + 'fetching') : displayPrice }}</span>
  </span>
</template>

<style scoped src="../twitterMonitor/twitter-monitor-tooltip-tokens.css"></style>
<style scoped>
.kol-latest-price { display: inline-flex; align-items: center; gap: .35em; }
.kol-face { display: inline-flex; cursor: help; }
.kol-face svg { width: 15px; height: 15px; filter: drop-shadow(0 1px 1px rgb(0 0 0 / 35%)); }
.kol-face__bright { stop-color: color-mix(in srgb, currentColor 57%, white); }
.kol-face__mid { stop-color: color-mix(in srgb, currentColor 88%, white); }
.kol-face__shade { stop-color: color-mix(in srgb, currentColor 68%, black); }
.kol-face__rim { stop-color: color-mix(in srgb, currentColor 86%, black); }
:global(.floating-tooltip.kol-performance-tooltip[role='tooltip']) {
  max-width: min(420px, calc(100vw - 16px));
}
</style>
