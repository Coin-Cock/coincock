<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { tGlobal } from '@/i18n'
import { formatPlainNumberText } from '@/utils/plainNumberText'
import {
  formatDateTimeInAppTimeZone,
  getDateTimePartsInAppTimeZone,
} from '@/utils/appDateTime'

const props = defineProps({
  ledgers: {
    type: Array,
    default: () => [],
  },
  profitLossSeries: {
    type: Array,
    default: () => [],
  },
  equitySnapshots: {
    type: Array,
    default: () => [],
  },
  storageScopeKey: {
    type: String,
    default: '',
  },
  chartKind: {
    type: String,
    default: 'profitLoss',
  },
  equityHistorySaving: {
    type: Boolean,
    default: false,
  },
})

const emit = defineEmits([
  'clear-equity-snapshots',
  'reset-equity-snapshots-from-date',
])

const CHART_KIND_EQUITY = 'equity'
const POSITION_STATS_VISUAL_SCOPE_ALL = 'ALL'
const POSITION_STATS_VISUAL_SCOPE_CHECKED = 'CHECKED'
const CHART_MODE_ROI = 'roi'
const CHART_MODE_PNL = 'pnl'
const CHART_MODE_STORAGE_KEY_PREFIX = 'trade_profit_loss_chart_mode:'
const RANGE_OPTION_ALL = 'ALL'
const RANGE_OPTIONS = Object.freeze([7, 30, 90, 180, 365, RANGE_OPTION_ALL])
const VIEWBOX_WIDTH = 720
const VIEWBOX_HEIGHT = 320
const PLOT_LEFT = 50
const PLOT_TOP = 22
const PLOT_RIGHT = 16
const PLOT_BOTTOM = 32
const PLOT_WIDTH = VIEWBOX_WIDTH - PLOT_LEFT - PLOT_RIGHT
const PLOT_HEIGHT = VIEWBOX_HEIGHT - PLOT_TOP - PLOT_BOTTOM
const gradientIdPrefix = `profit-loss-chart-${Math.random().toString(36).slice(2, 8)}`

const normalizeChartMode = (value) =>
  value === CHART_MODE_PNL ? CHART_MODE_PNL : CHART_MODE_ROI

const resolveChartModeStorageScopeKey = (value) => String(value || '').trim()

const readPersistedChartMode = (scopeKey) => {
  const normalizedScopeKey = resolveChartModeStorageScopeKey(scopeKey)
  if (!normalizedScopeKey) return CHART_MODE_ROI
  try {
    return normalizeChartMode(
      localStorage.getItem(`${CHART_MODE_STORAGE_KEY_PREFIX}${normalizedScopeKey}`),
    )
  } catch {
    return CHART_MODE_ROI
  }
}

const persistChartMode = (scopeKey, chartModeValue) => {
  const normalizedScopeKey = resolveChartModeStorageScopeKey(scopeKey)
  if (!normalizedScopeKey) return
  try {
    localStorage.setItem(
      `${CHART_MODE_STORAGE_KEY_PREFIX}${normalizedScopeKey}`,
      normalizeChartMode(chartModeValue),
    )
  } catch {
    // ignore localStorage persistence failures
  }
}

const chartMode = ref(readPersistedChartMode(props.storageScopeKey))
const rangeDays = ref(30)
const hoveredIndex = ref(-1)
const rangeDropdownOpen = ref(false)
const chartRef = ref(null)
const rangeDropdownRef = ref(null)
const isEquityChart = computed(() => props.chartKind === CHART_KIND_EQUITY)

const normalizeEquityVisualScope = (value) =>
  String(value || '').trim().toUpperCase() === POSITION_STATS_VISUAL_SCOPE_CHECKED
    ? POSITION_STATS_VISUAL_SCOPE_CHECKED
    : POSITION_STATS_VISUAL_SCOPE_ALL

watch(
  () => props.storageScopeKey,
  (nextScopeKey) => {
    chartMode.value = readPersistedChartMode(nextScopeKey)
  },
)

watch(chartMode, (nextMode) => {
  persistChartMode(props.storageScopeKey, nextMode)
})

const normalizeLedgerNumeric = (value) => {
  const numeric = Number(value)
  return Number.isFinite(numeric) ? numeric : 0
}

const flattenRecords = computed(() =>
  (Array.isArray(props.ledgers) ? props.ledgers : [])
    .flatMap((ledger) =>
      (Array.isArray(ledger?.records) ? ledger.records : []).map((record) => ({
        timestamp: new Date(record?.created_at || '').getTime(),
        pnl: normalizeLedgerNumeric(record?.realized_pnl_text ?? record?.realized_pnl),
      })),
    )
    .filter((item) => Number.isFinite(item.timestamp))
    .sort((left, right) => left.timestamp - right.timestamp),
)

