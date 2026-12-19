<script setup>
import { fmtQty } from '@/components/tasks/taskDisplayFormatters'
import { computed } from 'vue'
import { tGlobal } from '@/i18n'
import TaskCard_Detail_PMMarketCopyButton from './TaskCard_Detail_PMMarketCopyButton.vue'
import { formatDateTimeInAppTimeZone, getAppTimeZoneOffsetLabel } from '@/utils/appDateTime'
import { sanitizeFloatingPointArtifactText } from '@/utils/plainNumberText'
import {
  buildPmHighlightedActualTargetPriceLine,
  buildPmHighlightedActualTargetQtyLine,
  buildPmWaitTriggerHtml,
  formatPmCentsText,
  getPmTaskEventLinkDisplay,
  getPmTaskMarketDisplay,
} from './TaskCard_Detail_PM.helpers'
import { buildFilledProgressTitle, readPositiveProgressValue } from './TaskCard_Detail_ProgressCommon.helpers'

const props = defineProps({
  task: { type: Object, required: true },
})

const normalizeText = (value, fallback = '--') => {
  const text = String(value || '').trim()
  return text || fallback
}

const normalizePmDisplayText = (value, fallback = '--') => {
  const text = String(value || '').trim()
  return text || fallback
}
const getPmLimitMarketDisplay = (task) => getPmTaskMarketDisplay(task)
const getPmProviderId = (task) =>
  String(
    task?.provider_id ||
      task?.providerId ||
      task?.params?.provider_id ||
      task?.params?.providerId ||
      task?.params?.exchange ||
      '',
  )
    .trim()
    .toLowerCase()

const formatPmAmount = (task) => {
  const params = task?.params || {}
  const orderMode = String(params.orderMode || params.order_mode || 'BY_QUOTE')
    .trim()
    .toUpperCase()
  if (orderMode === 'BY_BASE') {
    return tGlobal('ui.task_card.text.amount_shares', { p0: fmtQty(params.amount) })
  }
  return `${fmtQty(params.amount)} U`
}

const formatPmValidity = (task) => {
  const params = task?.params || {}
  const providerId = getPmProviderId(task)
  const executionMode = String(params.limitExecutionMode || params.limit_execution_mode || 'LIMIT')
    .trim()
    .toUpperCase()
  if (executionMode === 'MARKET') {
    const validityLabel =
      providerId === 'hyperliquid'
        ? tGlobal('ui.app.text.prediction_markets_validity_ioc')
        : tGlobal('ui.app.text.prediction_markets_validity_fak')
    return `${tGlobal('ui.formatters.text.market_price')} ${validityLabel}`
  }
  const validityType = String(params.validityType || params.validity_type || 'GTC')
    .trim()
    .toUpperCase()
  const isPostOnly =
    params.postOnly === true ||
    params.post_only === true ||
    String(params.postOnly).toLowerCase() === 'true' ||
    String(params.post_only).toLowerCase() === 'true'
  const expireAt = String(params.expireAt || params.expire_at || '').trim()
  if (validityType !== 'GTD') {
    if (validityType === 'GTC' && isPostOnly) {
      if (providerId === 'hyperliquid') return tGlobal('ui.app.text.prediction_markets_validity_alo')
      return tGlobal('ui.app.text.prediction_markets_validity_gtc_po')
    }
    const labelKeyMap = {
      GTC: 'ui.app.text.prediction_markets_validity_gtc',
      IOC: 'ui.app.text.prediction_markets_validity_ioc',
      FOK: 'ui.app.text.prediction_markets_validity_fok',
      FAK: 'ui.app.text.prediction_markets_validity_fak',
    }
    return tGlobal(labelKeyMap[validityType] || labelKeyMap.GTC)
  }
  const gtdLabel = isPostOnly ? tGlobal('ui.app.text.prediction_markets_validity_gtd_po') : 'GTD'
  if (!expireAt) return gtdLabel
  const expireAtText = formatDateTimeInAppTimeZone(expireAt, {
    fallback: expireAt,
    includeDate: true,
    includeTime: true,
    includeSeconds: false,
    replaceDateSlashes: true,
  })
  return `${gtdLabel} ${expireAtText} ( ${getAppTimeZoneOffsetLabel(expireAt)} )`
}

