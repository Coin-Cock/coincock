import { tGlobal } from '@/i18n'

export const CONTROL_PROCESS_TYPE_LABEL_KEYS = {
  GENERAL_STOP: 'strategy.strategy_controlprocess.text.type_general_stop',
  GENERAL_START_PLAN: 'strategy.strategy_controlprocess.text.type_general_start_plan',
  GENERAL_SKIP_BUILTIN_ACTIVATION:
    'strategy.strategy_controlprocess.text.type_general_skip_builtin_activation',
  GENERAL_DISPATCH_PLAN_SLOTS:
    'strategy.strategy_controlprocess.text.type_general_dispatch_plan_slots',
  HANDOFF_SKIP_EXTERNAL_ACTIVATION:
    'strategy.strategy_controlprocess.text.type_handoff_skip_external_activation',
  TWAP_FORCE_FILL_REMAINING: 'strategy.strategy_controlprocess.text.type_twap_force_fill_remaining',
  CFSWING_FULL_CHASE: 'strategy.strategy_controlprocess.text.type_cfswing_chase',
  CFSWING_FULL_MARKET: 'strategy.strategy_controlprocess.text.type_cfswing_market',
  CPM_UNCONDITIONAL_TRIGGER: 'strategy.strategy_controlprocess.text.type_cpm_unconditional',
  GC_FINALIZE: 'strategy.strategy_controlprocess.text.type_gc_finalize',
}

export const buildControlProcessConfirmation = (payload) =>
  [
    tGlobal('ui.task_order_confirmation.intro'),
    '',
    tGlobal('ui.task_order_confirmation.task', { task: 'CTRL' }),
    tGlobal('ui.task_order_confirmation.control_type', {
      type: tGlobal(CONTROL_PROCESS_TYPE_LABEL_KEYS[payload.controlType]),
    }),
    tGlobal('ui.task_order_confirmation.control_targets'),
    ...payload.controlTargets.map((target) => `${target.displayName || target.id} (${target.id})`),
    '',
    tGlobal('ui.task_order_confirmation.confirm'),
  ].join('\n')
