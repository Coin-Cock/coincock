import { tGlobal } from '@/i18n'

export function formatKolPrice(price, market) {
  if (market !== 'PM') return price
  const [units, fraction = ''] = price.split('.')
  const cents = Number(units) * 100 + Number(fraction.padEnd(2, '0').slice(0, 2))
  const remainder = fraction.slice(2).replace(/0+$/, '')
  return tGlobal('ui.app.text.pm_shared_pm_format_cents_001', { p0: remainder ? `${cents}.${remainder}` : cents })
}

export function benefitsFromRise(row) {
  return row.market === 'FUTURES' ? (row.action === 'OPEN') === (row.side === 'LONG') : row.action === 'BUY'
}

export function compareKolPrices(row, latestPrice) {
  if (row.price == null || latestPrice == null) return null
  const [originalWhole, originalDecimals = ''] = row.price.split('.')
  const [currentWhole, currentDecimals = ''] = latestPrice.split('.')
  const scale = Math.max(originalDecimals.length, currentDecimals.length)
  const original = BigInt(originalWhole + originalDecimals.padEnd(scale, '0'))
  const current = BigInt(currentWhole + currentDecimals.padEnd(scale, '0'))
  const difference = current - original
  if (!difference) return null

  const rising = difference > 0n
  const percent = original > 0n ? Math.abs(Number(difference) / Number(original) * 100) : null
  return { good: rising === benefitsFromRise(row), rising, percent }
}