const externalProfitLossPoints = computed(() =>
  (Array.isArray(props.profitLossSeries) ? props.profitLossSeries : [])
    .map((point) => ({
      timestamp: Number(point?.timestamp),
      pnl: normalizeLedgerNumeric(point?.pnl_text ?? point?.pnl),
      roi: normalizeLedgerNumeric(point?.roi_text ?? point?.roi),
    }))
    .filter((point) => Number.isFinite(point.timestamp))
    .sort((left, right) => left.timestamp - right.timestamp),
)

const hasExternalProfitLossPoints = computed(() =>
  !isEquityChart.value && externalProfitLossPoints.value.length > 0,
)

const flattenEquitySnapshots = computed(() =>
  (Array.isArray(props.equitySnapshots) ? props.equitySnapshots : [])
    .map((snapshot) => {
      const dateText = String(snapshot?.date || '').trim()
      const timestamp = /^\d{4}-\d{2}-\d{2}$/.test(dateText)
        ? new Date(`${dateText}T00:00:00Z`).getTime()
        : new Date(snapshot?.timestamp || '').getTime()
      const totalEquity = Number(snapshot?.total_equity ?? snapshot?.totalEquity ?? snapshot?.value)
      const visualScope = normalizeEquityVisualScope(snapshot?.visual_scope ?? snapshot?.visualScope)
      return {
        timestamp,
        equity: totalEquity,
        visualScope,
      }
    })
    .filter((item) => Number.isFinite(item.timestamp) && Number.isFinite(item.equity))
    .sort((left, right) => left.timestamp - right.timestamp),
)

const totalInitialCapital = computed(() =>
  (Array.isArray(props.ledgers) ? props.ledgers : []).reduce(
    (sum, ledger) => sum + normalizeLedgerNumeric(ledger?.initial_capital_text ?? ledger?.initial_capital),
    0,
  ),
)

const getUtcDateParts = (value = new Date()) => {
  const date = value instanceof Date ? new Date(value.getTime()) : new Date(value)
  if (Number.isNaN(date.getTime())) return null
  return {
    year: date.getUTCFullYear(),
    month: date.getUTCMonth() + 1,
    day: date.getUTCDate(),
  }
}

const buildUtcMidnightDate = (year, month, day) =>
  new Date(Date.UTC(year, month - 1, day, 0, 0, 0))

const chartTimestamps = computed(() => {
  const endParts = getUtcDateParts(new Date())
  if (!endParts) return []

  const sourcePoints = isEquityChart.value
    ? flattenEquitySnapshots.value
    : hasExternalProfitLossPoints.value
      ? externalProfitLossPoints.value
      : flattenRecords.value
  const earliestTimestamp = sourcePoints[0]?.timestamp
  if (rangeDays.value === RANGE_OPTION_ALL && Number.isFinite(earliestTimestamp)) {
    const startParts = getUtcDateParts(earliestTimestamp)
    if (!startParts) return []
    const startDate = buildUtcMidnightDate(startParts.year, startParts.month, startParts.day)
    const endDate = buildUtcMidnightDate(endParts.year, endParts.month, endParts.day)
    const result = []
    const cursor = new Date(startDate.getTime())
    while (cursor.getTime() <= endDate.getTime()) {
      result.push(cursor.getTime())
      cursor.setUTCDate(cursor.getUTCDate() + 1)
    }
    return result
  }

  const result = []
  for (let offset = Number(rangeDays.value) - 1; offset >= 0; offset -= 1) {
    const baseDate = buildUtcMidnightDate(
      endParts.year,
      endParts.month,
      endParts.day - offset,
    )
    result.push(baseDate.getTime())
  }
  return result
})

const seriesPoints = computed(() => {
  const timestamps = chartTimestamps.value
  if (!timestamps.length) return []

  if (isEquityChart.value) {
    const snapshots = flattenEquitySnapshots.value
    let snapshotIndex = 0
    let latestEquity = null
    let latestVisualScope = POSITION_STATS_VISUAL_SCOPE_ALL
    return timestamps.map((timestamp) => {
      while (snapshotIndex < snapshots.length && snapshots[snapshotIndex].timestamp <= timestamp) {
        latestEquity = snapshots[snapshotIndex].equity
        latestVisualScope = snapshots[snapshotIndex].visualScope
        snapshotIndex += 1
      }
      return {
        timestamp,
        equity: latestEquity,
        visualScope: latestVisualScope,
      }
    })
  }

  if (hasExternalProfitLossPoints.value) {
    const points = externalProfitLossPoints.value
    let pointIndex = 0
    let latestPoint = { pnl: 0, roi: 0 }

    return timestamps.map((timestamp) => {
      while (pointIndex < points.length && points[pointIndex].timestamp <= timestamp) {
        latestPoint = points[pointIndex]
        pointIndex += 1
      }

      return {
        timestamp,
        pnl: latestPoint.pnl,
        roi: latestPoint.roi,
      }
    })
  }

  const records = flattenRecords.value
  let recordIndex = 0
  let cumulativePnl = 0

  return timestamps.map((timestamp) => {
    while (recordIndex < records.length && records[recordIndex].timestamp <= timestamp) {
      cumulativePnl += records[recordIndex].pnl
      recordIndex += 1
    }

    const roi =
      totalInitialCapital.value > 0 ? (cumulativePnl / totalInitialCapital.value) * 100 : 0

    return {
      timestamp,
      pnl: cumulativePnl,
      roi,
    }
  })
})