const formatPmPriceCents = (task) => {
  const params = task?.params || {}
  const executionMode = String(params.limitExecutionMode || params.limit_execution_mode || 'LIMIT')
    .trim()
    .toUpperCase()
  if (executionMode === 'MARKET') {
    const protectionPrice = Number(
      params.marketPriceProtection ??
        params.market_price_protection ??
        task?.marketPriceProtection ??
        task?.market_price_protection ??
        task?.realtime_stats?.market_price_protection,
    )
    if (!Number.isFinite(protectionPrice) || protectionPrice <= 0) {
      return { amount: '--', suffix: '' }
    }
    return {
      amount: sanitizeFloatingPointArtifactText(
        (protectionPrice * 100).toPrecision(6).replace(/\.?0+$/, '').replace(/\.$/, ''),
      ),
      suffix: '¢',
    }
  }

  const rawPrice = String(params.limitPrice || params.limit_price || '').trim()
  const price = Number(rawPrice)
  if (!Number.isFinite(price) || price <= 0) {
    return { amount: '--', suffix: '' }
  }

  const cents = Number((price * 100).toPrecision(6))
  if (!Number.isFinite(cents)) {
    return { amount: '--', suffix: '' }
  }

  return {
    amount: String(cents).replace(/\.0$/, '').replace(/\.?0+$/, ''),
    suffix: '¢',
  }
}

const pmTriggerProgressHtml = computed(() => {
  const task = props.task || {}
  if (String(task.status || '').trim().toUpperCase() !== 'WAITING') return null

  const params = task.params || {}
  const triggerPrice = Number(params.triggerPrice ?? params.trigger_price ?? 0)
  if (!Number.isFinite(triggerPrice) || triggerPrice <= 0) return null

  const realtimeStats = task.realtime_stats || {}
  const currentPrice = Number(
    realtimeStats.current ??
      realtimeStats.current_price ??
      realtimeStats.currentPrice ??
      realtimeStats.midpoint ??
      realtimeStats.last_trade_price ??
      realtimeStats.best_bid ??
      realtimeStats.best_ask ??
      0,
  )

  return buildPmWaitTriggerHtml(
    params.triggerCondition || params.trigger_condition || '>=',
    triggerPrice,
    currentPrice,
  )
})

const pmTerminalProgressHtml = computed(() => {
  const task = props.task || {}
  const status = String(task.status || '').trim().toUpperCase()
  if (!['COMPLETED', 'PARTIAL', 'FAILED', 'CANCELLED'].includes(status)) return ''
  const stats = task.realtime_stats || {}
  const executionMode = String(
    task?.params?.limitExecutionMode || task?.params?.limit_execution_mode || 'LIMIT',
  )
    .trim()
    .toUpperCase()
  const title =
    ['FAILED', 'CANCELLED'].includes(status)
      ? tGlobal(status === 'FAILED' ? 'ui.formatters.text.failed' : 'ui.formatters.text.cancelled')
      : status === 'COMPLETED'
      ? tGlobal('ui.task_card.text.progress_title_full_fill')
      : tGlobal('ui.task_card.text.progress_title_partial_fill')
  const actualAvgPrice = readPositiveProgressValue(stats.filled_price, stats.avg_price)
  const marketOrderPrice = readPositiveProgressValue(
    stats.order_start_price,
    stats.effective_price,
    task.marketPriceProtection,
    task.market_price_protection,
  )
  const limitTargetPrice = readPositiveProgressValue(
    stats.limit_price,
    task.limit_price,
    task.limitPrice,
  )
  const priceLine =
    executionMode === 'MARKET'
      ? buildPmHighlightedActualTargetPriceLine(
          actualAvgPrice,
          marketOrderPrice,
          'ui.task_card.text.progress_line_actual_avg_price_param0_order_price_param1',
        )
      : buildPmHighlightedActualTargetPriceLine(
          actualAvgPrice,
          limitTargetPrice,
          'ui.task_card.text.progress_line_actual_avg_price_param0_target_param1',
        )
  const filledQty = readPositiveProgressValue(stats.filled_qty, stats.real_filled)
  const qtyLine = buildPmHighlightedActualTargetQtyLine(
    filledQty,
    readPositiveProgressValue(stats.target_qty, task.target_shares),
  )
  return `${buildFilledProgressTitle(title, actualAvgPrice, filledQty)}<br>${priceLine}<br>${qtyLine}`
})

