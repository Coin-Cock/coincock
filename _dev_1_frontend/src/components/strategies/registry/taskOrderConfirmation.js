import { tGlobal } from '@/i18n'
import { buildAlertConfirmMessage } from '../alert/alertOrderConfirmation'
import { buildCloseAllConfirmation } from '../closeall/closeAllConfig'
import { buildControlProcessConfirmation } from '../controlProcess/controlProcessConfirmation'
import { buildPmInlineConfirmMessage } from '../predictionMarket/pmOrderConfirmation'
import { isPredictionMarketMarketType } from '../predictionMarket/pmShared'
import { buildWickOrderConfirmation } from '../wick/WickOrderConfirmation'

const taskBuilders = {
  alert: buildAlertConfirmMessage,
  closeall: buildCloseAllConfirmation,
  controlprocess: buildControlProcessConfirmation,
  wick: buildWickOrderConfirmation,
}
const predictionBuilders = Object.fromEntries(
  ['break_even', 'chase', 'twap', 'twbp', 'trail', 'btd', 'signal'].map((key) => [
    key,
    buildPmInlineConfirmMessage,
  ]),
)

export const buildTaskOrderConfirmation = (payload, selectedStrategy = payload.strategy_name) => {
  const strategyKey = String(payload.strategy_name || selectedStrategy || '').toLowerCase()
  const taskBuilder = taskBuilders[strategyKey]
  if (taskBuilder) return taskBuilder(payload)
  const predictionBuilder = predictionBuilders[strategyKey]
  if (
    predictionBuilder &&
    isPredictionMarketMarketType(payload.marketType || payload.market_type)
  ) {
    return predictionBuilder(payload, strategyKey)
  }
  const actionKey = `${String(payload.action || '').toLowerCase()}_${String(payload.side || '').toLowerCase()}`
  const direction =
    String(payload.marketType || '').toUpperCase() === 'FUTURES'
      ? tGlobal(`ui.task_order_confirmation.direction_${actionKey}`)
      : tGlobal(
          payload.side === 'BUY'
            ? 'ui.task_order_confirmation.spot_buy'
            : 'ui.task_order_confirmation.spot_sell',
        )
  return [
    tGlobal('ui.task_order_confirmation.intro'),
    '',
    tGlobal('ui.task_order_confirmation.symbol', {
      symbol: String(payload.symbol || '').toUpperCase() || '--',
    }),
    tGlobal('ui.task_order_confirmation.direction', { direction }),
    tGlobal('ui.task_order_confirmation.amount', {
      amount: payload.amount ?? '--',
      unit: tGlobal(
        payload.orderMode === 'BY_QUOTE'
          ? 'ui.task_order_confirmation.unit_quote'
          : 'ui.task_order_confirmation.unit_coin',
      ),
    }),
    tGlobal('ui.task_order_confirmation.task', { task: strategyKey.toUpperCase() }),
    '',
    tGlobal('ui.task_order_confirmation.confirm'),
  ].join('\n')
}