const activeSeriesValues = computed(() =>
  seriesPoints.value.map((point) => ({
    ...point,
    value: isEquityChart.value
      ? point.equity
      : chartMode.value === CHART_MODE_ROI
        ? point.roi
        : point.pnl,
  })),
)

const niceStep = (range, targetSteps = 4) => {
  if (!Number.isFinite(range) || range <= 0) return 1
  const rough = range / targetSteps
  const magnitude = 10 ** Math.floor(Math.log10(rough))
  const normalized = rough / magnitude
  if (normalized <= 1) return magnitude
  if (normalized <= 2) return magnitude * 2
  if (normalized <= 5) return magnitude * 5
  return magnitude * 10
}

const yScale = computed(() => {
  const values = activeSeriesValues.value
    .map((point) => point.value)
    .filter((value) => Number.isFinite(value))
  let minValue = Math.min(...values, 0)
  let maxValue = Math.max(...values, 0)

  if (!Number.isFinite(minValue) || !Number.isFinite(maxValue)) {
    minValue = -1
    maxValue = 1
  }

  if (minValue === maxValue) {
    const fallbackStep = isEquityChart.value ? 1000 : chartMode.value === CHART_MODE_ROI ? 10 : 1000
    minValue -= fallbackStep
    maxValue += fallbackStep
  }

  const step = niceStep(maxValue - minValue, 4)
  const lower = Math.floor(minValue / step) * step
  const upper = Math.ceil(maxValue / step) * step
  const domainMin = Math.min(lower, 0)
  const domainMax = Math.max(upper, 0)
  const tickValues = []

  for (let value = domainMin; value <= domainMax + step / 2; value += step) {
    tickValues.push(Number(value.toFixed(8)))
  }

  const range = domainMax - domainMin || 1
  const zeroY = PLOT_TOP + ((domainMax - 0) / range) * PLOT_HEIGHT

  return {
    min: domainMin,
    max: domainMax,
    range,
    zeroY,
    ticks: tickValues.reverse(),
  }
})

const chartPoints = computed(() => {
  const points = activeSeriesValues.value
  if (!points.length) return []
  const denominator = Math.max(points.length - 1, 1)

  return points
    .map((point, index) => {
      if (!Number.isFinite(point.value)) return null
      return {
        ...point,
        x: PLOT_LEFT + (index / denominator) * PLOT_WIDTH,
        y:
          PLOT_TOP +
          ((yScale.value.max - point.value) / (yScale.value.range || 1)) * PLOT_HEIGHT,
      }
    })
    .filter(Boolean)
})

const buildLinePath = (points) =>
  points.map((point, index) => `${index === 0 ? 'M' : 'L'} ${point.x} ${point.y}`).join(' ')

const buildAreaPath = (points, zeroY) => {
  if (!points.length) return ''
  const firstPoint = points[0]
  const lastPoint = points[points.length - 1]
  return [
    `M ${firstPoint.x} ${zeroY}`,
    ...points.map((point, index) => `${index === 0 ? 'L' : 'L'} ${point.x} ${point.y}`),
    `L ${lastPoint.x} ${zeroY}`,
    'Z',
  ].join(' ')
}

const interpolateZeroPoint = (left, right) => {
  const delta = right.value - left.value
  if (!delta) return { ...left, value: 0, y: yScale.value.zeroY }
  const ratio = (0 - left.value) / delta
  return {
    timestamp: left.timestamp + (right.timestamp - left.timestamp) * ratio,
    value: 0,
    x: left.x + (right.x - left.x) * ratio,
    y: yScale.value.zeroY,
  }
}

const buildRunsBySign = (points, sign) => {
  const runs = []
  let currentRun = []
  const matches = (value) => (sign > 0 ? value >= 0 : value <= 0)

  for (let index = 0; index < points.length - 1; index += 1) {
    const currentPoint = points[index]
    const nextPoint = points[index + 1]
    const currentMatches = matches(currentPoint.value)
    const nextMatches = matches(nextPoint.value)

    if (currentMatches && !currentRun.length) currentRun = [currentPoint]

    if (currentMatches && nextMatches) {
      currentRun.push(nextPoint)
      continue
    }

    if (currentMatches !== nextMatches) {
      const crossingPoint = interpolateZeroPoint(currentPoint, nextPoint)
      if (currentMatches) {
        currentRun.push(crossingPoint)
        runs.push(currentRun)
        currentRun = []
      } else {
        currentRun = [crossingPoint, nextPoint]
      }
      continue
    }

    if (currentRun.length) {
      runs.push(currentRun)
      currentRun = []
    }
  }

  if (currentRun.length) runs.push(currentRun)

  return runs.filter(
    (run) => run.length >= 2 && run.some((point) => (sign > 0 ? point.value > 0 : point.value < 0)),
  )
}

