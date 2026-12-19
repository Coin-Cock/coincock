import { tGlobal } from '@/i18n'
import { ALERT_AUDIO_FILES } from '@/constants/app/alertAudioFiles'

export const PM_ALERT_MODE_VALUES = new Set(['PM_PRICE', 'PM_VOLATILITY'])

export const ALERT_VOLATILITY_MODES = new Set([
  'VOLATILITY_SINGLE',
  'VOLUME_VOLATILITY_SINGLE',
  'VOLATILITY_FORMULA',
  'PM_VOLATILITY',
])

export const ALERT_TERMINAL_STATUSES = new Set(['COMPLETED', 'FAILED', 'CANCELLED', 'PARTIAL'])
export const ALERT_COMPOSITE_MODES = new Set(['COMPOSITE_ARITHMETIC', 'COMPOSITE_LOGIC'])

export const ALERT_COMPOSITE_ARITHMETIC_UNSUPPORTED_SOURCE_MODES = new Set([
  'WEBHOOK',
  'PROCESS_STATE',
  'RELATIVE_STRENGTH',
  'VOLUME_VOLATILITY_SINGLE',
  'VOLATILITY_SINGLE',
  'VOLATILITY_FORMULA',
  'PM_VOLATILITY',
  'SCHEDULED_TIME',
  'COMPOSITE_ARITHMETIC',
  'COMPOSITE_LOGIC',
])

export const ALERT_TRIGGER_COUNT_SINGLE_ONLY_MODES = new Set([
  'COMPOSITE_ARITHMETIC',
  'COMPOSITE_LOGIC',
])

export const ALERT_SCHEDULED_TIME_MODES = Object.freeze({
  ONCE: 'ONCE',
  DAILY_TIME: 'DAILY_TIME',
  HOURLY_MINUTE: 'HOURLY_MINUTE',
  MONTHLY_DAY_TIME: 'MONTHLY_DAY_TIME',
  YEARLY_DATE_TIME: 'YEARLY_DATE_TIME',
  INVALID: 'INVALID',
})

export const ALERT_MARKET_TYPE_SELECTABLE_MODES = new Set([
  'SINGLE', 'AVERAGE',
  'RELATIVE_STRENGTH',
  'RSI',
  'VOLUME',
  'VOLUME_VOLATILITY_SINGLE',
  'VOLATILITY_SINGLE',
  'VOLATILITY_FORMULA',
])

export const ALERT_MARKET_TYPE_FUTURES_ONLY_MODES = new Set(['FUNDING'])

export const ALERT_MARKET_TYPE_HIDDEN_MODES = new Set([
  'WEBHOOK',
  'PROCESS_STATE',
  'TIMER',
  'SCHEDULED_TIME',
  'COMPOSITE_ARITHMETIC',
  'COMPOSITE_LOGIC',
  'SOCIAL_MEDIA',
])

export const ALERT_MARKET_TYPE_VALUES = new Set(['FUTURES', 'SPOT'])

export const ALERT_PRICE_TYPE_OPTIONS_MAP = Object.freeze({
  'binance|SPOT': ['LAST', 'BEST_BID', 'BEST_ASK'],
  'binance|FUTURES': ['LAST', 'MARK', 'INDEX', 'BEST_BID', 'BEST_ASK'],
  'okx|SPOT': ['LAST', 'INDEX', 'BEST_BID', 'BEST_ASK'],
  'okx|FUTURES': ['LAST', 'MARK', 'INDEX', 'BEST_BID', 'BEST_ASK'],
  'bybit|SPOT': ['LAST', 'BEST_BID', 'BEST_ASK'],
  'bybit|FUTURES': ['LAST', 'MARK', 'INDEX', 'BEST_BID', 'BEST_ASK'],
  'bitget|SPOT': ['LAST', 'BEST_BID', 'BEST_ASK'],
  'bitget|FUTURES': ['LAST', 'MARK', 'INDEX', 'BEST_BID', 'BEST_ASK'],
  'gateio|SPOT': ['LAST', 'BEST_BID', 'BEST_ASK'],
  'gateio|FUTURES': ['LAST', 'MARK', 'INDEX', 'BEST_BID', 'BEST_ASK'],
  'hyperliquid|SPOT': ['LAST', 'MARK', 'MID', 'BEST_BID', 'BEST_ASK'],
  'hyperliquid|FUTURES': ['LAST', 'MARK', 'MID', 'ORACLE', 'BEST_BID', 'BEST_ASK'],
})

export const ALERT_VOLUME_UNIT_OPTIONS_MAP = Object.freeze({
  'binance|SPOT': ['BASE', 'QUOTE'],
  'binance|FUTURES': ['BASE', 'QUOTE'],
  'okx|SPOT': ['BASE', 'QUOTE'],
  'okx|FUTURES': ['BASE', 'QUOTE'],
  'bybit|SPOT': ['BASE', 'QUOTE'],
  'bybit|FUTURES': ['BASE', 'QUOTE'],
  'bitget|SPOT': ['BASE', 'QUOTE'],
  'bitget|FUTURES': ['BASE', 'QUOTE'],
  'gateio|SPOT': ['BASE', 'QUOTE'],
  'gateio|FUTURES': ['QUOTE', 'CONTRACT'],
  'hyperliquid|SPOT': ['BASE', 'QUOTE'],
  'hyperliquid|FUTURES': ['BASE', 'QUOTE'],
})

