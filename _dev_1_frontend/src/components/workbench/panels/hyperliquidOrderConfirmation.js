import { tGlobal } from '@/i18n'
import { onBeforeUnmount, onDeactivated } from 'vue'
import { buildPositionCacheKey, parsePositionCacheKey } from '@/composables/market/positionCacheKeys'
import { usePositionRuntimeStore } from '@/composables/market/usePositionRuntimeStore'

const EXCHANGE = 'hyperliquid'
const MARKET = 'FUTURES'
const normalize = (value) => String(value || '').trim().toUpperCase()

const getOpeningSides = (params) => {
  if (normalize(params.action) !== 'OPEN') return []
  const side = normalize(params.side || params.direction)
  if (side === 'LONG' || side === 'BUY') return ['LONG']
  if (side === 'SHORT' || side === 'SELL') return ['SHORT']
  return []
}

export const useHyperliquidOrderConfirmation = () => {
  const runtime = usePositionRuntimeStore()
  let generation = 0
  const invalidate = () => { generation += 1 }
  onBeforeUnmount(invalidate)
  onDeactivated(invalidate)

  return (options) => {
    const currentGeneration = generation
    return confirmHyperliquidOpening({
      ...options,
      runtime,
      isCurrent: () => currentGeneration === generation && options.isCurrent(),
    })
  }
}

const confirmHyperliquidOpening = async ({
  selectedAccount,
  params,
  openingSides = getOpeningSides(params),
  isCurrent,
  runtime,
}) => {
  if (!String(selectedAccount || '').startsWith(`${EXCHANGE}/`)) return true
  if (normalize(params.marketType || params.market_type) !== MARKET) return true
  if (!openingSides.length) return true

  const [symbol, pairQuote] = String(params.symbol || '').split('/')
  const quote = params.quoteCurrency || params.quote_currency || pairQuote
  const dex = params.hyperliquidDexType || params.hyperliquid_dex_type
  const key = buildPositionCacheKey(EXCHANGE, MARKET, symbol, quote, dex)
  if (!key) return true

  await runtime.loadRuntimeSummary({ silent: true })
  if (!isCurrent()) return false

  const bucket = runtime.findBucketRuntimeSnapshot(selectedAccount, MARKET)
  if (!bucket?.client_connected || !Array.isArray(bucket.positions)) return true
  const position = bucket.positions.find((row) => row.position_key === key)
  if (!position) return true

  const direction = openingSides.includes('LONG') && Number(position.short) > 0
    ? 'short'
    : openingSides.includes('SHORT') && Number(position.long) > 0
      ? 'long'
      : ''
  if (!direction) return true

  const pair = parsePositionCacheKey(key)
  const dexPrefix = pair.hyperliquidDexType ? `${pair.hyperliquidDexType}:` : ''
  return window.confirm(
    tGlobal('ui.hyperliquid_order_confirmation.opposite_position', {
      pair: `${dexPrefix}${pair.symbol}-${pair.quoteCurrency}`,
      direction: tGlobal(`ui.hyperliquid_order_confirmation.${direction}`),
    }),
  )
}
