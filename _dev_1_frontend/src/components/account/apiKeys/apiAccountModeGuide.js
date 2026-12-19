const guideRows = {
  binance: [
    ['account_mode', 'required'],
    ['position_mode', 'required'],
    ['asset_mode', 'supported'],
  ],
  okx: [
    ['account_mode', 'supported'],
    ['position_mode', 'required'],
  ],
  bybit: [
    ['margin_mode', 'supported'],
    ['opening_mode', 'required'],
  ],
  bitget: [
    ['account_mode', 'required'],
    ['position_mode', 'required'],
  ],
  gate: [
    ['account_mode', 'supported'],
    ['opening_mode', 'required'],
  ],
  hyperliquid: [
    ['account_mode', 'required'],
    ['position_mode', 'fixed'],
  ],
}

const liveAdditionCounts = new Map()

export const getApiAccountModeGuideRows = (exchangeId) =>
  Object.hasOwn(guideRows, exchangeId) ? guideRows[exchangeId] : null

export const recordModeGuideLiveAddition = (exchangeId) => {
  const storageKey = `api_accounts_live_addition_count_${exchangeId}`
  let nextCount = (liveAdditionCounts.get(exchangeId) ?? 0) + 1
  try {
    const storedCount = Number(localStorage.getItem(storageKey))
    if (Number.isSafeInteger(storedCount) && storedCount >= nextCount) nextCount = storedCount + 1
    localStorage.setItem(storageKey, String(nextCount))
  } catch {
    // 浏览器禁用本地存储时，保留当前页面的计数。
  }
  liveAdditionCounts.set(exchangeId, nextCount)
  return nextCount
}
