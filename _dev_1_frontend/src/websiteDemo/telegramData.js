import { tGlobal } from '@/i18n'
import { demoTimestamp } from './tradingData'

const accountId = 'demo-telegram'
const channelId = 'demo-market-updates'
const taskId = 'demo-telegram-task'
const groupId = 'demo-monitor-group'
const channelName = () => tGlobal('ui.website_demo.telegram_channel')

export const telegramDemoResponses = [
  ['/telegram-monitor/runtime', () => ({ running: true, service_state: { runtime_enabled: true } })],
  ['/telegram-monitor/log-settings', () => ({ record_enabled: false, transport_enabled: false })],
  ['/telegram-monitor/accounts', () => ({
    accounts: [{
      telegram_account_id: accountId,
      label: tGlobal('ui.website_demo.account_name', { exchange: 'Telegram' }),
      authorized: true, enabled: true,
    }],
    layout_rows: [{ id: 'demo-social', items: [accountId] }],
  })],
  ['/telegram-monitor/cards', () => ({
    cards: {
      channels: [{
        telegram_card_id: channelId, telegram_card_type: 'channel',
        telegram_card_nickname: channelName(), telegram_object_name: channelName(),
        telegram_official_id: '100001', telegram_official_id_field: 'channel_id',
      }],
    },
  })],
  ['/telegram-monitor/tasks', () => ({
    tasks: [{
      telegram_monitor_task_id: taskId, telegram_account_id: accountId,
      telegram_task_group_id: groupId, telegram_target_kind: 'channel',
      telegram_target_card_id: channelId, telegram_task_alias: tGlobal('ui.website_demo.telegram_task'),
      telegram_keyword_text: 'BTC', telegram_keywords: ['BTC'],
      telegram_task_runtime_ready: true, telegram_task_runtime_connected: true, telegram_trigger_count: 1,
    }],
    task_groups: [{
      telegram_task_group_id: groupId, telegram_task_group_title: tGlobal('ui.website_demo.telegram_group'),
      telegram_task_group_task_ids: [taskId],
    }],
    default_task_group_id: groupId,
  })],
  ['/telegram-monitor/chat-records', () => ({
    pagination: { page: 1, total: 1, total_pages: 1 },
    records: [{
      telegram_record_id: 'demo-message-1', telegram_message_id: 1, telegram_monitor_task_id: taskId,
      telegram_account_id: accountId, telegram_target_card_id: channelId,
      telegram_sender_display_name: channelName(), telegram_text: tGlobal('ui.website_demo.telegram_message'),
      received_at: demoTimestamp,
    }],
  })],
  ['/telegram-monitor/chat-record-settings', () => ({ max_records: 10000 })],
  ['/telegram-monitor/global-keywords', () => ({ global_keywords: {} })],
  ['/telegram-monitor/capture/dialogs', () => ({ channels: [{ peer_id: '100001', title: channelName() }] })],
]
