import { DEFAULT_ALERT_AUDIO_FILE } from '@/constants/app/alertAudioFiles'
import { selectDefault as field } from '@/components/shared/selectDefaultOptions'
import { SOCIAL_MEDIA_PLATFORM_DISPLAY_NAME_TELEGRAM, SOCIAL_MEDIA_PLATFORM_DISPLAY_NAME_TWITTER } from '@/constants/socialMediaPlatformDisplayNames'
import { tGlobal } from '@/i18n'
import { createAlertAudioOptions, createAlertExpiryOptions, createAlertModeOptionsBase } from './alertOptions'

const label = key => `strategy.strategy_alert.${key}`
const volumeTimeframes = ['1m', '3m', '5m', '15m', '30m', '1h', '2h', '4h', '6h', '12h', '1d']
const modeContext = mode => () => createAlertModeOptionsBase().find(option => option.value === mode).label
const alertModes = [
  'SINGLE', 'PM_PRICE', 'AVERAGE', 'RELATIVE_STRENGTH', 'VOLATILITY_SINGLE',
  'VOLATILITY_FORMULA', 'PM_VOLATILITY', 'POSITION_QUANTITY', 'PROCESS_STATE', 'TIMER',
  'SCHEDULED_TIME', 'VOLUME', 'VOLUME_VOLATILITY_SINGLE', 'FUNDING', 'RSI', 'WEBHOOK',
  'SOCIAL_MEDIA', 'COMPOSITE_ARITHMETIC', 'COMPOSITE_LOGIC',
]

export const alertSelectDefaults = [
  field('alert_mode_default', label('text.monitoring_object'), 'SINGLE', createAlertModeOptionsBase),
  field('alert_average_evaluation_mode', label('text.average_evaluation_mode_label'), 'EACH_SAMPLE', [
    ['EACH_SAMPLE', label('text.average_each_sample')], ['AT_END', label('text.average_at_end')],
  ], modeContext('AVERAGE')),
  field('alert_relative_strength_comparison_mode_default', label('relative_strength.comparison_mode'), 'CONTINUOUS', [
    ['CONTINUOUS', label('relative_strength.continuous')], ['CUMULATIVE', label('relative_strength.cumulative')],
  ], modeContext('RELATIVE_STRENGTH')),
  field('alert_volatility_direction', 'ui.trading_panel_select_defaults.volatility_direction', 'DOWN', [
    ['UP', label('label.only_rise')], ['DOWN', label('label.only_fell')], ['ANY', label('label.any_direction')],
  ]),
  field('alert_social_media_platform_default', label('text.social_media_platform'), 'TWITTER', () => [
    { value: 'DISCORD', label: tGlobal(label('text.social_media_platform_discord')) },
    { value: 'TWITTER', label: SOCIAL_MEDIA_PLATFORM_DISPLAY_NAME_TWITTER },
    { value: 'TELEGRAM', label: SOCIAL_MEDIA_PLATFORM_DISPLAY_NAME_TELEGRAM },
  ]),
  field('alert_rsi_tf', label('text.rsi_level'), '15m', ['1m', '5m', '15m', '1h', '4h', '12h', '1d'], modeContext('RSI')),
  ...[['VOLUME', 'alert_volume_tf'], ['VOLUME_VOLATILITY_SINGLE', 'alert_volume_volatility_tf']].map(([mode, key]) =>
    field(key, label('text.kline_level'), '15m', volumeTimeframes, modeContext(mode))),
  ...alertModes.flatMap(mode => {
    const context = modeContext(mode)
    const suffix = mode.toLowerCase()
    return [
      ...(!['RELATIVE_STRENGTH', 'PROCESS_STATE'].includes(mode) ? [
        field(`alert_default_audio_${suffix}`, label('text.alert_audio'), DEFAULT_ALERT_AUDIO_FILE, createAlertAudioOptions, context),
      ] : []),
      ...(!['AVERAGE', 'SCHEDULED_TIME'].includes(mode) ? [
        field(`alert_default_expiry_${suffix}`, label('text.expiry_label'), 'FOREVER',
          () => createAlertExpiryOptions().filter(option => option.value !== 'CUSTOM'), context),
      ] : []),
    ]
  }),
]
