const STRATEGIES = new Set(['twap', 'twbp', 'pm_twap', 'pm_twbp'])

export const getTwapActivationNoticeKey = (task) =>
  STRATEGIES.has(String(task?.strategy_name || '').trim().toLowerCase())
    ? 'ui.task_card.tooltip.manual_activate_twap_timing'
    : ''
