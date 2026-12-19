import { tGlobal } from '@/i18n'
import { formatAlertTriggerLimit } from '../../shared/alertTriggerCount'
import { formatAlertCooldown } from '../../shared/alertDurationUnits'
import { strengthText, STRENGTH_DELAY_UNITS } from './useRelativeStrengthForm'

export function buildRelativeStrengthConfirmation(p) {
  const unit = STRENGTH_DELAY_UNITS[p.strengthDelayUnit]
  const row = (label, value) => `${label}: ${value}`
  const text = (key) => tGlobal(`strategy.strategy_alert.text.${key}`)
  const priceTypeKey = {
    LAST: 'strategy.strategy_alert.text.price_type_last_short',
    MARK: 'strategy.strategy_alert.text.price_type_mark_short',
    INDEX: 'strategy.strategy_alert.text.price_type_index_short',
    MID: 'strategy.strategy_alert.text.price_type_mid_short',
    ORACLE: 'strategy.strategy_alert.text.price_type_oracle_short',
    BEST_BID: 'ui.app.text.prediction_markets_best_bid_label',
    BEST_ASK: 'ui.app.text.prediction_markets_best_ask_label',
  }
  return [
    strengthText('confirm_title'), '',
    row(strengthText('group_a'), p.formulaA),
    row(strengthText('group_b'), p.formulaB),
    row(text('market_data_2'), text(p.marketType === 'SPOT' ? 'spot_goods' : 'futures')),
    row(text('price_type'), tGlobal(priceTypeKey[p.priceType])),
    row(strengthText('comparison_mode'), strengthText(p.comparisonMode.toLowerCase())),
    row(strengthText(`required_${p.comparisonMode.toLowerCase()}`), `${p.requiredCount} ${strengthText('times')}`),
    row(strengthText('criterion'), strengthText('criterion_value', { direction: strengthText(p.strengthDirection.toLowerCase()), threshold: p.strengthThreshold })),
    row(text('query_delay'), `${p.queryDelayMs / unit.factor} ${text(unit.key)}`),
    row(text('number_of_triggers'), formatAlertTriggerLimit(p)),
    row(text('trigger_cooldown_2'), formatAlertCooldown(p)),
    row(text('expiry_label'), p.expiry === 'CUSTOM' ? p.expiryTimeISO : tGlobal(`strategy.strategy_alert.label.${({ FOREVER: 'indefinitely', '1D': 'text_1_day', '1W': 'text_1_week', '1M': 'january' })[p.expiry]}`)),
    '', strengthText('confirm_finish'),
  ].join('\n')
}