const formatPmIntent = (task) => {
  const params = task?.params || {}
  const side = String(params.side || '').trim() || '--'
  const outcome =
    normalizePmDisplayText(task?.outcome_label_display, '') ||
    normalizePmDisplayText(params.outcomeSide || params.outcome_side, '--')
  const sideLabel =
    side === 'BUY'
      ? tGlobal('ui.app.text.prediction_markets_side_buy')
      : side === 'SELL'
        ? tGlobal('ui.app.text.prediction_markets_side_sell')
        : side
  return `${sideLabel}-${outcome}`
}
</script>

<template>
  <div class="info-row">
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.specific_market') }}</strong>
      <TaskCard_Detail_PMMarketCopyButton :task="task" />
      <span>{{ normalizePmDisplayText(getPmLimitMarketDisplay(task), getPmTaskEventLinkDisplay(task) || '--') }}</span>
    </div>
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.account') }}</strong>
      <span>{{ normalizeText(task.params?.account_desc || task.params?.account) }}</span>
    </div>
  </div>

  <div class="info-row">
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.pm_value') }}</strong>
      <span>
        {{ formatPmAmount(task) }}
        <span class="task-subtext" style="margin-left: 6px">{{ formatPmValidity(task) }}</span>
      </span>
    </div>
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.intention') }}</strong>
      <span>{{ formatPmIntent(task) }}</span>
    </div>
  </div>

  <div class="info-row">
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.pm_limit_price') }}</strong>
      <span
        v-if="formatPmPriceCents(task).amount !== '--'"
        class="task-detail-pm-limit__price-inline"
      >
        <span
          class="task-detail-pm-limit__price-amount"
          style="color: var(--accent-gold) !important; font-weight: 600; line-height: 1"
        >
          {{ formatPmPriceCents(task).amount }}
        </span>
        <span
          class="task-detail-pm-limit__price-suffix"
          style="color: var(--text-primary) !important; font-weight: 600; line-height: 1; position: relative; top: -0.1em; margin-left: 4px"
        >
          {{ formatPmPriceCents(task).suffix }}
        </span>
      </span>
      <span v-else>--</span>
    </div>
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.schedule') }}</strong>
      <slot name="progress">
      <span v-if="pmTerminalProgressHtml" style="font-size: inherit" v-html="pmTerminalProgressHtml"></span>
      <span
        v-else-if="pmTriggerProgressHtml"
        style="font-size: inherit"
        v-html="pmTriggerProgressHtml"
      ></span>
      <span v-else style="font-size: inherit">{{ normalizeText(task.progress) }}</span>
      </slot>
    </div>
  </div>
</template>

<style scoped src="@/assets/styles/tasklist.css"></style>
<style scoped>
.task-detail-pm-limit__price-inline {
  display: inline-flex;
  align-items: center;
  line-height: 1;
}

.task-detail-pm-limit__price-amount {
  font-weight: 600;
  line-height: 1;
}

.task-detail-pm-limit__price-suffix {
  font-weight: 600;
  line-height: 1;
  position: relative;
  top: -0.1em;
  margin-left: 4px;
}

</style>
