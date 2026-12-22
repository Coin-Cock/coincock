import { orderTimeframes, premiumModeOptions, selectDefault as field } from '@/components/shared/selectDefaultOptions'

const label = (type, key) => `plan.plan_${type}.${key}`
const options = (type, labels) => Object.entries(labels).map(([value, key]) => [value, label(type, key)])
const premiumTitle = 'strategy.strategy_break_even.text.premium_requirement'
const cpmExecution = options('cpm', { MARKET: 'label.market_price', CHASE: 'label.follow_up_order_1s' })
const prerequisites = options('handoff', {
  PLAN_COMPLETED: 'label.no_matter_what',
  RELAY_A_COMPLETED: 'label.completed_passed_relay_single_tp_single_only',
  RELAY_B_COMPLETED: 'label.completed_passed_relay_single_b_sl_single_only',
  ANY_COMPLETED: 'label.any_side_completed',
})
const prerequisiteTitle = 'ui.trading_panel_select_defaults.prerequisite'

function gridFields(type, predictionMarket) {
  const grid = (key, title, initial, choices, context) =>
    field(`plan_${type}_${key}`, label(type, `text.${title}`), initial, options(type, choices), context)
  const execution = {
    ...(!predictionMarket && { CHASE: 'text.execution_chase_1s' }),
    MARKET: 'text.execution_market',
  }
  const executionTitle = 'ui.trading_panel_select_defaults.execution_method'
  return [
    ...(!predictionMarket ? [field('plan_grid01_rsi_timeframe',
      'ui.trading_panel_select_defaults.timeframe', '15m', orderTimeframes)] : []),
    grid('grid_type', 'grid_type', 'NEUTRAL', {
      NEUTRAL: 'text.neutral_grid', LONG: 'text.long_grid',
      ...(!predictionMarket && { SHORT: 'text.short_grid' }),
    }),
    grid('take_profit_mode', 'take_profit_condition', 'PRICE', {
      NONE: 'text.create_behavior_none', PRICE: 'text.tp_mode_price',
      PROFIT: 'text.tp_mode_profit_amount', ROI: 'text.tp_mode_return_rate',
    }),
    field(`plan_${type}_take_profit_execution_default`, executionTitle,
      predictionMarket ? 'MARKET' : 'CHASE', options(type, execution), label(type, 'text.take_profit_condition')),
    grid('stop_loss_mode', 'stop_loss_condition', 'PRICE', {
      NONE: 'text.create_behavior_none', PRICE: 'text.sl_mode_price',
      LOSS: 'text.sl_mode_loss_amount', ROI: 'text.sl_mode_return_rate',
    }),
    field(`plan_${type}_stop_loss_execution_default`, executionTitle,
      'MARKET', options(type, execution), label(type, 'text.stop_loss_condition')),
    grid('distribution', 'grid_distribution', 'ARITH', {
      ARITH: 'text.arithmetic_grid', GEOM: 'text.geometric_grid',
    }),
    grid('create_behavior', 'create_behavior', 'MARKET', {
      NONE: 'text.create_behavior_none', MARKET: 'text.create_behavior_market',
      ...(!predictionMarket && { CHASE: 'text.create_behavior_chase' }),
    }),
    grid('terminate_behavior', 'terminate_behavior', 'MARKET_CLOSE_ALL', {
      MARKET_CLOSE_ALL: 'text.terminate_behavior_market_close_all',
      ...(!predictionMarket && { CHASE_CLOSE_ALL: 'text.terminate_behavior_chase_close_all' }),
      KEEP_POSITION: 'text.terminate_behavior_keep_position',
    }),
  ]
}

export const planSelectDefaults = {
  CFSWING01: [field('paw01_be_premium_mode_select', premiumTitle, 'SMART', premiumModeOptions)],
  CFSWING02: [
    field('paw02_be_premium_mode_select', premiumTitle, 'SMART', premiumModeOptions),
    field('plan_cf02_baseline_mode', label('cfswing02', 'text.baseline_mode'), 'SL_PLUS_RR',
      options('cfswing02', {
        SL_PLUS_RR: 'text.baseline_mode_sl_plus_rr', TP_PLUS_RR: 'text.baseline_mode_tp_plus_rr',
        SL_RATIO_PLUS_RR: 'text.baseline_mode_sl_ratio_plus_rr',
        TP_RATIO_PLUS_RR: 'text.baseline_mode_tp_ratio_plus_rr',
      })),
  ],
  CPM: [
    field('cpm_trigger_type', label('cpm', 'text.joint_trigger_conditions'), 'PNL',
      options('cpm', { PNL: 'label.global_pnl', FORMULA: 'label.signal_formula' })),
    field('cpm_default_exec_open', label('cpm', 'text.default_way_open_position'), 'CHASE', cpmExecution),
    field('cpm_default_exec_close', label('cpm', 'text.default_way_close_position'), 'CHASE', cpmExecution),
  ],
  HANDOFF: [
    field('ho_prereq_cond_default', prerequisiteTitle, 'PLAN_COMPLETED', prerequisites),
    field('ho_default_type', 'ui.trading_panel_select_defaults.plan_type', 'BRACKET',
      options('handoff', { BRACKET: 'label.bracket', CUSTOM: 'label.custom' })),
  ],
  GRID01: gridFields('grid01', false),
  GRID02: gridFields('grid02', true),
  GC: [field('gc_prereq_cond_default', prerequisiteTitle, 'PLAN_COMPLETED', prerequisites)],
}
