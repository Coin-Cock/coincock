import { tGlobal } from '@/i18n'
import { orderTimeframes, premiumModeOptions, selectDefault as field } from '@/components/shared/selectDefaultOptions'
import { CONTROL_PROCESS_TYPE_LABEL_KEYS } from '@/components/strategies/controlProcess/controlProcessConfirmation'
import { alertSelectDefaults } from '@/components/strategies/alert/alertSelectDefaults'
import { getLimitInExchangeTimeInForceOptions } from '@/components/strategies/composables/limitInExchangeConfig'

const strategy = (type, key) => `strategy.strategy_${type}.${key}`
const choose = (type, labels) => Object.entries(labels).map(([value, label]) => [value, strategy(type, label)])
const executionTitle = strategy('trail', 'text.execution_method')
const timeframeTitle = 'ui.trading_panel_select_defaults.timeframe'
const predictionMarket = 'ui.app.text.sidebar_prediction_markets'
const execution = choose('trail', { CHASE: 'label.chase_order_1s', MARKET: 'label.market_price' })
const priceReferences = [
  ['LAST', strategy('trail', 'text.trigger_price_ref_last')],
  ['MARK', strategy('trail', 'text.trigger_price_ref_mark')],
  ['INDEX', strategy('cond', 'text.trigger_price_ref_index')],
]
const breakEvenModes = choose('break_even', {
  LIMIT_EXCHANGE_PO: 'label.exchange_limit_loss_po',
  MARKET_MONITOR: 'label.local_monitoring_tracking_market_price_stop_loss',
  CHASE_MONITOR: 'label.local_monitoring_tracking_orders_stopping_losses',
  MARKET_EXCHANGE_MARK: 'label.exchange_direct_market_price_loss_mark',
  MARKET_EXCHANGE: 'label.exchange_direct_market_price_loss',
  MARKET_NORMAL: 'label.local_monitoring_ordinary_market_price_stop_loss',
  CHASE_NORMAL: 'label.local_monitoring_ordinary_order_chasing_stop_loss',
})
const breakEvenPredictionModes = () => [
  { value: 'LIMIT_EXCHANGE_PO', label: tGlobal(breakEvenModes[0][1]) },
  ...['NORMAL', 'MONITOR'].flatMap(mode => ['LAST', 'MID'].map(basis => ({
    value: `PM_MARKET_${mode}_${basis}`,
    label: `${tGlobal(breakEvenModes.find(([value]) => value === `MARKET_${mode}`)[1])} · ${tGlobal(
      basis === 'LAST' ? 'ui.app.text.prediction_markets_last_trade_label' : 'ui.app.text.prediction_markets_midpoint_label',
    )}`,
  }))),
]
const chaseTarget = choose('chase', {
  BBO_PRICE: 'text.best_bid_ask_price',
  BBO_DISTANCE: 'text.best_bid_ask_distance',
})

function slicedOrder(type, tail) {
  return [
    field(`${type}_default_exec_type`, executionTitle, 'CHASE', execution),
    field(`${type}_default_insufficient_funds_behavior`, strategy(type, 'text.insufficient_funds_behavior'), 'STOP',
      choose(type, { STOP: 'label.insufficient_funds_stop', CONTINUE: 'label.insufficient_funds_continue' })),
    field(`${type}_default_tail_mode`, strategy(type, 'text.tail_mode_with_question'), tail,
      choose(type, { FILL_REMAINING: 'label.fill_remaining_plan_quota', IGNORE_REMAINING: 'label.ignore_remaining_plan_quota' })),
  ]
}

function flipMethod(key, title, none) {
  const permitted = breakEvenModes.filter(([value]) => !['LIMIT_EXCHANGE_PO', 'MARKET_EXCHANGE_MARK'].includes(value))
  return field(`flip_${key}_method`, strategy('flip', title), 'NONE',
    [['NONE', strategy('flip', none)], ...permitted])
}

