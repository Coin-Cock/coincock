export const UTILITY_TOOLS_STORAGE_KEY = 'trade_active_utility_tool'
export const UTILITY_TOOL_ID_BULK_PARAMETERS = 'futures-bulk-parameters'
export const UTILITY_TOOL_ID_STABLECOIN_YIELD = 'stablecoin-yield-calculator'
export const UTILITY_TOOL_ID_PM_TOKEN_PARSER = 'pm-token-parser'
export const DEFAULT_UTILITY_TOOL_ID = UTILITY_TOOL_ID_BULK_PARAMETERS

export const UTILITY_TOOL_ITEMS = Object.freeze([
  {
    id: UTILITY_TOOL_ID_BULK_PARAMETERS,
    titleKey: 'ui.app.text.utility_bulk_title',
    descriptionKey: 'ui.app.text.utility_bulk_description',
  },
  {
    id: UTILITY_TOOL_ID_STABLECOIN_YIELD,
    titleKey: 'ui.app.text.utility_tool_stablecoin_yield_title',
    descriptionKey: 'ui.app.text.utility_tool_stablecoin_yield_description',
  },
  {
    id: UTILITY_TOOL_ID_PM_TOKEN_PARSER,
    titleKey: 'ui.app.text.utility_tool_pm_token_parser_title',
    descriptionKey: 'ui.app.text.utility_tool_pm_token_parser_description',
  },
])

export const UTILITY_TOOL_IDS = Object.freeze(UTILITY_TOOL_ITEMS.map((item) => item.id))
