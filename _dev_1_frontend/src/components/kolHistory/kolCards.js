import api from '@/services/api/client'
import { fetchTwitterMonitorCards } from '@/components/twitterMonitor/twitterMonitorTaskService'
import { fetchDiscordMonitorCards } from '@/components/discordMonitor/discordMonitorTaskService'
import { fetchTelegramMonitorCards } from '@/components/telegramMonitor/telegramMonitorCaptureService'

export const kolPlatforms = ['twitter', 'discord', 'telegram']
const loaders = {
  twitter: fetchTwitterMonitorCards,
  discord: async () => (await fetchDiscordMonitorCards()).members,
  telegram: async () => (await fetchTelegramMonitorCards()).privateChats.filter(
    card => !card.telegram_is_bot && !card.telegram_card_id.startsWith('telegram_monitor_card_pending_'),
  ),
}

export async function loadKolCards(platform) {
  const cards = await loaders[platform]()
  return cards.map(card => ({
    id: card[`${platform}_card_id`],
    label: card[`${platform}_card_nickname`] || card[`${platform}_card_name`]
      || card[`${platform}_object_name`] || card[`${platform}_username`] || card[`${platform}_card_id`],
    account_id: card[`${platform}_account_id`],
    hasAvatar: Boolean(card[`${platform}_avatar_available`] || card[`${platform}_avatar_updated_at`]),
    remoteAvatar: platform === 'discord' ? card.discord_avatar_url : '',
  }))
}

export async function loadKolCardAvatar(platform, card) {
  if (!card.hasAvatar) return card.remoteAvatar || ''
  try {
    const { data } = await api.get(`/${platform}-monitor/cards/${encodeURIComponent(card.id)}/avatar`, {
      responseType: 'blob', skipErrorToast: true,
    })
    return URL.createObjectURL(data)
  } catch {
    return card.remoteAvatar || ''
  }
}
