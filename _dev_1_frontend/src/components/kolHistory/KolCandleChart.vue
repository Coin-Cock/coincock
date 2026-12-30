<script setup>
import { computed, inject, onMounted, onScopeDispose, ref } from 'vue'
import TooltipJumpButton from '@/components/shared/TooltipJumpButton.vue'
import { decimalText, markerLayout, extremeLayout } from './kolChartLayout'
import { formatDateTimeInAppTimeZone } from '@/utils/appDateTime'
import { formatKolPrice } from './kolCallPriceDisplay'
import { kolText, useKolHistory } from './useKolHistory'

const props = defineProps({ chart: Object, row: Object, minute: Number })
const identity = inject('kolChartIdentity')
const kol = useKolHistory()
const host = ref()
const width = ref(720)
const cardSizes = ref({})
const hovered = ref(null)
const ohlc = ['candle_open', 'candle_high', 'candle_low', 'candle_close']
const direction = (open, close) => close === open ? 'flat' : close > open ? 'kol-bull' : 'kol-bear'
const displayPrice = value => value == null ? '--' : formatKolPrice(value, props.row.market)
// 按各列最长的报价预留空间，避免窄屏悬停时换行把图表推离光标。
const priceSamples = computed(() => ohlc.map((_, index) => {
  const prices = props.chart.bars.map(bar => displayPrice(decimalText(bar[index + 1])))
  return prices.reduce((longest, price) => price.length > longest.length ? price : longest)
}))
const observer = new ResizeObserver(entries => {
  for (const { target, contentRect } of entries) {
    if (target === host.value) {
      width.value = Math.max(280, contentRect.width)
    } else if (target.offsetWidth && target.offsetHeight) {
      cardSizes.value[target.dataset.index] = { width: target.offsetWidth, height: target.offsetHeight }
    }
  }
})
onMounted(() => {
  observer.observe(host.value)
  for (const card of host.value.querySelectorAll('.source-card')) observer.observe(card)
})
onScopeDispose(() => observer.disconnect())
const time = value => formatDateTimeInAppTimeZone(value, { includeSeconds: false })
const points = computed(() => [
  ...props.row.entries.map(entry => ({ kind: 'entry', time: Date.parse(entry.time), price: entry.price, source: entry.source })),
  ...(props.row.exit_at ? [{ kind: 'exit', time: Date.parse(props.row.exit_at), price: props.row.exit_price, source: props.row.exit_source }] : []),
  { kind: 'latest_price', time: props.minute + 59999, price: props.row.latest },
])
const plot = computed(() => {
  const { bars, step } = props.chart
  let low = Infinity, high = -Infinity
  let start = bars[0][0], end = bars.at(-1)[0] + step
  for (const bar of bars) {
    low = Math.min(low, bar[3])
    high = Math.max(high, bar[2])
  }
  for (const p of points.value) {
    start = Math.min(start, p.time)
    end = Math.max(end, p.time)
    if (p.price != null) {
      low = Math.min(low, Number(p.price))
      high = Math.max(high, Number(p.price))
    }
  }
  const scale = (width.value - 44) / (end - start)
  const x = t => 22 + (t - start) * scale
  const y = price => high === low ? 106 : 18 + (high - price) * 176 / (high - low)
  const center = t => x(t + step / 2)
  const markers = points.value.map((p, i) => {
    const candle = bars.find(b => p.time >= b[0] && p.time < b[0] + step)
    const cx = x(candle ? candle[0] + step / 2 : p.time)
    const cy = y(p.price ?? candle?.[4] ?? low)
    return { ...p, cx, cy, index: i + 1, preview: props.chart.previews[i + 1] }
  })
  const { groups, height } = markerLayout(markers, width.value, cardSizes.value)
  const { labels, above, below } = extremeLayout(bars, center, y, width.value, value => formatKolPrice(value, props.row.market))
  const offset = height + above + 8
  return { x, y, center, markers, groups, labels, offset, height: offset + 210 + below,
    body: Math.max(1, scale * step * .68), start, end }
})

