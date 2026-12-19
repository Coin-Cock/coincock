<script setup>
import { tGlobal } from '@/i18n'
import {
  fmtPrice,
  fmtQty,
  fmtVal,
  getActionLabel,
  getModeLabel,
} from '@/components/tasks/taskDisplayFormatters'
import { getChaseProgress } from './TaskCard_Detail_Chase.helpers'
import {
  isGateNativeChaseTask, getGateChaseStopLabel, getGateChaseStopValue, getGateChaseTargetText,
} from './TaskCard_Detail_Chase_Gate.helpers'
import {
  getTaskMarketIocLimitPriceDisplay,
  getTaskMarketIocSlippageDisplay,
  isTaskMarketIocMode,
} from './TaskCard_Detail_MarketIoc.helpers'
import { getPmTaskProviderId } from './TaskCard_Detail_PM.helpers'
import { sanitizeFloatingPointArtifactText } from '@/utils/plainNumberText'
import TaskCard_Detail_PMMarketCopyButton from './TaskCard_Detail_PMMarketCopyButton.vue'

const props = defineProps({
  task: { type: Object, required: true },
})

const getChaseMarketIocLimitPrice = (task) => getTaskMarketIocLimitPriceDisplay(task)
const getChaseMarketIocSlippage = (task) => getTaskMarketIocSlippageDisplay(task)
const isChaseMarketIocMode = (task) => isTaskMarketIocMode(task)
const isPredictionMarketChaseTask = (task) =>
  task?.strategy_name === 'chase' &&
  String(task?.params?.marketType || task?.params?.market_type || '')
    .trim()
    .toUpperCase() === 'PM'

const formatPmCents = (rawValue) => {
  const numeric = Number(rawValue)
  if (!Number.isFinite(numeric) || numeric <= 0) return '--'
  return `${sanitizeFloatingPointArtifactText(
    (numeric * 100).toPrecision(6).replace(/\.?0+$/, '').replace(/\.$/, ''),
  )}¢`
}

const getPmChaseMarketDisplay = (task) =>
  String(task?.market_label_display || task?.instrument_label || task?.title || '')
    .trim()
    .replace(/\s+\[[^[\]]+]\s*$/, '')
    .trim() || '--'

const getPmChaseAmountDisplay = (task) => {
  const params = task?.params || {}
  const orderMode = String(params.orderMode || params.order_mode || 'BY_QUOTE')
    .trim()
    .toUpperCase()
  const amount = fmtQty(params.amount)
  return orderMode === 'BY_BASE'
    ? tGlobal('ui.task_card.text.amount_shares', { p0: amount })
    : `${amount} U`
}

const getChaseIntervalDisplay = (task) => {
  const params = task?.params || {}
  if (params.executionVenue === 'EXCHANGE') return tGlobal('strategy.strategy_chase.placeholder.disabled_value')
  const rawValue =
    params.chaseInterval ??
    params.chase_interval ??
    task?.chaseInterval ??
    task?.chase_interval ??
    task?.realtime_stats?.chase_interval_minutes ??
    ''
  const valueText = sanitizeFloatingPointArtifactText(String(rawValue || '--'))
  const suffixKey = isPredictionMarketChaseTask(task)
    ? 'ui.task_card.text.frequency_suffix_minutes'
    : 'ui.task_card.text.frequency_suffix_seconds'
  return `${valueText}${tGlobal(suffixKey)}`
}

const getPmChaseIntentDisplay = (task) => {
  const params = task?.params || {}
  const side = String(params.side || '').trim().toUpperCase()
  const outcome = String(
    task?.outcome_label_display ||
      task?.outcome_label_raw ||
      params.outcomeSide ||
      params.outcome_side ||
      '--',
  ).trim()
  const sideLabel =
    side === 'BUY'
      ? tGlobal('ui.app.text.prediction_markets_side_buy')
      : side === 'SELL'
        ? tGlobal('ui.app.text.prediction_markets_side_sell')
        : side || '--'
  return `${sideLabel}-${outcome || '--'}`
}

