import { tGlobal } from '@/i18n'

export const buildWickOrderConfirmation = (payload) =>
  [
    tGlobal('ui.task_order_confirmation.intro'),
    '',
    tGlobal('ui.task_order_confirmation.symbol', {
      symbol: String(payload.symbol || '').toUpperCase() || '--',
    }),
    tGlobal('ui.task_order_confirmation.task', { task: 'WICK' }),
    '',
    tGlobal('ui.task_order_confirmation.wick_review'),
    '',
    tGlobal('ui.task_order_confirmation.confirm'),
  ].join('\n')
