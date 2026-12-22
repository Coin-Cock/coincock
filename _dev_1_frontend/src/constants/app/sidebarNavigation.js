import TradingPanelIcon from '@/components/sidebar/icons/TradingPanelIcon.vue'
import AssetsOverviewIcon from '@/components/sidebar/icons/AssetsOverviewIcon.vue'
import OrderCenterIcon from '@/components/sidebar/icons/OrderCenterIcon.vue'
import ApiKeyIcon from '@/components/sidebar/icons/ApiKeyIcon.vue'
import SocialMediaMonitorIcon from '@/components/sidebar/icons/SocialMediaMonitorIcon.vue'
import UtilityToolsIcon from '@/components/sidebar/icons/UtilityToolsIcon.vue'
import UsageGuideIcon from '@/components/sidebar/icons/UsageGuideIcon.vue'
import UserCenterIcon from '@/components/sidebar/icons/UserCenterIcon.vue'
import SettingsIcon from '@/components/sidebar/icons/SettingsIcon.vue'
import SidebarThemeIcon from '@/components/sidebar/icons/SidebarThemeIcon.vue'

export const SIDEBAR_LAYOUT_MODES = Object.freeze({
  COLLAPSED: 'collapsed',
  EXPANDED: 'expanded',
  COMPACT: 'compact',
})

export const SIDEBAR_DISPLAY_POSITIONS = Object.freeze({
  LEFT: 'left',
  RIGHT: 'right',
})

export const SIDEBAR_DISPLAY_STYLES = Object.freeze({
  SOLID: 'solid',
  LIQUID_GLASS: 'liquid-glass',
})

export const SIDEBAR_LAYOUT_SEQUENCE = Object.freeze([
  SIDEBAR_LAYOUT_MODES.COLLAPSED,
  SIDEBAR_LAYOUT_MODES.COMPACT,
  SIDEBAR_LAYOUT_MODES.EXPANDED,
])

export const SIDEBAR_DISPLAY_POSITION_OPTIONS = Object.freeze(Object.values(SIDEBAR_DISPLAY_POSITIONS))
export const SIDEBAR_DISPLAY_STYLE_OPTIONS = Object.freeze(Object.values(SIDEBAR_DISPLAY_STYLES))
export const SIDEBAR_DISPLAY_POSITION_DEFAULT = SIDEBAR_DISPLAY_POSITIONS.LEFT
export const SIDEBAR_DISPLAY_STYLE_DEFAULT = SIDEBAR_DISPLAY_STYLES.SOLID
export const SIDEBAR_LAYOUT_STORAGE_KEY = 'trade_sidebar_layout_mode'
export const SIDEBAR_DISPLAY_POSITION_STORAGE_KEY = 'trade_sidebar_display_position'
export const SIDEBAR_DISPLAY_STYLE_STORAGE_KEY = 'trade_sidebar_display_style'
export const SIDEBAR_ORDER_STORAGE_KEY = 'trade_sidebar_nav_order'
export const SIDEBAR_BOTTOM_ORDER_STORAGE_KEY = 'trade_sidebar_bottom_nav_order'
export const SIDEBAR_VISIBILITY_STORAGE_KEY = 'trade_sidebar_nav_visibility'
export const SIDEBAR_STARTUP_TARGET_STORAGE_KEY = 'trade_sidebar_startup_target'
export const SIDEBAR_LAST_ACTIVE_STORAGE_KEY = 'trade_sidebar_last_active_nav'
export const SIDEBAR_DEFAULT_NAV_ID = 'trading-panel'
export const SIDEBAR_STARTUP_TARGET_LAST_ACTIVE = 'LAST_ACTIVE'

export const SIDEBAR_TOP_NAV_ITEMS = Object.freeze([
  {
    id: 'trading-panel',
    labelKey: 'ui.app.text.sidebar_trading_panel',
    icon: TradingPanelIcon,
  },
  {
    id: 'assets-overview',
    hasSections: true,
    labelKey: 'ui.app.text.sidebar_assets_overview',
    icon: AssetsOverviewIcon,
  },
  {
    id: 'order-center',
    hasSections: true,
    labelKey: 'ui.app.text.sidebar_order_center',
    icon: OrderCenterIcon,
  },
  {
    id: 'api-keys',
    hasSections: true,
    labelKey: 'ui.app.text.sidebar_api_keys',
    icon: ApiKeyIcon,
  },
  {
    id: 'social-media-monitor',
    hasSections: true,
    labelKey: 'ui.app.text.sidebar_social_media_monitor',
    icon: SocialMediaMonitorIcon,
  },
  {
    id: 'utility-tools',
    hasSections: true,
    labelKey: 'ui.app.text.sidebar_utility_tools',
    icon: UtilityToolsIcon,
  },
  {
    id: 'usage-guide',
    hasSections: true,
    labelKey: 'ui.app.text.sidebar_usage_guide',
    icon: UsageGuideIcon,
  },
])

export const SIDEBAR_BOTTOM_ACTION_ITEMS = Object.freeze([
  {
    id: 'theme-toggle',
    labelKey: 'ui.app.text.sidebar_theme_toggle',
    icon: SidebarThemeIcon,
    actionKey: 'toggle-theme',
  },
])

export const SIDEBAR_BOTTOM_PAGE_NAV_ITEMS = Object.freeze([
  {
    id: 'settings',
    hasSections: true,
    labelKey: 'ui.app.text.sidebar_settings',
    icon: SettingsIcon,
    visibilityLocked: true,
  },
  {
    id: 'user-center',
    labelKey: 'ui.app.text.sidebar_user_center',
    icon: UserCenterIcon,
    visibilityLocked: true,
  },
])

export const SIDEBAR_TOP_NAV_IDS = Object.freeze(SIDEBAR_TOP_NAV_ITEMS.map((item) => item.id))
export const SIDEBAR_BOTTOM_ACTION_IDS = Object.freeze(
  SIDEBAR_BOTTOM_ACTION_ITEMS.map((item) => item.id),
)
export const SIDEBAR_BOTTOM_PAGE_NAV_IDS = Object.freeze(
  SIDEBAR_BOTTOM_PAGE_NAV_ITEMS.map((item) => item.id),
)
export const SIDEBAR_BOTTOM_DISPLAY_ITEMS = Object.freeze([
  ...SIDEBAR_BOTTOM_ACTION_ITEMS,
  ...SIDEBAR_BOTTOM_PAGE_NAV_ITEMS,
])
export const SIDEBAR_BOTTOM_DISPLAY_IDS = Object.freeze(
  SIDEBAR_BOTTOM_DISPLAY_ITEMS.map((item) => item.id),
)
export const SIDEBAR_PAGE_NAV_ITEMS = Object.freeze([
  ...SIDEBAR_TOP_NAV_ITEMS,
  ...SIDEBAR_BOTTOM_PAGE_NAV_ITEMS,
])
export const SIDEBAR_PAGE_NAV_IDS = Object.freeze(SIDEBAR_PAGE_NAV_ITEMS.map((item) => item.id))
export const SIDEBAR_DISPLAY_ITEMS = Object.freeze([
  ...SIDEBAR_TOP_NAV_ITEMS,
  ...SIDEBAR_BOTTOM_DISPLAY_ITEMS,
])
export const SIDEBAR_DISPLAY_IDS = Object.freeze(SIDEBAR_DISPLAY_ITEMS.map((item) => item.id))
