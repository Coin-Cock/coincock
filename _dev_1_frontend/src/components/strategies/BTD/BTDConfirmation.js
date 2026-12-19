import { tGlobal } from '@/i18n'
import {
  buildPmIdentifierDisplayText,
  buildPmOutcomeDisplay,
  formatPmCentsConfirmText,
} from '../predictionMarket/pmShared'

export const buildBTDPmInlineConfirmMessage = (payload) => {
  const text = (key) => tGlobal('strategy.strategy_btd.text.' + key)
  const market = buildPmIdentifierDisplayText({
    eventIdentifier: payload.eventIdentifier,
    marketLabelDisplay: payload.market_label_display,
  })
  const side = tGlobal(
    payload.side === 'BUY'
      ? 'ui.app.text.prediction_markets_side_buy'
      : 'ui.app.text.prediction_markets_side_sell',
  )
  const amountLabel = tGlobal(
    payload.orderMode === 'BY_BASE'
      ? 'ui.app.text.prediction_markets_amount_shares_label'
      : 'ui.app.text.prediction_markets_amount_label',
  )
  const callback =
    payload.callbackMode === 'DIST'
      ? formatPmCentsConfirmText(payload.callbackDistance)
      : `${payload.callbackRate}%`
  const dynamic = payload.executionMethod === 'DYNAMIC'
  return [
    text('confirm_title'),
    '',
    `${tGlobal('ui.task_card.text.specific_market')}${market}`,
    `${tGlobal('ui.app.text.prediction_markets_direction_label')}: ${side}`,
    `${tGlobal('ui.app.text.prediction_markets_outcome_label')}: ${buildPmOutcomeDisplay(payload)}`,
    `${amountLabel}: ${payload.amount}`,
    Number(payload.activationPrice) > 0
      ? tGlobal('strategy.strategy_btd.text.card_price_activation', {
          condition: payload.side === 'BUY' ? '>' : '<',
          price: formatPmCentsConfirmText(payload.activationPrice),
        })
      : text('card_immediate'),
    dynamic ? text('dynamic_order') : tGlobal('strategy.strategy_trail.label.market_price'),
    tGlobal('strategy.strategy_btd.text.' + (dynamic ? 'card_dynamic_callback' : 'card_callback'), {
      extreme: tGlobal(
        payload.side === 'BUY'
          ? 'strategy.strategy_trail.text.highest_price'
          : 'strategy.strategy_trail.text.is_buy_3',
      ),
      movement: tGlobal(
        payload.side === 'BUY'
          ? 'strategy.strategy_trail.text.retracement'
          : 'strategy.strategy_trail.text.is_buy_4',
      ),
      callback,
    }),
    text('confirm_task'),
    '',
    text('confirm_execute'),
  ].join('\n')
}
