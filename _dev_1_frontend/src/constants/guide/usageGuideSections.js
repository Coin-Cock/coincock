export const USAGE_GUIDE_STORAGE_KEY = 'trade_active_usage_guide_section'
export const USAGE_GUIDE_SECTION_SWITCH_EVENT = 'trade-usage-guide-section-switch'
export const USAGE_GUIDE_SECTION_ID_NOTIFICATIONS = 'notifications'
export const USAGE_GUIDE_SECTION_ID_CHANGELOG = 'changelog'
export const USAGE_GUIDE_SECTION_ID_DOCS = 'docs'
export const DEFAULT_USAGE_GUIDE_SECTION_ID = USAGE_GUIDE_SECTION_ID_CHANGELOG

export const USAGE_GUIDE_SECTION_ITEMS = Object.freeze([
  {
    id: USAGE_GUIDE_SECTION_ID_NOTIFICATIONS,
    titleKey: 'ui.notification_center.title',
  },
  {
    id: USAGE_GUIDE_SECTION_ID_CHANGELOG,
    titleKey: 'ui.app.text.usage_guide_changelog_title',
  },
  {
    id: USAGE_GUIDE_SECTION_ID_DOCS,
    titleKey: 'ui.app.text.usage_guide_docs_title',
  },
])

export const USAGE_GUIDE_SECTION_IDS = Object.freeze(
  USAGE_GUIDE_SECTION_ITEMS.map((item) => item.id),
)