const positiveRuns = computed(() => buildRunsBySign(chartPoints.value, 1))
const negativeRuns = computed(() => buildRunsBySign(chartPoints.value, -1))

const xAxisTickIndexes = computed(() => {
  const total = chartPoints.value.length
  if (!total) return []
  if (total === 1) return [0]
  if (rangeDays.value === 7 && total <= 7) {
    return Array.from({ length: total }, (_, index) => index)
  }
  const tickCount = Math.min(6, total)
  return Array.from({ length: tickCount }, (_, index) =>
    Math.round((index / (tickCount - 1)) * (total - 1)),
  )
})

const formatYAxisText = (value) => {
  if (isEquityChart.value) {
    const rounded = Math.round(value)
    return `${formatPlainNumberText(String(rounded))} U`
  }

  if (chartMode.value === CHART_MODE_ROI) {
    const absValue = Math.abs(value)
    const text = absValue >= 10 ? Math.round(value) : Number(value.toFixed(1))
    return `${text}%`
  }

  const rounded = Math.round(value)
  return `${formatPlainNumberText(String(rounded))} USD`
}

const formatXAxisText = (timestamp) => {
  const parts = getDateTimePartsInAppTimeZone(timestamp)
  if (!parts) return '--'
  return `${String(parts.month).padStart(2, '0')}-${String(parts.day).padStart(2, '0')}`
}

const handleChartMove = (event) => {
  if (!chartRef.value || !chartPoints.value.length) return
  const rect = chartRef.value.getBoundingClientRect()
  const pointerX = Math.min(Math.max(event.clientX - rect.left, PLOT_LEFT / VIEWBOX_WIDTH * rect.width), rect.width - (PLOT_RIGHT / VIEWBOX_WIDTH) * rect.width)
  const ratio = pointerX / rect.width
  const relativeX = ratio * VIEWBOX_WIDTH
  const nearestIndex = chartPoints.value.reduce(
    (closestIndex, point, index, source) => {
      if (closestIndex < 0) return index
      const currentDistance = Math.abs(point.x - relativeX)
      const closestDistance = Math.abs(source[closestIndex].x - relativeX)
      return currentDistance < closestDistance ? index : closestIndex
    },
    -1,
  )
  hoveredIndex.value = nearestIndex
}

const handleChartLeave = () => {
  hoveredIndex.value = -1
}

const hoveredPoint = computed(() =>
  hoveredIndex.value >= 0 ? chartPoints.value[hoveredIndex.value] || null : null,
)

const equityTooltipBaseline = computed(() => {
  const firstSnapshot = flattenEquitySnapshots.value.find((point) => Number.isFinite(point?.equity))
  return Number.isFinite(firstSnapshot?.equity) ? firstSnapshot.equity : null
})

const tooltipStyle = computed(() => {
  if (!hoveredPoint.value || !chartRef.value) return {}
  const rect = chartRef.value.getBoundingClientRect()
  const leftRatio = Math.min(Math.max(hoveredPoint.value.x / VIEWBOX_WIDTH, 0.12), 0.88)
  const topRatio = Math.min(Math.max(hoveredPoint.value.y / VIEWBOX_HEIGHT - 0.1, 0.12), 0.72)
  return {
    left: `${rect.left + rect.width * leftRatio}px`,
    top: `${rect.top + rect.height * topRatio}px`,
  }
})

const formatFlexibleCurrencyText = (value) => {
  const numeric = Number(value)
  if (!Number.isFinite(numeric)) return '--'
  const fixedText = numeric.toFixed(2)
  return formatPlainNumberText(fixedText.replace(/\.?0+$/, ''))
}

const formatSignedFlexibleCurrencyText = (value) => {
  const numeric = Number(value)
  if (!Number.isFinite(numeric)) return '--'
  const sign = numeric > 0 ? '+' : numeric < 0 ? '-' : ''
  return `${sign}${formatFlexibleCurrencyText(Math.abs(numeric))}`
}

const equityPointPnlValue = (point) => {
  const baseline = equityTooltipBaseline.value
  const value = Number(point?.value)
  if (!Number.isFinite(baseline) || !Number.isFinite(value)) return null
  return value - baseline
}

