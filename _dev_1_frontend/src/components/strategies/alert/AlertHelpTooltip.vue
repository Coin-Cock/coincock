<script setup>
import InfoIcon from '@/components/shared/InfoIcon.vue'
</script>

<template>
  <div class="abs-help-container">
    <InfoIcon
      :title="$t('strategy.strategy_alert.tooltip.alert_description')"
      align="right"
      width="400px"
    >
      <div class="tt-desc">
        <b>{{ $t('strategy.strategy_alert.text.core_logic') }}</b
        >{{
          $t(
            'strategy.strategy_alert.text.purpose_surveillance_sentry_monitor_specified_conditions_send_notifications_met',
          )
        }}<b>{{ $t('strategy.strategy_alert.text.signal_source') }}</b
        >{{ $t('strategy.strategy_alert.text.drive_signal_order_cpm_combined_opening_closing') }}
      </div>

      <div class="tt-divider-small"></div>

      <div class="tt-item">
        <b>{{ $t('strategy.strategy_alert.text.complete_solution_monitoring_mode') }}</b>
        <br />• <b>{{ $t('strategy.strategy_alert.label.price_single_currency') }}</b
        >{{ $t('strategy.strategy_alert.text.exchange_rate_price') }} /
        {{ $t('strategy.strategy_alert.text.price_type') }}
        <br />• <b>{{ $t('strategy.strategy_alert.label.average_price_window') }}</b>
        {{ $t('strategy.strategy_alert.text.average_help') }} <br />•
        <b>{{ $t('strategy.strategy_alert.text.market_data') }}</b
        >{{
          $t(
            'strategy.strategy_alert.text.funding_rate_fr_rsi_technical_indicator_calculated_pulling_k_line_data_exchange',
          )
        }}
        <br />• <b>{{ $t('strategy.strategy_alert.text.countdown') }}</b
        >{{
          $t(
            'strategy.strategy_alert.text.purely_time_driven_not_rely_market_conditions_triggered_cyclically_fixed_time_intervals',
          )
        }}<br />• <b>{{ $t('strategy.strategy_alert.text.price_changes') }}</b
        >{{
          $t(
            'strategy.strategy_alert.text.monitor_increase_decrease_such_2_specified_period_time_such_60s_using_sliding_window_algorithm',
          )
        }}
        <br />• <b>{{ $t('strategy.strategy_alert.position_quantity.name') }}</b>
        {{ $t('strategy.strategy_alert.position_quantity.help') }}
      </div>

      <div class="tt-divider-small"></div>
      <div class="tt-item">
        <b>{{ $t('strategy.strategy_alert.tooltip.position_value_calculation_title') }}</b>
        <br /><span style="white-space: pre-line">{{ $t('strategy.strategy_alert.tooltip.position_value_calculation') }}</span>
      </div>

      <div class="tt-divider-small"></div>

      <div class="tt-item">
        <b>{{ $t('strategy.strategy_alert.text.mechanism_analysis_countdown_vs_triggered_cooldown') }}</b>
        <br />{{ $t('strategy.strategy_alert.text.logic_works_modes_but_confusing_countdown_mode') }}
        <br />• <b>{{ $t('strategy.strategy_alert.text.countdown_slash_conditions') }}</b
        >{{ $t('strategy.strategy_alert.text.determined_when')
        }}<b>{{ $t('strategy.strategy_alert.text.think') }}</b
        >{{ $t('strategy.strategy_alert.text.trigger') }} <br />•
        <b>{{ $t('strategy.strategy_alert.text.trigger_cooldown') }}</b
        >{{ $t('strategy.strategy_alert.text.determined_after_triggering')
        }}<b>{{ $t('strategy.strategy_alert.text.forced_rest') }}</b
        >{{ $t('strategy.strategy_alert.text.how_long') }}
      </div>

      <div
        class="tt-item"
        style="
          background: var(--tooltip-muted-bg);
          border: 1px solid var(--tooltip-muted-border);
          padding: 6px;
          border-radius: 4px;
          margin-top: 4px;
        "
      >
        <b>{{ $t('strategy.strategy_alert.text.example_skip_during_cooldown') }}</b>
        {{ $t('strategy.strategy_alert.text.set_up') }}
        <b>{{ $t('strategy.strategy_alert.text.countdown_3_seconds') }}</b
        >，<b>{{ $t('strategy.strategy_alert.text.cooldown_5_seconds') }}</b
        >。 <br />1. <b>{{ $t('strategy.strategy_alert.text.t_0_seconds') }}</b
        >{{ $t('strategy.strategy_alert.text.first_time_triggered_enter_5_second_forced_cooldown') }}
        <br />2. <b>{{ $t('strategy.strategy_alert.text.t_3_seconds') }}</b
        >{{
          $t(
            'strategy.strategy_alert.text.although_countdown_returned_zero_i_want_trigger_cooldown_not_ended',
          )
        }}<b>{{ $t('strategy.strategy_alert.text.forced_to_skip') }}</b
        >。 <br />3. <b>{{ $t('strategy.strategy_alert.text.t_5_seconds') }}</b
        >{{ $t('strategy.strategy_alert.text.cooldown_finished_wait_next_round') }}
        <br />4. <b>{{ $t('strategy.strategy_alert.text.t_6_seconds') }}</b
        >{{ $t('strategy.strategy_alert.text.next_round_triggers_second_time') }}
        <br /><b>{{ $t('strategy.strategy_alert.text.conclusion') }}</b
        >{{ $t('strategy.strategy_alert.text.cooldown_skip_conclusion') }}
      </div>

      <div class="tt-item">
        <span style="color: var(--accent-gold)">{{
          $t('strategy.strategy_alert.text.recommendation')
        }}</span
        >{{
          $t(
            'strategy.strategy_alert.text.using_countdown_mode_set_cooling_0_1s_frequency_completely_controlled_countdown',
          )
        }}
      </div>

      <div class="tt-divider-small"></div>
      <div class="tt-item">
        <b>{{ $t('strategy.strategy_alert.text.terminal_status_title') }}</b>
        <br />{{ $t('strategy.strategy_alert.text.terminal_status_intro') }}
        <br /><b>{{ $t('strategy.strategy_alert.text.terminal_status_once_unlimited_label') }}</b>
        <br />{{ $t('strategy.strategy_alert.text.terminal_status_once_unlimited') }}
        <br /><b>{{ $t('strategy.strategy_alert.text.terminal_status_custom_label') }}</b>
        <br />{{ $t('strategy.strategy_alert.text.terminal_status_custom') }}
      </div>
    </InfoIcon>
  </div>
</template>
