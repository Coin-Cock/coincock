import { maskApiAccountValue } from '@/components/account/apiKeys/apiAccountDefinitions'
import { TELEGRAM_PHONE_DIAL_CODES } from '@/components/account/socialAccounts/telegramPhoneDialCodes'
import { tGlobal } from '@/i18n'
import {
  SOCIAL_MEDIA_PLATFORM_DISPLAY_NAME_TELEGRAM,
  SOCIAL_MEDIA_PLATFORM_DISPLAY_NAME_TWITTER,
} from '@/constants/socialMediaPlatformDisplayNames'

export const SOCIAL_ACCOUNT_PLATFORM_OPTIONS = Object.freeze([
  {
    id: 'telegram',
    nameKey: 'ui.app.text.social_accounts_platform_telegram',
    displayName: SOCIAL_MEDIA_PLATFORM_DISPLAY_NAME_TELEGRAM,
  },
  {
    id: 'twitter',
    nameKey: 'ui.app.text.social_accounts_platform_twitter',
    displayName: SOCIAL_MEDIA_PLATFORM_DISPLAY_NAME_TWITTER,
  },
  {
    id: 'discord',
    nameKey: 'ui.app.text.discord_account_platform',
    displayName: tGlobal('ui.app.text.discord_account_platform'),
  },
])

export const SOCIAL_ACCOUNT_FIELDS_BY_PLATFORM = Object.freeze({
  telegram: [
    {
      key: 'apiId',
      labelKey: 'ui.app.text.social_accounts_field_api_id',
      required: true,
    },
    {
      key: 'apiHash',
      labelKey: 'ui.app.text.social_accounts_field_api_hash',
      required: true,
    },
  ],
  twitter: [
    {
      key: 'bearerToken',
      labelKey: 'ui.app.text.social_accounts_field_twitter_bearer_token',
      required: true,
    },
  ],
  discord: [
    {
      key: 'botToken',
      labelKey: 'ui.app.text.discord_account_field_bot_token',
      required: true,
    },
  ],
})

const buildTelegramPhoneValueParts = (rawValue) => {
  const rawText = String(rawValue || '').trim()
  const digits = rawText.replace(/[^\d]/g, '')
  if (!rawText.startsWith('+') || !digits) return []

  const dialCode = TELEGRAM_PHONE_DIAL_CODES.find((code) => digits.startsWith(code))
  if (!dialCode) return []

  const localNumber = digits.slice(dialCode.length)
  if (!localNumber) return []

  return [
    { key: 'dialCode', text: `+${dialCode}`, highlight: false },
    { key: 'localNumber', text: localNumber, highlight: true },
  ]
}

export const getSocialAccountPlatformOption = (platformId) => {
  const normalizedPlatformId = String(platformId || '')
    .trim()
    .toLowerCase()
  return (
    SOCIAL_ACCOUNT_PLATFORM_OPTIONS.find((option) => option.id === normalizedPlatformId) ||
    SOCIAL_ACCOUNT_PLATFORM_OPTIONS[0]
  )
}

export const getSocialAccountFields = (platformId) => {
  const normalizedPlatformId = getSocialAccountPlatformOption(platformId).id
  return SOCIAL_ACCOUNT_FIELDS_BY_PLATFORM[normalizedPlatformId] || []
}

export const getSocialAccountDeleteConfirmKeys = (platformId) => {
  const normalizedPlatformId = getSocialAccountPlatformOption(platformId).id
  if (normalizedPlatformId === 'twitter') {
    return {
      first: 'ui.app.text.social_accounts_twitter_delete_confirm_first_param0',
      second: 'ui.app.text.social_accounts_twitter_delete_confirm_second_param0',
    }
  }
  if (normalizedPlatformId === 'discord') {
    return {
      first: 'ui.app.text.discord_account_delete_confirm_first_param0',
      second: 'ui.app.text.discord_account_delete_confirm_second_param0',
    }
  }
  return {
    first: 'ui.app.text.social_accounts_delete_confirm_first_param0',
    second: 'ui.app.text.social_accounts_delete_confirm_second_param0',
  }
}

export const buildSocialAccountParameterRows = (account, translate) => {
  const fields = getSocialAccountFields(account?.platformId || account?.platform_id)
  const params = account?.params && typeof account.params === 'object' ? account.params : {}
  const baseRows = fields
    .map((field) => ({
      key: field.key,
      label: translate(field.labelKey),
      value: maskApiAccountValue(params[field.key]),
    }))
    .filter((row) => row.value !== '--')
  const phoneRows = []
  const telegramRows = []
  const discordRows = []
  if (account?.phone) {
    const phoneValue = String(account.phone || '').trim()
    phoneRows.push({
      key: 'phone',
      label: translate('ui.app.text.social_accounts_telegram_phone_label'),
      value: phoneValue,
      valueParts: buildTelegramPhoneValueParts(phoneValue),
    })
  }
  if (account?.authorizedUsername) {
    telegramRows.push({
      key: 'authorizedUsername',
      label: translate('ui.app.text.social_accounts_telegram_username_label'),
      value: account.authorizedUsername,
    })
  }
  if (account?.authorizedUserId !== null && account?.authorizedUserId !== undefined) {
    telegramRows.push({
      key: 'authorizedUserId',
      label: translate('ui.app.text.social_accounts_telegram_user_id_label'),
      value: String(account.authorizedUserId),
    })
  }
  if (account?.botUsername) {
    discordRows.push({
      key: 'botUsername',
      label: translate('ui.app.text.discord_account_bot_username_label'),
      value: String(account.botUsername),
    })
  }
  if (account?.botUserId) {
    discordRows.push({
      key: 'botUserId',
      label: translate('ui.app.text.discord_account_bot_user_id_label'),
      value: String(account.botUserId),
    })
  }
  return [...phoneRows, ...baseRows, ...telegramRows, ...discordRows]
}

