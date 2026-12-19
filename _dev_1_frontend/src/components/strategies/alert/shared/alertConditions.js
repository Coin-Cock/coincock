import { tGlobal } from '@/i18n'

const crossingKeys = {
  CROSS: 'cross',
  CROSS_UP: 'cross_up',
  CROSS_DOWN: 'cross_down',
}

export const ALERT_CROSS_CONDITIONS = Object.keys(crossingKeys)
export const ALERT_QUANTITY_CONDITIONS = ['>', '<', ...ALERT_CROSS_CONDITIONS]

export const getAlertCrossingText = (condition) => {
  if (!Object.hasOwn(crossingKeys, condition)) return ''
  return tGlobal(`strategy.strategy_alert.text.${crossingKeys[condition]}`)
}
