export const ASSETS_OVERVIEW_STORAGE_KEY = 'trade_active_assets_overview_section'

export const ASSETS_OVERVIEW_SECTION_ID_FUND_TRANSFER = 'fund-transfer-redeem'
export const ASSETS_OVERVIEW_SECTION_ID_POSITION_STATS = 'position-statistics'
export const ASSETS_OVERVIEW_SECTION_ID_PROFIT_LOSS = 'profit-loss-statistics'
export const DEFAULT_ASSETS_OVERVIEW_SECTION_ID = ASSETS_OVERVIEW_SECTION_ID_POSITION_STATS

export const ASSETS_OVERVIEW_SECTION_ITEMS = Object.freeze([
  {
    id: ASSETS_OVERVIEW_SECTION_ID_POSITION_STATS,
    titleKey: 'ui.app.text.assets_overview_section_position_stats_title',
    descriptionKey: 'ui.app.text.assets_overview_section_position_stats_description',
  },
  {
    id: ASSETS_OVERVIEW_SECTION_ID_PROFIT_LOSS,
    titleKey: 'ui.app.text.assets_overview_section_profit_loss_title',
    descriptionKey: 'ui.app.text.assets_overview_section_profit_loss_description',
  },
  {
    id: ASSETS_OVERVIEW_SECTION_ID_FUND_TRANSFER,
    titleKey: 'ui.app.text.assets_overview_section_fund_transfer_title',
    descriptionKey: 'ui.app.text.assets_overview_section_fund_transfer_description',
  },
])

export const ASSETS_OVERVIEW_SECTION_IDS = Object.freeze(
  ASSETS_OVERVIEW_SECTION_ITEMS.map((item) => item.id),
)
