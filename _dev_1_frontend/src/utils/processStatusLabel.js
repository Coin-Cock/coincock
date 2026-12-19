import { tGlobal } from '@/i18n'

const processStatusKeys = {
  PENDING: 'ui.formatters.text.pending',
  RUNNING: 'ui.formatters.text.running',
  WAITING: 'ui.formatters.text.waiting',
  EX_WAITING: 'ui.formatters.text.ex_waiting',
  SETTLING: 'ui.formatters.text.settling',
  COMPLETED: 'ui.formatters.text.completed',
  FAILED: 'ui.formatters.text.failed',
  CANCELLED: 'ui.formatters.text.cancelled',
  PARTIAL: 'ui.formatters.text.partial',
  PAUSED: 'ui.formatters.text.paused',
  EMPTY: 'ui.formatters.text.empty',
  WAITING_DISPATCH: 'ui.formatters.text.waiting_dispatch',
  LOADING: 'ui.formatters.text.loading',
  DRAFT: 'ui.formatters.text.draft',
}

export const getProcessStatusLabel = (status) =>
  Object.hasOwn(processStatusKeys, status) ? tGlobal(processStatusKeys[status]) : undefined