export const ALERT_VOLUME_UNIT_LOCKED_MAP = Object.freeze({
  'hyperliquid|SPOT': 'BASE',
  'hyperliquid|FUTURES': 'BASE',
})

export const ALERT_VOLUME_UNIT_LABEL_KEY_MAP = Object.freeze({
  BASE: 'strategy.strategy_alert.label.volume_unit_coin',
  QUOTE: 'strategy.strategy_alert.label.volume_unit_u',
  CONTRACT: 'strategy.strategy_alert.label.volume_unit_contract',
})

export const ALERT_PM_PRICE_SCALE = 100

export const BITGET_SPOT_ALERT_VOLUME_TIMEFRAME_VALUES = new Set([
  '1m',
  '3m',
  '5m',
  '15m',
  '30m',
  '1h',
  '4h',
  '6h',
  '12h',
  '1d',
])

export const BITGET_FUTURES_ALERT_VOLUME_TIMEFRAME_VALUES = new Set([
  '1m',
  '3m',
  '5m',
  '15m',
  '30m',
  '1h',
  '2h',
  '4h',
  '6h',
  '12h',
  '1d',
])

export const createAlertAudioOptions = () => [
  { label: tGlobal('strategy.strategy_alert.label.single_tone'), value: ALERT_AUDIO_FILES.MONO },
  {
    label: tGlobal('strategy.strategy_alert.label.text_3_tone_mix'),
    value: ALERT_AUDIO_FILES.THREE_TONE_MIX,
  },
  { label: tGlobal('strategy.strategy_alert.label.alarm_clock'), value: ALERT_AUDIO_FILES.ALARM },
  { label: tGlobal('strategy.strategy_alert.label.beep'), value: ALERT_AUDIO_FILES.BEEP },
  { label: tGlobal('strategy.strategy_alert.label.call'), value: ALERT_AUDIO_FILES.CALL },
  { label: tGlobal('strategy.strategy_alert.label.brisk'), value: ALERT_AUDIO_FILES.LIGHT },
  { label: tGlobal('strategy.strategy_alert.label.fault'), value: ALERT_AUDIO_FILES.FAULT },
  { label: tGlobal('strategy.strategy_alert.label.hand_bell'), value: ALERT_AUDIO_FILES.HANDBELL },
]

export const createAlertExpiryOptions = () => [
  { value: 'FOREVER', label: tGlobal('strategy.strategy_alert.label.indefinitely') },
  { value: '1D', label: tGlobal('strategy.strategy_alert.label.text_1_day') },
  { value: '1W', label: tGlobal('strategy.strategy_alert.label.text_1_week') },
  { value: '1M', label: tGlobal('strategy.strategy_alert.label.january') },
  { value: 'CUSTOM', label: tGlobal('strategy.strategy_alert.label.custom_expiry') },
]

export const createAlertModeOptionsBase = () => [
  { value: 'SINGLE', label: tGlobal('strategy.strategy_alert.label.price_single_currency') },
  { value: 'PM_PRICE', label: tGlobal('strategy.strategy_alert.label.prediction_market_price') },
  { value: 'AVERAGE', label: tGlobal('strategy.strategy_alert.label.average_price_window') },
  { value: 'RELATIVE_STRENGTH', label: tGlobal('strategy.strategy_alert.relative_strength.name') },
  {
    value: 'VOLATILITY_SINGLE',
    label: tGlobal('strategy.strategy_alert.label.dramatic_price_change_single_coin'),
  },
  {
    value: 'VOLATILITY_FORMULA',
    label: tGlobal('strategy.strategy_alert.label.drastic_price_changes_multi_coin_formula'),
  },
  {
    value: 'PM_VOLATILITY',
    label: tGlobal('strategy.strategy_alert.label.prediction_market_price_volatility'),
  },
  {
    value: 'POSITION_QUANTITY',
    label: tGlobal('strategy.strategy_alert.position_quantity.name'),
  },
  {
    value: 'PROCESS_STATE',
    label: tGlobal('strategy.strategy_alert.process_state.name'),
  },
  { value: 'TIMER', label: tGlobal('strategy.strategy_alert.label.countdown') },
  { value: 'SCHEDULED_TIME', label: tGlobal('strategy.strategy_alert.label.specific_time') },
  { value: 'VOLUME', label: tGlobal('strategy.strategy_alert.label.volume_single_currency') },
  {
    value: 'VOLUME_VOLATILITY_SINGLE',
    label: tGlobal('strategy.strategy_alert.label.dramatic_volume_change_single_coin'),
  },
  {
    value: 'FUNDING',
    label: tGlobal('strategy.strategy_alert.label.funding_rate_single_currency'),
  },
  { value: 'RSI', label: tGlobal('strategy.strategy_alert.label.rsi_single_currency') },
  { value: 'WEBHOOK', label: tGlobal('strategy.strategy_alert.webhook.name') },
  {
    value: 'SOCIAL_MEDIA',
    label: tGlobal('strategy.strategy_alert.label.social_media_monitor'),
  },
  {
    value: 'COMPOSITE_ARITHMETIC',
    label: tGlobal('strategy.strategy_alert.label.composite_formula_arithmetic'),
  },
  {
    value: 'COMPOSITE_LOGIC',
    label: tGlobal('strategy.strategy_alert.label.composite_formula_logic'),
  },
]

export const getAlertModeValues = () => new Set(createAlertModeOptionsBase().map((item) => item.value))