function inspectCandle(event) {
  if (event.target.closest('.source-card')) {
    hovered.value = null
    return
  }
  const rect = event.currentTarget.getBoundingClientRect()
  const { start, end } = plot.value
  const x = (event.clientX - rect.left) / rect.width * width.value
  const fraction = Math.max(0, Math.min(1, (x - 22) / (width.value - 44)))
  const timestamp = Math.min(end - 1, start + fraction * (end - start))
  hovered.value = props.chart.bars.find(([t]) => t <= timestamp && timestamp < t + props.chart.step) ?? null
}
</script>

<template>
  <div ref="host" class="candles" @pointermove="inspectCandle" @pointerenter="inspectCandle"
    @pointerleave="hovered = null" @pointercancel="hovered = null">
    <header>
      <strong>{{ chart.level }}</strong>
      <div class="ohlc" :class="hovered ? direction(hovered[1], hovered[4]) : 'inactive'">
        <span v-for="(key, i) in ohlc" :key="key">
          <span class="ohlc-label">{{ $t(kolText + key) }}</span>
          <span class="quote"><span aria-hidden="true">{{ priceSamples[i] }}</span>
            <span v-if="hovered">{{ displayPrice(decimalText(hovered[i + 1])) }}</span>
          </span>
        </span>
      </div>
      <span class="provider">
        <span v-if="chart.provider === 'polymarket'" class="sampled">{{ $t(kolText + 'sampled') }}</span>
        {{ chart.provider }}
      </span>
    </header>
    <svg :viewBox="'0 0 ' + width + ' ' + plot.height" role="group" :aria-label="$t(kolText + 'stats')">
      <path v-for="g in plot.groups" :key="'link' + g.index" :class="g.kind"
        :d="g.link + ' V' + plot.offset"
        fill="none" stroke="currentColor" stroke-dasharray="3 3" opacity=".8" />
      <g :transform="'translate(0 ' + plot.offset + ')'">
        <path v-for="i in 5" :key="i" :d="'M12 ' + (18 + (i-1)*44) + 'h' + (width-24)"
          stroke="var(--border-color)" stroke-dasharray="4 4" />
        <g v-for="[t, o, h, l, c] in chart.bars" :key="t" :transform="'translate(' + plot.x(t + chart.step/2) + ' 0)'"
          :class="direction(o, c)">
          <line :y1="plot.y(h)" :y2="plot.y(l)" stroke="currentColor" />
          <rect :x="-plot.body/2" :y="plot.y(Math.max(o,c))" :width="plot.body"
            :height="Math.max(1, Math.abs(plot.y(c)-plot.y(o)))" fill="currentColor" />
        </g>
        <g v-for="p in plot.markers" :key="p.index" :class="p.kind">
          <line :x1="p.cx" :x2="p.cx" y1="0" :y2="p.cy" stroke="currentColor" stroke-dasharray="3 3" />
          <circle v-if="p.price != null" :cx="p.cx" :cy="p.cy" r="4" fill="currentColor" stroke="var(--bg-input)" />
        </g>
        <g v-for="(point, i) in plot.labels" :key="'price' + i" class="extreme">
          <line :x1="point.cx" :x2="point.x" :y1="point.cy" :y2="point.ty" stroke="currentColor" opacity=".7" />
          <text :x="point.x" :y="point.ty + 3.5" text-anchor="middle">{{ point.text }}</text>
        </g>
        <line v-if="hovered" :x1="plot.center(hovered[0])" :x2="plot.center(hovered[0])"
          y1="0" y2="210" stroke="var(--text-primary)" stroke-dasharray="4 4" opacity=".7" />
      </g>
      <g v-for="g in plot.groups" :key="'marker' + g.index" :class="g.kind">
        <foreignObject v-if="g.source" :x="g.left" :y="g.top" :width="g.width" :height="g.height">
          <div xmlns="http://www.w3.org/1999/xhtml" class="source-card" :data-index="g.index"
            :style="{ maxWidth: g.maxWidth + 'px' }" @pointerenter="hovered = null">
            <div class="source-head">
              <b class="source-index">{{ g.index }}</b>
              <span class="source-avatar">
                <img v-if="identity.avatar" :src="identity.avatar" alt="" />
                <template v-else>{{ identity.initial }}</template>
              </span>
              <span class="source-price" :title="displayPrice(g.price)">{{ displayPrice(g.price) }}</span>
              <TooltipJumpButton :label="$t(kolText + 'open_source')" :title="$t(kolText + 'open_source')"
                @click.stop="kol.navigate(g.source)" />
            </div>
            <div class="source-text" dir="auto">{{ !g.preview.text ? $t(kolText + 'source_empty')
              : g.preview.truncated ? $t(kolText + 'source_excerpt', { text: g.preview.text }) : g.preview.text }}</div>
          </div>
        </foreignObject>
        <template v-else>
          <rect :x="g.left" :y="g.top" :width="g.width" :height="g.height" rx="9" fill="var(--bg-input)" stroke="currentColor" />
          <text :x="g.left + g.width / 2" :y="g.top + 12.5" text-anchor="middle" fill="currentColor">{{ g.label }}</text>
        </template>
      </g>
    </svg>
    <div class="axis"><span>{{ time(plot.start) }}</span><span>{{ time(Math.min(plot.end, minute + 59999)) }}</span></div>
    <div class="legend">
      <div v-for="p in plot.markers" :key="p.index" :class="p.kind">
        <b>{{ p.index }} · {{ $t(kolText + p.kind) }}</b>
        <strong>{{ displayPrice(p.price) }}</strong>
        <span>{{ time(p.time) }}</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.candles { color: var(--text-secondary); font-size: 11px; font-variant-numeric: tabular-nums; padding-block: 10px; }