const getPmChaseModeSubText = (task) => {
  const params = task?.params || {}
  const executionMode = String(params.executionMode || params.execution_mode || '').trim().toUpperCase()
  if (executionMode === 'MARKET') {
    const validityLabel =
      getPmTaskProviderId(task) === 'hyperliquid'
        ? tGlobal('ui.app.text.prediction_markets_validity_ioc')
        : tGlobal('ui.app.text.prediction_markets_validity_fak')
    return `${tGlobal('ui.formatters.text.market_price')} ${validityLabel}`
  }

  const chaseObject = String(params.chaseBboObject || params.chase_bbo_object || 'BBO_PRICE')
    .trim()
    .toUpperCase()
  if (chaseObject !== 'BBO_DISTANCE') {
    return tGlobal('ui.task_card.text.exchange_native_bbo_price')
  }

  const chaseType = String(params.chaseBboType || params.chase_bbo_type || 'DISTANCE')
    .trim()
    .toUpperCase()
  const rawValue = Number(params.chaseBboValue ?? params.chase_bbo_value ?? NaN)
  if (chaseType === 'RATIO') {
    return tGlobal('ui.task_card.text.exchange_native_bbo_distance_ratio', {
      p0: Number.isFinite(rawValue) ? fmtPrice(rawValue) : '--',
    })
  }
  const distanceText = Number.isFinite(rawValue)
    ? sanitizeFloatingPointArtifactText(
        (rawValue * 100).toPrecision(6).replace(/\.?0+$/, '').replace(/\.$/, ''),
      )
    : '--'
  return tGlobal('ui.task_card.text.exchange_native_bbo_distance_cents', { p0: distanceText })
}

const isOkxExchangeNativeChaseTask = (task) => {
  if (task?.strategy_name !== 'chase') return false
  const params = task?.params || {}
  const venue = String(params.executionVenue || params.execution_venue || '')
    .trim()
    .toUpperCase()
  if (venue !== 'EXCHANGE') return false
  const exchangeHint = String(
    params.exchange ||
      params.exchange_id ||
      params.exchangeId ||
      params.account_desc ||
      task?.account_desc ||
      '',
  )
    .trim()
    .toLowerCase()
  return exchangeHint.includes('okx')
}

const getChaseModeSubText = (task) => {
  const params = task?.params || {}
  if (isGateNativeChaseTask(task)) return getGateChaseTargetText(task)
  if (!isOkxExchangeNativeChaseTask(task)) return getModeLabel(params)

  const chaseObject = String(
    params.okxNativeChaseObject || params.okx_native_chase_object || 'BBO_PRICE',
  )
    .trim()
    .toUpperCase()
  if (chaseObject !== 'BBO_DISTANCE') {
    return tGlobal('ui.task_card.text.exchange_native_bbo_price')
  }

  const chaseType = String(params.okxNativeChaseType || params.okx_native_chase_type || 'DISTANCE')
    .trim()
    .toUpperCase()
  const rawValue = Number(params.okxNativeChaseValue ?? params.okx_native_chase_value ?? NaN)
  if (chaseType === 'RATIO') {
    const ratioPercentText = Number.isFinite(rawValue) ? fmtPrice(rawValue * 100) : '--'
    return tGlobal('ui.task_card.text.exchange_native_bbo_distance_ratio', {
      p0: ratioPercentText,
    })
  }

  const distanceText = Number.isFinite(rawValue) ? fmtPrice(rawValue) : '--'
  return tGlobal('ui.task_card.text.exchange_native_bbo_distance_usd', { p0: distanceText })
}
</script>

