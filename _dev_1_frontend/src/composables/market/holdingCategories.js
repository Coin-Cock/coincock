const FIAT_SYMBOLS = ['USD', 'EUR', 'BRL', 'TRY', 'AED', 'PLN', 'ARS', 'AUD', 'COP', 'GBP', 'IDR', 'KZT', 'MXN', 'SGD', 'UAH', 'ZAR', 'JPY']

export const STABLECOIN_VALUE_SCOPE_SYMBOLS = Object.freeze({
  usdc: new Set(['USDC', ...FIAT_SYMBOLS]),
  usdc_usdt: new Set(['USDC', 'USDT', ...FIAT_SYMBOLS]),
  mainstream_stablecoins: new Set([
    'USDC', 'USDT', 'BFUSD', 'DAI', 'USDS', 'USD1', 'USDE', 'PYUSD', 'USDG', 'RLUSD',
    'USDD', 'U', 'TUSD', 'FDUSD', 'USAT', 'USDH', 'GHO', ...FIAT_SYMBOLS,
  ]),
})

export function isHoldingValueUnit(symbol, scope) {
  return (STABLECOIN_VALUE_SCOPE_SYMBOLS[scope] || STABLECOIN_VALUE_SCOPE_SYMBOLS.usdc)
    .has(String(symbol || '').trim().toUpperCase())
}

export function holdingCategory({ isOpenOrder, isPrediction, isBalance, isEarn, isLocked, isSpot, isStable, direction }) {
  if (isOpenOrder) return 'OO'
  if (isPrediction) return isBalance || isSpot ? 'S0' : direction === 'NO' ? 'NO' : 'YES'
  if (isBalance) return isStable ? 'D0' : 'D1'
  if (isEarn) return isStable ? (isLocked ? 'FD' : 'DD') : 'S1'
  if (isSpot) return isStable ? 'S0' : 'S1'
  return direction === 'SHORT' ? 'SHORT' : 'LONG'
}

export const HOLDING_CATEGORY_ORDER = Object.freeze({
  OO: 0, LONG: 1, SHORT: 1, YES: 2, NO: 2, D1: 3, D0: 4, S1: 5, S0: 6, DD: 7, FD: 8,
})

export const holdingCategoryClass = (category) => `holding-category-${category.toLowerCase()}`
