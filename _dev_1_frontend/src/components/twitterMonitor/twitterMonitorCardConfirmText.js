import { tGlobal } from '@/i18n'

export const buildTwitterMonitorCardGenerateConfirmText = () => [
  `${tGlobal('ui.app.text.twitter_monitor_card_generate_confirm_intro_before_rest')}username${tGlobal('ui.app.text.twitter_monitor_card_generate_confirm_intro_between_rest')}REST API${tGlobal('ui.app.text.twitter_monitor_card_generate_confirm_intro_before_user_id')}username${tGlobal('ui.app.text.twitter_monitor_card_generate_confirm_intro_between_user_id')}user_id${tGlobal('ui.app.text.twitter_monitor_card_generate_confirm_intro_after_user_id')}`,
  '',
  tGlobal('ui.app.text.twitter_monitor_card_generate_confirm_cost'),
  '',
  tGlobal('ui.app.text.twitter_monitor_card_generate_confirm_question'),
].join('\n')