const equityPointRoiValue = (point) => {
  const baseline = equityTooltipBaseline.value
  const pnl = equityPointPnlValue(point)
  if (!Number.isFinite(baseline) || baseline <= 0 || !Number.isFinite(pnl)) return null
  return (pnl / baseline) * 100
}

const equityPointValue = (point) => {
  const value = Number(point?.value)
  return Number.isFinite(value) ? value : null
}

const isFiniteTooltipNumber = (value) => typeof value === 'number' && Number.isFinite(value)

const equityPointToneClass = (value) => {
  const numeric = Number(value)
  if (!Number.isFinite(numeric)) return ''
  if (numeric === 0) return 'profit-loss-trend-chart__tooltip-number--zero'
  return numeric > 0
    ? 'profit-loss-trend-chart__tooltip-number--positive'
    : 'profit-loss-trend-chart__tooltip-number--negative'
}

const formatEquityPointRoiText = (point) => {
  const roi = equityPointRoiValue(point)
  if (!Number.isFinite(roi)) return '--'
  const sign = roi > 0 ? '+' : roi < 0 ? '-' : ''
  return `${sign}${Math.abs(roi).toFixed(2)}`
}

const formatEquityPointPnlText = (point) => {
  const pnl = equityPointPnlValue(point)
  if (!Number.isFinite(pnl)) return '--'
  return formatSignedFlexibleCurrencyText(pnl)
}

const formatEquityPointValueText = (point) => {
  const value = equityPointValue(point)
  if (!Number.isFinite(value)) return '--'
  return formatFlexibleCurrencyText(value)
}

const equityVisualScopeLabel = (point) =>
  normalizeEquityVisualScope(point?.visualScope) === POSITION_STATS_VISUAL_SCOPE_CHECKED
    ? tGlobal('ui.app.text.position_stats_visual_prefix_cumulative')
    : tGlobal('ui.app.text.position_stats_visual_prefix_total')

const formatEquityPointDate = (timestamp) => {
  const parts = getUtcDateParts(timestamp)
  if (!parts) return ''
  return `${String(parts.year).padStart(4, '0')}-${String(parts.month).padStart(2, '0')}-${String(parts.day).padStart(2, '0')}`
}

function requestClearEquitySnapshots() {
  if (!isEquityChart.value || props.equityHistorySaving) return
  if (!window.confirm(tGlobal('ui.app.text.position_stats_equity_snapshot_clear_confirm'))) return
  emit('clear-equity-snapshots')
}

function handleChartClick() {
  if (!isEquityChart.value || props.equityHistorySaving || !hoveredPoint.value) return
  const startDate = formatEquityPointDate(hoveredPoint.value.timestamp)
  if (!startDate) return
  if (!window.confirm(tGlobal('ui.app.text.position_stats_equity_snapshot_reset_confirm'))) return
  emit('reset-equity-snapshots-from-date', startDate)
}

const handleClickOutside = (event) => {
  if (rangeDropdownRef.value && !rangeDropdownRef.value.contains(event.target)) {
    rangeDropdownOpen.value = false
  }
}

const rangeTriggerText = computed(() =>
  rangeDays.value === RANGE_OPTION_ALL
    ? tGlobal('ui.app.text.profit_loss_stats_chart_range_all')
    : `${rangeDays.value}${tGlobal('ui.app.text.profit_loss_stats_chart_days_suffix')}`,
)

onMounted(() => {
  document.addEventListener('click', handleClickOutside)
})

onUnmounted(() => {
  document.removeEventListener('click', handleClickOutside)
})
</script>

