export const ACCOUNT_MANAGEMENT_STORAGE_KEY = 'trade_active_account_management_section'
export const ACCOUNT_MANAGEMENT_PENDING_SECTION_STORAGE_KEY = 'trade_pending_account_management_section'
export const ACCOUNT_MANAGEMENT_SECTION_SWITCH_EVENT = 'trade:account-management-section-switch'

export const ACCOUNT_MANAGEMENT_SECTION_ID_TRADING_PLATFORM = 'trading-platform-accounts'
export const ACCOUNT_MANAGEMENT_SECTION_ID_SOCIAL_MEDIA = 'social-media-accounts'
export const ACCOUNT_MANAGEMENT_SECTION_ID_TWITTER_SOCIAL = 'twitter-social-accounts'
export const ACCOUNT_MANAGEMENT_SECTION_ID_DISCORD_SOCIAL = 'discord-social-accounts'

export const DEFAULT_ACCOUNT_MANAGEMENT_SECTION_ID = ACCOUNT_MANAGEMENT_SECTION_ID_TRADING_PLATFORM

export const ACCOUNT_MANAGEMENT_SECTION_ITEMS = Object.freeze([
  {
    id: ACCOUNT_MANAGEMENT_SECTION_ID_TRADING_PLATFORM,
    titleKey: 'ui.app.text.account_management_section_trading_platform_title',
  },
  {
    id: ACCOUNT_MANAGEMENT_SECTION_ID_TWITTER_SOCIAL,
    titleKey: 'ui.app.text.social_accounts_tab_twitter',
  },
  {
    id: ACCOUNT_MANAGEMENT_SECTION_ID_DISCORD_SOCIAL,
    titleKey: 'ui.app.text.discord_account_tab',
  },
  {
    id: ACCOUNT_MANAGEMENT_SECTION_ID_SOCIAL_MEDIA,
    titleKey: 'ui.app.text.social_accounts_tab_telegram',
  },
])

export const ACCOUNT_MANAGEMENT_SECTION_IDS = Object.freeze(
  ACCOUNT_MANAGEMENT_SECTION_ITEMS.map((item) => item.id),
)

export const setPendingAccountManagementSection = (sectionId) => {
  if (!ACCOUNT_MANAGEMENT_SECTION_IDS.includes(sectionId)) return
  try {
    sessionStorage.setItem(ACCOUNT_MANAGEMENT_PENDING_SECTION_STORAGE_KEY, sectionId)
  } catch {
    // ignore sessionStorage persistence failures
  }
  if (typeof window !== 'undefined') {
    window.dispatchEvent(
      new CustomEvent(ACCOUNT_MANAGEMENT_SECTION_SWITCH_EVENT, {
        detail: { sectionId },
      }),
    )
  }
}
