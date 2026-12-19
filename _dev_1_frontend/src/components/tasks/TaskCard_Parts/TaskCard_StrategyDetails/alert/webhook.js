import { singleCard } from './price'
import { tGlobal } from '@/i18n'
import { webhookText } from '@/components/strategies/alert/objects/webhook/webhookDisplay'

export const webhookCard = {
  ...singleCard,
  primary: (task) => ({
    label: webhookText('card_url_label'),
    value: task.params.webhookUrl,
    copyLink: task.params.webhookUrl,
    copyTitleKey: 'strategy.strategy_alert.webhook.copy_url',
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