<template>
  <div class="profit-loss-trend-chart">
    <div class="profit-loss-trend-chart__toolbar">
      <div class="profit-loss-trend-chart__mode-tabs">
        <template v-if="isEquityChart">
          <button
            type="button"
            class="profit-loss-trend-chart__mode-btn profit-loss-trend-chart__mode-btn--static is-active"
            :data-position-stats-tooltip="$t('ui.app.text.position_stats_equity_snapshot_chart_mode_equity_tooltip')"
          >
            {{ $t('ui.app.text.position_stats_equity_snapshot_chart_mode_equity') }}
          </button>
          <button
            type="button"
            class="profit-loss-trend-chart__equity-clear-btn"
            :data-position-stats-tooltip="$t('ui.app.text.position_stats_equity_snapshot_chart_clear_tooltip')"
            :aria-label="$t('ui.app.text.position_stats_equity_snapshot_chart_clear_tooltip')"
            :disabled="equityHistorySaving"
            @click="requestClearEquitySnapshots"
          >
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <path
                d="M6 7V18C6 19.1046 6.89543 20 8 20H16C17.1046 20 18 19.1046 18 18V7M6 7H5M6 7H8M18 7H19M18 7H16M10 11V16M14 11V16M8 7V5C8 3.89543 8.89543 3 10 3H14C15.1046 3 16 3.89543 16 5V7M8 7H16"
                stroke="currentColor"
                stroke-width="2"
                stroke-linecap="round"
                stroke-linejoin="round"
                fill="none"
              />
            </svg>
          </button>
        </template>
        <template v-else>
          <button
            type="button"
            class="profit-loss-trend-chart__mode-btn"
            :class="{ 'is-active': chartMode === CHART_MODE_ROI }"
            @click="chartMode = CHART_MODE_ROI"
          >
            {{ $t('ui.app.text.profit_loss_stats_chart_mode_roi') }}
          </button>
          <button
            type="button"
            class="profit-loss-trend-chart__mode-btn"
            :class="{ 'is-active': chartMode === CHART_MODE_PNL }"
            @click="chartMode = CHART_MODE_PNL"
          >
            {{ $t('ui.app.text.profit_loss_stats_chart_mode_pnl') }}
          </button>
        </template>
      </div>

      <div ref="rangeDropdownRef" class="profit-loss-trend-chart__range-select">
        <button
          type="button"
          class="profit-loss-trend-chart__range-trigger"
          @click="rangeDropdownOpen = !rangeDropdownOpen"
        >
          <span>{{ rangeTriggerText }}</span>
          <svg viewBox="0 0 1024 1024" width="10" height="10" aria-hidden="true">
            <path
              d="M831.68 340.688l-296 296a31.968 31.968 0 0 1-45.248 0l-296-296a32 32 0 0 1 45.248-45.248L513.04 564.752l273.408-273.408a32 32 0 0 1 45.248 45.248z"
              fill="currentColor"
            ></path>
          </svg>
        </button>

        <div v-if="rangeDropdownOpen" class="profit-loss-trend-chart__range-menu">
          <button
            v-for="option in RANGE_OPTIONS"
            :key="option"
            type="button"
            class="profit-loss-trend-chart__range-option"
            v-option-title
            :class="{ 'is-active': option === rangeDays }"
            @click="
              rangeDays = option;
              rangeDropdownOpen = false;
            "
          >
            {{
              option === RANGE_OPTION_ALL
                ? $t('ui.app.text.profit_loss_stats_chart_range_all')
                : `${option}${$t('ui.app.text.profit_loss_stats_chart_days_suffix')}`
            }}
          </button>
        </div>
      </div>
    </div>

    <div
      ref="chartRef"
      class="profit-loss-trend-chart__surface"
      @mousemove="handleChartMove"
      @mouseleave="handleChartLeave"
      @click="handleChartClick"
    >
      <svg
        class="profit-loss-trend-chart__svg"
        :viewBox="`0 0 ${VIEWBOX_WIDTH} ${VIEWBOX_HEIGHT}`"
        preserveAspectRatio="none"
      >
        <defs>
          <linearGradient :id="`${gradientIdPrefix}-positive`" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="rgba(19, 201, 129, 0.20)" />
            <stop offset="100%" stop-color="rgba(19, 201, 129, 0)" />
          </linearGradient>
          <linearGradient :id="`${gradientIdPrefix}-negative`" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="rgba(150, 157, 173, 0.12)" />
            <stop offset="100%" stop-color="rgba(255, 75, 102, 0.16)" />
          </linearGradient>
        </defs>

        <g>
          <line
            v-for="tick in yScale.ticks"
            :key="`y-${tick}`"
            :x1="PLOT_LEFT"
            :x2="VIEWBOX_WIDTH - PLOT_RIGHT"
            :y1="PLOT_TOP + ((yScale.max - tick) / (yScale.range || 1)) * PLOT_HEIGHT"
            :y2="PLOT_TOP + ((yScale.max - tick) / (yScale.range || 1)) * PLOT_HEIGHT"
            class="profit-loss-trend-chart__grid-line"
          />
        </g>

        <g>
          <path
            v-for="(run, index) in negativeRuns"
            :key="`negative-area-${index}`"
            :d="buildAreaPath(run, yScale.zeroY)"
            :fill="`url(#${gradientIdPrefix}-negative)`"
          />
          <path
            v-for="(run, index) in positiveRuns"
            :key="`positive-area-${index}`"
            :d="buildAreaPath(run, yScale.zeroY)"
            :fill="`url(#${gradientIdPrefix}-positive)`"
          />
        </g>

        <g>
          <path
            v-for="(run, index) in negativeRuns"
            :key="`negative-line-${index}`"
            :d="buildLinePath(run)"
            class="profit-loss-trend-chart__line profit-loss-trend-chart__line--negative"
          />
          <path
            v-for="(run, index) in positiveRuns"
            :key="`positive-line-${index}`"
            :d="buildLinePath(run)"
            class="profit-loss-trend-chart__line profit-loss-trend-chart__line--positive"
          />
        </g>

        <g v-if="hoveredPoint">
          <line
            :x1="hoveredPoint.x"
            :x2="hoveredPoint.x"
            :y1="PLOT_TOP"
            :y2="VIEWBOX_HEIGHT - PLOT_BOTTOM"
            class="profit-loss-trend-chart__cursor-line"
          />
          <circle
            :cx="hoveredPoint.x"
            :cy="hoveredPoint.y"
            r="4"
            class="profit-loss-trend-chart__cursor-dot"
          />
        </g>

        <g>
          <text
            v-for="tick in yScale.ticks"
            :key="`y-text-${tick}`"
            :x="PLOT_LEFT - 8"
            :y="PLOT_TOP + ((yScale.max - tick) / (yScale.range || 1)) * PLOT_HEIGHT + 4"
            class="profit-loss-trend-chart__axis-text profit-loss-trend-chart__axis-text--y"
          >
            {{ formatYAxisText(tick) }}
          </text>
        </g>

        <g>
          <text
            v-for="tickIndex in xAxisTickIndexes"
            :key="`x-text-${tickIndex}`"
            :x="chartPoints[tickIndex]?.x || PLOT_LEFT"
            :y="VIEWBOX_HEIGHT - 8"
            class="profit-loss-trend-chart__axis-text profit-loss-trend-chart__axis-text--x"
          >
            {{ formatXAxisText(chartPoints[tickIndex]?.timestamp) }}
          </text>
        </g>
      </svg>

      <div v-if="!chartPoints.length" class="profit-loss-trend-chart__empty">
        {{
          isEquityChart
            ? $t('ui.app.text.position_stats_equity_snapshot_chart_empty')
            : $t('ui.app.text.profit_loss_stats_chart_empty')
        }}
      </div>

      <Teleport to="body">
        <div
          v-if="hoveredPoint"
          class="profit-loss-trend-chart__tooltip"
          :class="{ 'profit-loss-trend-chart__tooltip--equity': isEquityChart }"
          :style="tooltipStyle"
        >
          <div class="profit-loss-trend-chart__tooltip-date">
            {{ formatDateTimeInAppTimeZone(hoveredPoint.timestamp, { includeSeconds: true, replaceDateSlashes: true }) }}
          </div>
          <template v-if="isEquityChart">
            <div class="profit-loss-trend-chart__tooltip-value">
              ROI:
              <span
                class="profit-loss-trend-chart__tooltip-number"
                :class="equityPointToneClass(equityPointRoiValue(hoveredPoint))"
              >
                {{ formatEquityPointRoiText(hoveredPoint) }}
              </span>
              <template v-if="isFiniteTooltipNumber(equityPointRoiValue(hoveredPoint))"> %</template>
            </div>
            <div class="profit-loss-trend-chart__tooltip-value">
              PNL:
              <span
                class="profit-loss-trend-chart__tooltip-number"
                :class="equityPointToneClass(equityPointPnlValue(hoveredPoint))"
              >
                {{ formatEquityPointPnlText(hoveredPoint) }}
              </span>
              <template v-if="isFiniteTooltipNumber(equityPointPnlValue(hoveredPoint))"> USDC</template>
            </div>
            <div class="profit-loss-trend-chart__tooltip-value">
              {{ $t('ui.app.text.position_stats_equity_snapshot_chart_mode_equity') }}:
              <span class="profit-loss-trend-chart__tooltip-number profit-loss-trend-chart__tooltip-number--equity">
                {{ formatEquityPointValueText(hoveredPoint) }}
              </span>
              <template v-if="isFiniteTooltipNumber(equityPointValue(hoveredPoint))"> USDC</template>
              ({{ equityVisualScopeLabel(hoveredPoint) }})
            </div>
          </template>
          <div v-else class="profit-loss-trend-chart__tooltip-value">
            <template v-if="chartMode === CHART_MODE_ROI">
              ROI: {{ Number(hoveredPoint.value).toFixed(2) }} %
            </template>
            <template v-else>
              PNL: {{ formatPlainNumberText(Number(hoveredPoint.value).toFixed(2)) }} USD
            </template>
          </div>
        </div>
      </Teleport>
    </div>
  </div>
