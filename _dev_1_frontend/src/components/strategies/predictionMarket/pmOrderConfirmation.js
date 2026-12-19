import { tGlobal } from '@/i18n'
import { buildBTDPmInlineConfirmMessage } from '../BTD/BTDConfirmation'
import {
  buildPmIdentifierDisplayText,
  buildPmOutcomeDisplay,
  formatPmCentsConfirmText,
} from './pmShared'

const resolvePmConfirmSideText = (payload) => {
  const side = String(payload?.side || '')
    .trim()
    .toUpperCase()
  if (side === 'BUY') return tGlobal('ui.app.text.prediction_markets_side_buy')
  if (side === 'SELL') return tGlobal('ui.app.text.prediction_markets_side_sell')
  return side || '--'
}

const resolvePmConfirmMarketText = (payload) =>
  buildPmIdentifierDisplayText({
    eventIdentifier:
      payload?.eventIdentifier ||
      payload?.event_identifier ||
      payload?.originalEventIdentifier ||
      payload?.original_event_identifier ||
      payload?.selectedTokenId ||
      payload?.selected_token_id ||
      payload?.token_id,
    marketLabelDisplay:
      payload?.market_label_display ||
      payload?.marketLabelDisplay ||
      payload?.instrument_label ||
      payload?.title,
  })

const buildPmConfirmPriceParts = (payload, strategyKey) => {
  if (strategyKey === 'twbp') {
    return [
      payload?.triggerPrice ?? payload?.trigger_price,
      payload?.priceRangeLower ?? payload?.price_range_lower,
      payload?.priceRangeUpper ?? payload?.price_range_upper,
    ]
      .map((value) => formatPmCentsConfirmText(value, { allowZero: true }))
      .filter((text) => text && text !== '--')
      .join(' / ')
  }

  if (strategyKey === 'trail') {
    return [
      payload?.activationPrice ?? payload?.activation_price,
      payload?.callbackDistance ?? payload?.callback_distance,
    ]
      .map((value) => formatPmCentsConfirmText(value, { allowZero: true }))
      .filter((text) => text && text !== '--')
      .join(' / ')
  }

  return formatPmCentsConfirmText(payload?.triggerPrice ?? payload?.trigger_price, {
    allowZero: true,
  })
}

const pmInlineConfirmBuilders = { btd: buildBTDPmInlineConfirmMessage }
export const buildPmInlineConfirmMessage = (payload, strategyKey) => {
  const buildStrategyConfirmation = pmInlineConfirmBuilders[strategyKey]
  if (buildStrategyConfirmation) return buildStrategyConfirmation(payload)
  const orderMode = String(payload?.orderMode || payload?.order_mode || 'BY_QUOTE')
    .trim()
    .toUpperCase()
  const amountLabel =
    orderMode === 'BY_BASE'
      ? tGlobal('ui.app.text.prediction_markets_amount_shares_label')
      : tGlobal('ui.app.text.prediction_markets_amount_label')
  const lines = [
    tGlobal('ui.task_order_confirmation.intro'),
    '',
    tGlobal('ui.task_order_confirmation.prediction_market', {
      p0: tGlobal('ui.task_card.text.specific_market'),
      p1: resolvePmConfirmMarketText(payload),
    }),
    tGlobal('ui.task_order_confirmation.prediction_direction', {
      p0: tGlobal('ui.app.text.prediction_markets_direction_label'),
      p1: resolvePmConfirmSideText(payload),
    }),
    tGlobal('ui.task_order_confirmation.prediction_outcome', {
      p0: tGlobal('ui.app.text.prediction_markets_outcome_label'),
      p1: buildPmOutcomeDisplay(payload),
    }),
    tGlobal('ui.task_order_confirmation.prediction_amount', {
      p0: amountLabel,
      p1: payload?.amount ?? '--',
    }),
  ]
  const priceText = buildPmConfirmPriceParts(payload, strategyKey)
  lines.push(
    tGlobal('ui.task_order_confirmation.prediction_price', {
      p0: tGlobal('ui.app.text.prediction_markets_cent_basis_label'),
      p1:
        priceText && priceText !== '--'
          ? priceText
          : tGlobal('ui.app.text.prediction_markets_mode_market'),
    }),
  )
  lines.push(
    tGlobal('ui.task_order_confirmation.prediction_task', { p0: strategyKey.toUpperCase() }),
  )
  lines.push('')
  lines.push(tGlobal('ui.task_order_confirmation.confirm'))
  return lines.join('\n')
}