export const strategySelectDefaults = {
  chase: [
    field('chase_mock_execution_venue', strategy('chase', 'text.execution_venue'), 'LOCAL_DISPATCH',
      choose('chase', { LOCAL_DISPATCH: 'text.local_dispatch', EXCHANGE_NATIVE: 'text.exchange_native' })),
    ...[
      ['chase_okx_native_target_object', 'ui.trading_panel_select_defaults.okx'],
      ['chase_gate_native_target_object', 'ui.trading_panel_select_defaults.gate'],
      ['chase_pm_bbo_target_object', predictionMarket],
    ].map(([key, context]) => field(key, strategy('chase', 'text.target_object'), 'BBO_PRICE', chaseTarget, context)),
  ],
  limit_in_exchange: [
    field('limit_in_ex_tif_default', strategy('limit', 'text.effective_time'), 'GTC', getLimitInExchangeTimeInForceOptions),
    field('pm_limit_validity_default', 'ui.app.text.prediction_markets_validity_label', 'GTC',
      ['GTC', 'GTC_PO', 'GTD', 'GTD_PO', 'FOK', 'FAK', 'IOC'].map(value =>
        [value, `ui.app.text.prediction_markets_validity_${value.toLowerCase()}`]), predictionMarket),
  ],
  twap: slicedOrder('twap', 'FILL_REMAINING'),
  break_even: [
    field('be_default_exec_type', strategy('break_even', 'text.execution_venue'), 'MARKET_MONITOR', breakEvenModes),
    field('be_pm_exec_price_basis', strategy('break_even', 'text.execution_venue'), 'PM_MARKET_NORMAL_LAST', breakEvenPredictionModes, predictionMarket),
    field('be_premium_mode_select', strategy('break_even', 'text.premium_requirement'), 'SMART', premiumModeOptions),
  ],
  cond: [
    field('cond_execution_venue', strategy('trail', 'text.execution_venue'), 'EXCHANGE',
      choose('cond', { EXCHANGE: 'text.execution_venue_exchange', LOCAL: 'text.execution_venue_local' })),
    field('cond_trigger_price_ref_default', 'ui.trading_panel_select_defaults.price_reference', 'LAST', priceReferences),
    field('cond_pm_trigger_price_type', 'ui.trading_panel_select_defaults.price_reference', 'LAST',
      [priceReferences[0], ['MID', 'strategy.strategy_alert.text.price_type_mid_short']], predictionMarket),
  ],
  trail: [
    field('trail_execution_venue', strategy('trail', 'text.execution_venue'), 'LOCAL',
      choose('trail', { EXCHANGE: 'label.execution_venue_exchange_trailing_market', LOCAL: 'label.execution_venue_local_trailing' })),
    field('rsi_default_tf', timeframeTitle, '15m', orderTimeframes),
    field('trail_default_exec_type', executionTitle, 'CHASE', execution),
  ],
  wick: [field('wick_rsi_tf', timeframeTitle, 'NONE',
    [['NONE', strategy('wick', 'label.no_rsi')], ...orderTimeframes.slice(0, 3), '30m', '1h', '4h'])],
  btd: [
    field('rsi_default_tf', timeframeTitle, '15m', orderTimeframes),
    field('btd_default_exec_type', executionTitle, 'CHASE', [['DYNAMIC', strategy('btd', 'text.dynamic_order')], ...execution]),
  ],
  closeall: [field('closeall_default_exec_type', executionTitle, 'CHASE', execution)],
  signal: [field('signal_default_exec_type', executionTitle, 'CHASE', execution)],
  strangle: [field('strangle_default_exec_type', strategy('strangle', 'text.execution_method_2'), 'EXCHANGE',
    choose('strangle', {
      EXCHANGE: 'label.exchange_listed_market_price_conditional_order',
      LOCAL: 'label.local_monitoring_order_chasing_1s',
      LOCAL_MARKET: 'label.local_monitoring_market_price',
    }))],
  flip: [
    flipMethod('forward_be', 'text.forward_be_venue', 'label.forward_no_capital_guarantee'),
    flipMethod('reverse_be', 'text.reverse_be_venue', 'label.reverse_no_capital_guarantee'),
    flipMethod('reverse_stop', 'text.reverse_stop_venue', 'label.reverse_no_stop_loss'),
  ],
  twbp: slicedOrder('twbp', 'IGNORE_REMAINING'),
  controlprocess: [field('controlprocess_default_type', strategy('controlprocess', 'text.control_type'),
    Object.keys(CONTROL_PROCESS_TYPE_LABEL_KEYS)[0], Object.entries(CONTROL_PROCESS_TYPE_LABEL_KEYS))],
  alert: alertSelectDefaults,
}
