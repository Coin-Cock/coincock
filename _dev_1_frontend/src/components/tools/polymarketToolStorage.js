export const PM_YIELD_ALLOCATION_AMOUNT_STORAGE_KEY = 'utility_tool_pm_yield_allocation_amount'
export const PM_YIELD_IDENTIFIER_INPUT_STORAGE_KEY = 'utility_tool_pm_yield_identifier_input'
export const PM_TOKEN_PARSER_INPUT_STORAGE_KEY = 'utility_tool_pm_token_parser_input'
export const PM_TOKEN_PARSER_HL_INPUT_STORAGE_KEY = 'utility_tool_pm_token_parser_hl_input'
export const PM_TOKEN_PARSER_MODE_STORAGE_KEY = 'utility_tool_pm_token_parser_mode'

const normalizeStoredToolInputValue = (value) => String(value ?? '').trim()

export const readStoredToolInputValue = (storageKey) => {
  if (typeof localStorage === 'undefined') return ''

  try {
    return normalizeStoredToolInputValue(localStorage.getItem(storageKey) || '')
  } catch {
    return ''
  }
}

export const persistStoredToolInputValue = (storageKey, value) => {
  if (typeof localStorage === 'undefined') return

  const normalizedValue = normalizeStoredToolInputValue(value)

  try {
    if (normalizedValue) {
      localStorage.setItem(storageKey, normalizedValue)
      return
    }

    localStorage.removeItem(storageKey)
  } catch {
    return
  }
}