</template>

<style scoped>
.profit-loss-trend-chart {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.profit-loss-trend-chart__toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.profit-loss-trend-chart__mode-tabs {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}

.profit-loss-trend-chart__equity-clear-btn {
  width: 28px;
  height: 28px;
  padding: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: none;
  border-radius: 6px;
  background: transparent;
  color: color-mix(in srgb, var(--text-secondary) 68%, transparent);
  cursor: pointer;
  opacity: 0.46;
  transition:
    opacity 0.2s ease,
    color 0.2s ease,
    transform 0.2s ease,
    filter 0.2s ease;
}

.profit-loss-trend-chart__equity-clear-btn svg {
  width: 16px;
  height: 16px;
  display: block;
}

.profit-loss-trend-chart__equity-clear-btn:hover:not(:disabled),
.profit-loss-trend-chart__equity-clear-btn:focus-visible {
  color: var(--text-primary);
  opacity: 1;
  transform: scale(1.12);
  filter: drop-shadow(0 0 4px rgba(255, 255, 255, 0.28));
  outline: none;
}

.profit-loss-trend-chart__equity-clear-btn:disabled {
  cursor: not-allowed;
  opacity: 0.32;
  transform: none;
  filter: none;
}

.profit-loss-trend-chart__mode-btn,
.profit-loss-trend-chart__range-trigger,
.profit-loss-trend-chart__range-option {
  min-height: 0;
  padding: 5px 12px;
  border: none;
  border-radius: 8px;
  background: transparent;
  color: #95a7c7;
  font-size: 12px;
  line-height: 1.2;
  font-weight: 600;
  cursor: pointer;
}

.profit-loss-trend-chart__mode-btn.is-active,
.profit-loss-trend-chart__range-option.is-active {
  background: #2b3548;
  color: #ffffff;
}

.profit-loss-trend-chart__mode-btn--static {
  cursor: default;
}

.profit-loss-trend-chart__range-select {
  position: relative;
}

.profit-loss-trend-chart__range-trigger {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: #ffffff;
}

.profit-loss-trend-chart__range-menu {
  position: absolute;
  top: calc(100% + 4px);
  right: 0;
  z-index: 20;
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 6px;
  border: 1px solid var(--border-color);
  border-radius: 8px;
  background: #1d232d;
  box-shadow: 0 8px 20px rgba(0, 0, 0, 0.22);
}

.profit-loss-trend-chart__surface {
  position: relative;
  width: 100%;
  height: 280px;
  overflow: visible;
  padding-top: 18px;
}

.profit-loss-trend-chart__svg {
  width: 100%;
  height: calc(100% - 18px);
  display: block;
}

.profit-loss-trend-chart__empty {
  position: absolute;
  left: 50%;
  top: 52%;
  transform: translate(-50%, -50%);
  color: #7f94b9;
  font-size: 12px;
  line-height: 1.2;
  pointer-events: none;
}

.profit-loss-trend-chart__grid-line {
  stroke: rgba(102, 121, 151, 0.34);
  stroke-width: 1;
}

.profit-loss-trend-chart__line {
  fill: none;
  stroke-width: 3;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.profit-loss-trend-chart__line--positive {
  stroke: #21d4a1;
}

.profit-loss-trend-chart__line--negative {
  stroke: #ff496b;
}

.profit-loss-trend-chart__cursor-line {
  stroke: rgba(255, 255, 255, 0.62);
  stroke-width: 1;
  stroke-dasharray: 4 4;
}

.profit-loss-trend-chart__cursor-dot {
  fill: #1d232d;
  stroke: #ffffff;
  stroke-width: 2;
}

.profit-loss-trend-chart__axis-text {
  fill: #7f94b9;
  font-size: 11px;
  line-height: 1;
}

.profit-loss-trend-chart__axis-text--y {
  text-anchor: end;
}

.profit-loss-trend-chart__axis-text--x {
  text-anchor: middle;
}

.profit-loss-trend-chart__tooltip {
  position: fixed;
  z-index: var(--z-floating-tooltip, 2147483000);
  transform: translate(-50%, -100%);
  min-width: 126px;
  padding: 8px 10px;
  border-radius: 6px;
  background: var(--chart-tooltip-bg);
  color: var(--chart-tooltip-text);
  font-size: 11px;
  line-height: 1.35;
  text-align: center;
  pointer-events: none;
}

.profit-loss-trend-chart__tooltip--equity {
  width: max-content;
  max-width: min(320px, calc(100vw - 24px));
}

.profit-loss-trend-chart__tooltip--equity .profit-loss-trend-chart__tooltip-date,
.profit-loss-trend-chart__tooltip--equity .profit-loss-trend-chart__tooltip-value {
  white-space: nowrap;
}

.profit-loss-trend-chart__tooltip-date {
  font-weight: 700;
}

.profit-loss-trend-chart__tooltip-value {
  margin-top: 2px;
  font-weight: 600;
}

.profit-loss-trend-chart__tooltip-number--equity {
  color: var(--accent-gold);
}

.profit-loss-trend-chart__tooltip-number--positive {
  color: var(--accent-green);
}

.profit-loss-trend-chart__tooltip-number--negative {
  color: var(--accent-red);
}

.profit-loss-trend-chart__tooltip-number--zero {
  color: var(--chart-tooltip-muted);
}

@media (max-width: 720px) {
  .profit-loss-trend-chart__toolbar {
    flex-wrap: wrap;
  }

  .profit-loss-trend-chart__surface {
    height: 240px;
  }
}
</style>
