import { singleCard } from './price'
import { tGlobal } from '@/i18n'
import { webhookText } from '@/components/strategies/alert/objects/webhook/webhookDisplay'
import WebhookLinkActions from './WebhookLinkActions.vue'

const terminalStatuses = new Set(['COMPLETED', 'CANCELLED', 'FAILED', 'PARTIAL', 'EXPIRED'])

export const webhookCard = {
  ...singleCard,
  primary: (task) => ({
    label: webhookText('card_url_label'),
    value: '',
    actions: task.params.webhookCredentialId && !terminalStatuses.has(task.status)
      ? { component: WebhookLinkActions, props: { taskId: task.task_id } }
      : null,
    subtext: '',
  }),
  monitor: () => ({
    label: tGlobal('ui.task_card.text.monitoring_object'), value: webhookText('name'), subtext: '',
  }),
  current: (task) => ({
    label: webhookText('message_label'),
    value: task?.realtime_stats?.webhook_message ?? '--', subtext: '',
  }),
  monitorSubtext: () => '',
}
