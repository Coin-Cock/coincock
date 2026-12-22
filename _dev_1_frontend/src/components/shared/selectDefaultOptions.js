import { tGlobal } from '@/i18n'

export function selectDefault(key, title, initial, choices, context) {
  const options = typeof choices === 'function' ? choices : () => choices.map(choice => {
    if (typeof choice === 'string') return { value: choice, label: choice }
    const [value, labelKey] = choice
    return { value, label: tGlobal(labelKey) }
  })
  return { key, title, initial, options, context }
}

export const orderTimeframes = [
  '1m', '5m', '15m', '1h', '4h', '12h', '1d', '1w',
]

export const premiumModeOptions = [
  ['SMART', 'ui.app.text.settings_fee_rate_mode_smart'],
  ['MANUAL', 'ui.app.text.settings_fee_rate_mode_manual'],
]
