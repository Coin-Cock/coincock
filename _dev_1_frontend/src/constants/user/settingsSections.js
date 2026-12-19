export const SETTINGS_STORAGE_KEY = 'trade_active_settings_section'
export const SETTINGS_SECTION_SWITCH_EVENT = 'trade-settings:set-active-section'
export const SETTINGS_GENERAL_CONTROL_OPEN_EVENT = 'trade-settings:open-general-control'
export const SETTINGS_GENERAL_PENDING_CONTROL_STORAGE_KEY = 'trade_pending_settings_general_control'

export const SETTINGS_SECTION_ID_GENERAL = 'general-settings'
export const SETTINGS_SECTION_ID_PANEL_PREFERENCES = 'trading-panel-preferences'
export const SETTINGS_SECTION_ID_FEE_RATE = 'fee-rate-settings'
export const SETTINGS_SECTION_ID_POSITION_DATA = 'position-data'
export const SETTINGS_SECTION_ID_ORDER_DATA = 'order-data'
export const SETTINGS_SECTION_ID_SUBSCRIPTION_DATA = 'subscription-data'
export const SETTINGS_SECTION_ID_MARKET_RULE_DATA = 'market-rule-data'
export const SETTINGS_SECTION_ID_BINANCE_USDC_PAIRS = 'binance-usdc-pairs'
export const SETTINGS_SECTION_ID_HYPERLIQUID_HIP3 = 'hyperliquid-hip3-markets'

export const DEFAULT_SETTINGS_SECTION_ID = SETTINGS_SECTION_ID_POSITION_DATA

export const SETTINGS_SECTION_ITEMS = Object.freeze([
  {
    id: SETTINGS_SECTION_ID_GENERAL,
    titleKey: 'ui.app.text.settings_section_general_title',
    descriptionKey: 'ui.app.text.settings_section_general_description',
  },
  {
    id: SETTINGS_SECTION_ID_PANEL_PREFERENCES,
    titleKey: 'ui.app.text.settings_section_panel_preferences_title',
    descriptionKey: 'ui.app.text.settings_section_panel_preferences_description',
  },
  {
    id: SETTINGS_SECTION_ID_FEE_RATE,
    titleKey: 'ui.app.text.settings_section_fee_rate_title',
    descriptionKey: 'ui.app.text.settings_section_fee_rate_description',
  },
  {
    id: SETTINGS_SECTION_ID_POSITION_DATA,
    titleKey: 'ui.app.text.settings_section_position_data_title',
    descriptionKey: 'ui.app.text.settings_section_position_data_description',
  },
  {
    id: SETTINGS_SECTION_ID_ORDER_DATA,
    titleKey: 'ui.app.text.settings_section_order_data_title',
    descriptionKey: 'ui.app.text.settings_section_order_data_description',
  },
  {
    id: SETTINGS_SECTION_ID_SUBSCRIPTION_DATA,
    titleKey: 'ui.app.text.settings_section_subscription_data_title',
    descriptionKey: 'ui.app.text.settings_section_subscription_data_description',
  },
  {
    id: SETTINGS_SECTION_ID_MARKET_RULE_DATA,
    titleKey: 'ui.app.text.market_rule_data_title',
    descriptionKey: 'ui.app.text.market_rule_data_description',
  },
  {
    id: SETTINGS_SECTION_ID_BINANCE_USDC_PAIRS,
    titleKey: 'ui.app.text.settings_section_binance_usdc_pairs_title',
    descriptionKey: 'ui.app.text.settings_section_binance_usdc_pairs_description',
  },
  {
    id: SETTINGS_SECTION_ID_HYPERLIQUID_HIP3,
    titleKey: 'ui.app.text.settings_section_hyperliquid_hip3_title',
    descriptionKey: 'ui.app.text.settings_section_hyperliquid_hip3_description',
  },
])

export const SETTINGS_SECTION_IDS = Object.freeze(SETTINGS_SECTION_ITEMS.map((item) => item.id))

export const SETTINGS_GENERAL_CONTROL_ID_LANGUAGE = 'language'
export const SETTINGS_GENERAL_CONTROL_ID_TIME_ZONE = 'time-zone'

export const SETTINGS_GENERAL_CONTROL_IDS = Object.freeze([
  SETTINGS_GENERAL_CONTROL_ID_LANGUAGE,
  SETTINGS_GENERAL_CONTROL_ID_TIME_ZONE,
])