<template>
  <template v-if="isPredictionMarketChaseTask(props.task)">
    <div class="info-row">
      <div class="info-item">
        <strong>{{ $t('ui.task_card.text.specific_market') }}</strong>
        <TaskCard_Detail_PMMarketCopyButton :task="props.task" />
        <span>{{ getPmChaseMarketDisplay(props.task) }}</span>
      </div>
      <div class="info-item">
        <strong>{{ $t('ui.task_card.text.account') }}</strong>
        <span>{{ props.task.params?.account_desc || props.task.params?.account || '--' }}</span>
      </div>
    </div>

    <div class="info-row">
      <div class="info-item">
        <strong>{{ $t('ui.task_card.text.pm_value') }}</strong>
        <span>
          {{ getPmChaseAmountDisplay(props.task) }}
          <span class="task-subtext" style="margin-left: 10px">
            {{ getPmChaseModeSubText(props.task) }}
          </span>
        </span>
      </div>
      <div class="info-item">
        <strong>{{ $t('ui.task_card.text.intention') }}</strong>
        <span>{{ getPmChaseIntentDisplay(props.task) }}</span>
      </div>
    </div>

    <div class="info-row">
      <div class="info-item">
        <strong>{{
          isChaseMarketIocMode(props.task)
            ? $t('ui.task_card.text.slippage_tolerance')
            : $t('ui.task_card.text.maximum_chasing_distance')
        }}</strong>
        <span>
          {{ getChaseMarketIocSlippage(props.task) }}
          <span
            v-if="isChaseMarketIocMode(props.task) && getChaseMarketIocLimitPrice(props.task) !== '--'"
            class="task-subtext"
            style="margin-left: 6px"
          >
            {{ $t('ui.task_card.text.limit_ioc_order_price') }}
            {{ getChaseMarketIocLimitPrice(props.task) }}
          </span>
          <span v-else-if="!isChaseMarketIocMode(props.task)" class="task-subtext" style="margin-left: 6px">
            {{ $t('ui.task_card.text.frequency') }} {{ getChaseIntervalDisplay(props.task) }})
          </span>
        </span>
      </div>
      <div class="info-item">
        <strong>{{ $t('ui.task_card.text.schedule') }}</strong
        ><slot name="progress"><span style="font-size: inherit" v-html="getChaseProgress(props.task)"></span></slot>
      </div>
    </div>
  </template>

  <div v-else class="info-row">
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.value_label') }}</strong>
      <span>
        {{ fmtVal(props.task.params) }}
        <span class="task-subtext" style="margin-left: 10px">
          {{ getChaseModeSubText(props.task) }}
        </span>
      </span>
    </div>
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.intention') }}</strong>
      <span>{{ getActionLabel(props.task.params) }}</span>
    </div>
  </div>

  <div v-if="!isPredictionMarketChaseTask(props.task)" class="info-row">
    <div class="info-item">
      <strong>{{
        isGateNativeChaseTask(props.task)
          ? getGateChaseStopLabel(props.task)
          : isChaseMarketIocMode(props.task)
          ? $t('ui.task_card.text.slippage_tolerance')
          : $t('ui.task_card.text.maximum_chasing_distance')
      }}</strong>
      <span>
        {{ isGateNativeChaseTask(props.task) ? getGateChaseStopValue(props.task) : getChaseMarketIocSlippage(props.task) }}
        <span
          v-if="isChaseMarketIocMode(props.task) && getChaseMarketIocLimitPrice(props.task) !== '--'"
          class="task-subtext"
          style="margin-left: 6px"
        >
          {{ $t('ui.task_card.text.limit_ioc_order_price') }}
          {{ getChaseMarketIocLimitPrice(props.task) }}
        </span>
        <span
          v-else-if="!isChaseMarketIocMode(props.task)"
          class="task-subtext"
          style="margin-left: 6px"
        >
          {{ $t('ui.task_card.text.frequency') }} {{ getChaseIntervalDisplay(props.task) }})
        </span>
      </span>
    </div>
    <div class="info-item">
      <strong>{{ $t('ui.task_card.text.schedule') }}</strong
      ><slot name="progress"><span style="font-size: inherit" v-html="getChaseProgress(props.task)"></span></slot>
    </div>
  </div>
</template>

<style scoped src="@/assets/styles/tasklist.css"></style>
