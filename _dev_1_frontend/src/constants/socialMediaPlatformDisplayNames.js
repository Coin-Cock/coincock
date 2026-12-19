import { tGlobal } from '@/i18n'

export const SOCIAL_MEDIA_PLATFORM_DISPLAY_NAME_TELEGRAM = 'Telegram'
export const SOCIAL_MEDIA_PLATFORM_DISPLAY_NAME_TWITTER = 'Twitter'

export const getSocialMediaPlatformDisplayName = (platformId) => {
  const normalizedPlatformId = String(platformId || '')
    .trim()
    .toLowerCase()
  if (normalizedPlatformId === 'telegram') return SOCIAL_MEDIA_PLATFORM_DISPLAY_NAME_TELEGRAM
  if (normalizedPlatformId === 'twitter') return SOCIAL_MEDIA_PLATFORM_DISPLAY_NAME_TWITTER
  if (normalizedPlatformId === 'discord') return tGlobal('ui.app.text.discord_account_platform')
  return normalizedPlatformId || '--'
}
