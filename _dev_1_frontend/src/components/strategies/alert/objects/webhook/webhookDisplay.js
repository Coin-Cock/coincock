import { tGlobal } from '@/i18n'
import { formatAlertTriggerLimit } from '../../shared/alertTriggerCount'
import { formatAlertCooldown } from '../../shared/alertDurationUnits'

export const webhookText = (key, params) =>
  tGlobal(`strategy.strategy_alert.webhook.${key}`, params)

export const isWebhookTask = (task) =>
  task?.strategy_name === 'alert' && task?.params?.alertMode === 'WEBHOOK'

export const isWebhookMessageBanner = (task, messageKey) =>
  isWebhookTask(task) && messageKey === 'strategy.strategy_alert.webhook.notification_message'

export const webhookAliasError = (value) =>
  String(value || '').trim() ? '' : webhookText('nickname_required')

export function buildWebhookConfirmation(params) {
  return [
    webhookText('name'),
    webhookText('confirmation_alias', { alias: params.taskAlias }),
    webhookText('confirmation_url', { url: params.webhookUrl }),
    webhookText('confirmation_count', { count: formatAlertTriggerLimit(params) }),
    webhookText('confirmation_cooldown', { cooldown: formatAlertCooldown(params) }),
    webhookText('confirmation_expiry', {
      expiry: params.expiry === 'CUSTOM' ? params.expiryTimeISO : tGlobal(
        `strategy.strategy_alert.label.${{
          FOREVER: 'indefinitely', '1D': 'text_1_day', '1W': 'text_1_week', '1M': 'january',
        }[params.expiry]}`,
      ),
    }),
  ].join('\n')
}