header, .axis, .legend, .legend div { display: flex; gap: 8px; align-items: baseline; flex-wrap: wrap; }
header, .axis, .legend { padding-inline: 12px; }
header { margin-bottom: 8px; flex-wrap: nowrap; align-items: flex-start; line-height: 1.4; }
.provider { margin-inline-start: auto; flex: none; text-align: end; }
.ohlc { display: flex; gap: 3px 9px; flex-wrap: wrap; min-width: 0; }
.ohlc > span { display: flex; gap: 4px; white-space: nowrap; }
.ohlc.inactive, .quote > :first-child { visibility: hidden; }
.quote { display: grid; }
.quote > span { grid-area: 1 / 1; }
.sampled { display: inline-block; margin-inline-end: 4px; }
@container (max-width: 480px) {
  .sampled { display: block; margin-inline-end: 0; }
}
.ohlc-label, .flat { color: var(--text-primary); }
header strong, .latest_price { color: var(--accent-gold); }
.candles > svg { display: block; width: 100%; }
.candles { container-type: inline-size; }
.extreme text, .source-price { font-family: inherit; font-size: 10px; font-weight: 400; color: var(--text-primary); }
.extreme text { fill: currentColor; stroke: var(--bg-input); stroke-width: 3px; paint-order: stroke; }
.source-price { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.source-card { box-sizing: border-box; width: max-content; min-width: 148px; padding: 7px 9px; border-radius: 8px;
  border: 1px solid color-mix(in srgb, currentColor 48%, var(--border-color));
  background: linear-gradient(125deg, color-mix(in srgb, currentColor 7%, var(--bg-card)), var(--bg-card) 62%); }
.source-card:is(:hover, :focus-within) { border-color: currentColor; }
.source-head :deep(.tooltip-jump-btn) { width: 20px; height: 20px; margin: 0; }
.source-head :deep(.tooltip-jump-btn svg) { width: 16px; height: 16px; }
.source-head { display: flex; align-items: center; gap: 6px; margin-bottom: 5px; }
.source-avatar { flex: none; width: 20px; height: 20px; border-radius: 50%; overflow: hidden;
  display: grid; place-items: center; background: var(--bg-input); color: var(--text-primary); }
.source-avatar img { width: 100%; height: 100%; object-fit: cover; }
.source-index { background: color-mix(in srgb, currentColor 16%, var(--bg-card)); padding: 2px 6px; border-radius: 5px;
  font-size: 11px; line-height: 14px; }
.source-text { font-size: 11px; line-height: 14px; color: var(--text-primary); overflow-wrap: anywhere;
  display: -webkit-box; -webkit-line-clamp: 4; -webkit-box-orient: vertical; overflow: hidden; }
.axis { justify-content: space-between; }
.legend { margin-top: 12px; gap: 8px 20px; }
.legend strong { color: var(--text-primary); overflow-wrap: anywhere; }
.legend span { color: var(--text-secondary); }
.entry { color: var(--accent-blue, #3884ce); }
.exit { color: var(--accent-red); }
</style>
