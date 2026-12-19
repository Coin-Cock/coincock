<script setup>
import { tGlobal } from '@/i18n'
import { isLadderTask, LADDER_FEED_REASON } from '@/components/strategies/ladder/ladderConfig'
import { computed, onMounted, onUnmounted, ref } from 'vue'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import FloatingTooltip from '@/components/shared/FloatingTooltip.vue'
import { isPositionQuantityFeedKey, POSITION_QUANTITY_REST_REASON } from '@/components/strategies/alert/objects/positionQuantity/positionQuantityFeed'
import {
  FEED_MODE_PRECISION,
  FEED_MODE_SAVER,
  FEED_MODE_NONE,
  getDefaultPlanFeedModeMap,
  getDefaultTaskFeedModeMap,
  isNoFeedModeTask,
  setDefaultPlanFeedMode,
  setDefaultTaskFeedMode,
} from '@/utils/feedMode'
import { isGridPrecisionFeedModePlan } from '@/components/plans/cards/gridPrecisionFeedMode'
import { useTradingPanelTabCustomNames } from '@/composables/user/useTradingPanelTabCustomNames'
import { SETTINGS_SAVE_ITEMS_UPDATED_EVENT } from '@/constants/user/settingsSaveTemplates'

const { strategyMenuTabs: strategyTabs, planTabs } = useTradingPanelTabCustomNames()

const strategyFeedModeMap = ref(getDefaultTaskFeedModeMap())
const planFeedModeMap = ref(getDefaultPlanFeedModeMap())

const feedModeOptions = Object.freeze([
  { id: 'saver', value: FEED_MODE_SAVER, labelKey: 'ui.app.text.feed_intent_saver' },
  { id: 'precision', value: FEED_MODE_PRECISION, labelKey: 'ui.app.text.feed_intent_precision' },
])

const ALERT_FEED_PREFERENCE_ITEMS = Object.freeze([
  {
    key: 'alert_price',
    labelKey: 'ui.app.text.settings_feed_preferences_alert_price_label',
    hintText: '',
  },
  {
    key: 'alert_funding',
    labelKey: 'ui.app.text.settings_feed_preferences_alert_funding_label',
    hintText: '',
  },
  {
    key: 'alert_rsi',
    labelKey: 'ui.app.text.settings_feed_preferences_alert_rsi_label',
    hintText: '',
  },
  {
    key: 'alert_volume',
    labelKey: 'ui.app.text.settings_feed_preferences_alert_volume_label',
    hintText: '',
  },
  {
    key: 'alert_volume_volatility_single',
    labelKey: 'ui.app.text.settings_feed_preferences_alert_volume_volatility_single_label',
    hintText: '',
  },
  {
    key: 'alert_volatility_single',
    labelKey: 'ui.app.text.settings_feed_preferences_alert_volatility_single_label',
    hintText: '',
  },
  {
    key: 'alert_volatility_formula',
    labelKey: 'ui.app.text.settings_feed_preferences_alert_volatility_formula_label',
    hintText: '',
  },
  {
    key: 'alert_webhook',
    labelKey: 'strategy.strategy_alert.webhook.feed_preference',
    hintText: '',
  },
  {
    key: 'alert_social_media',
    labelKey: 'ui.app.text.settings_feed_preferences_alert_social_media_label',
    hintText: '',
  },
  {
    key: 'alert_process_state',
    labelKey: 'strategy.strategy_alert.process_state.feed_preference',
    hintText: '',
  },
  { key: 'alert_position_quantity', labelKey: 'strategy.strategy_alert.position_quantity.feed_preference', hintText: '' },
  {
    key: 'alert_relative_strength',
    labelKey: 'strategy.strategy_alert.relative_strength.feed_preference',
    hintText: '',
  },
  {
    key: 'alert_other',
    labelKey: 'ui.app.text.settings_feed_preferences_alert_other_label',
    hintText: '',
  },
  {
    key: 'pm_limit',
    labelKey: 'ui.app.text.settings_feed_preferences_pm_limit_label',
    hintText: 'PMLimit',
  },
  {
    key: 'pm_alert_price',
    labelKey: 'ui.app.text.settings_feed_preferences_pm_alert_price_label',
    hintText: 'PMAlertPrice',
  },
  {
    key: 'pm_alert_volatility',
    labelKey: 'ui.app.text.settings_feed_preferences_pm_alert_volatility_label',
    hintText: 'PMAlertVolatility',
  },
])

const strategyItems = computed(() =>
  strategyTabs.value.flatMap((item) => {
    if (item.key !== 'alert') {
      const noFeedLocked = isNoFeedModeTask(item.key)
      const ladderLocked = isLadderTask(item.key)
      return [
        {
          ...item,
          displayLabel: item.originalLabel || item.displayLabel,
          feedMode: ladderLocked ? FEED_MODE_PRECISION : noFeedLocked ? FEED_MODE_NONE : strategyFeedModeMap.value[item.key] || FEED_MODE_SAVER,
          feedModeLocked: noFeedLocked || ladderLocked,
          feedModeLockTooltipKey: ladderLocked ? LADDER_FEED_REASON : noFeedLocked ? 'ui.app.text.signal_task_no_feed_subscription' : '',
          hintText: item.englishLabel,
        },
      ]
    }

    return ALERT_FEED_PREFERENCE_ITEMS.map((alertItem) => {
      const noFeedLocked = isNoFeedModeTask(alertItem.key)
      const saverLocked = isPositionQuantityFeedKey(alertItem.key)
      return {
        key: alertItem.key,
        displayLabel: tGlobal(alertItem.labelKey),
        englishLabel: '',
        hintText: alertItem.hintKey ? tGlobal(alertItem.hintKey) : '',
        feedMode: saverLocked ? FEED_MODE_SAVER : noFeedLocked
          ? FEED_MODE_NONE
          : strategyFeedModeMap.value[alertItem.key] || FEED_MODE_SAVER,
        feedModeLocked: noFeedLocked || saverLocked,
        feedModeLockTooltipKey: saverLocked ? POSITION_QUANTITY_REST_REASON : noFeedLocked
          ? alertItem.key === 'alert_webhook'
            ? 'strategy.strategy_alert.webhook.no_feed'
            : alertItem.key === 'alert_process_state'
            ? 'strategy.strategy_alert.process_state.no_feed'
            : 'ui.app.text.social_media_alert_no_feed_subscription'
          : '',
      }
    })
  }),
)

const planItems = computed(() =>
  planTabs.value.map((item) => {
    const feedModeLocked = isGridPrecisionFeedModePlan(item.key)
    return {
      ...item,
      displayLabel: item.originalLabel || item.displayLabel,
      itemType: 'PLAN',
      feedMode: feedModeLocked ? FEED_MODE_PRECISION : planFeedModeMap.value[item.key] || FEED_MODE_PRECISION,
      feedModeLocked,
      feedModeLockTooltipKey: feedModeLocked ? 'ui.app.text.grid_strategy_forced_precision_feed_mode' : '',
    }
  }),
)

const allFeedItems = computed(() => [
  ...strategyItems.value.map((item) => ({ ...item, itemType: 'TASK' })),
  ...planItems.value,
])

const feedColumns = computed(() => {
  const items = allFeedItems.value
  const splitIndex = Math.ceil(items.length / 2)
  return [items.slice(0, splitIndex), items.slice(splitIndex)]
})

const syncFeedModeMaps = () => {
  strategyFeedModeMap.value = getDefaultTaskFeedModeMap()
  planFeedModeMap.value = getDefaultPlanFeedModeMap()
}

const handleStrategyFeedModeChange = (key, mode) => {
  if (isPositionQuantityFeedKey(key)) return
  if (isNoFeedModeTask(key)) {
    strategyFeedModeMap.value = {
      ...strategyFeedModeMap.value,
      [key]: FEED_MODE_NONE,
    }
    setDefaultTaskFeedMode(key, FEED_MODE_NONE)
    return
  }
  const normalizedMode = mode === FEED_MODE_PRECISION ? FEED_MODE_PRECISION : FEED_MODE_SAVER
  strategyFeedModeMap.value = {
    ...strategyFeedModeMap.value,
    [key]: normalizedMode,
  }
  setDefaultTaskFeedMode(key, normalizedMode)
}

const handlePlanFeedModeChange = (key, mode) => {
  if (isGridPrecisionFeedModePlan(key)) {
    planFeedModeMap.value = {
      ...planFeedModeMap.value,
      [key]: FEED_MODE_PRECISION,
    }
    setDefaultPlanFeedMode(key, FEED_MODE_PRECISION)
    return
  }

  const normalizedMode = mode === FEED_MODE_SAVER ? FEED_MODE_SAVER : FEED_MODE_PRECISION
  planFeedModeMap.value = {
    ...planFeedModeMap.value,
    [key]: normalizedMode,
  }
  setDefaultPlanFeedMode(key, normalizedMode)
}

const handleFeedModeChange = (item, mode) => {
  if (item?.itemType === 'PLAN') {
    handlePlanFeedModeChange(item.key, mode)
    return
  }
  handleStrategyFeedModeChange(item?.key, mode)
}

onMounted(() => {
  syncFeedModeMaps()
  if (typeof window === 'undefined') return
  window.addEventListener(SETTINGS_SAVE_ITEMS_UPDATED_EVENT, syncFeedModeMaps)
})

onUnmounted(() => {
  if (typeof window === 'undefined') return
  window.removeEventListener(SETTINGS_SAVE_ITEMS_UPDATED_EVENT, syncFeedModeMaps)
})
</script>

<template>
  <div class="settings-feed-preferences">
    <div class="premium-setting-header">
      <div class="premium-setting-title-row">
        <h3 class="premium-setting-title">
          {{ $t('ui.app.text.settings_feed_preferences_title') }}
        </h3>
        <InfoIcon width="420px" align="right">
          <div class="tt-desc premium-setting-tooltip-text">
            {{ $t('ui.app.text.settings_feed_preferences_description') }}
          </div>
        </InfoIcon>
      </div>
    </div>

    <div class="settings-feed-preferences__columns">
      <section
        v-for="(columnItems, columnIndex) in feedColumns"
        :key="`feed-column-${columnIndex}`"
        class="settings-feed-preferences__group"
      >
        <div class="settings-feed-preferences__group-header">
          <h4 class="settings-feed-preferences__group-title">
            {{ $t('ui.app.text.settings_feed_preferences_name_column') }}
          </h4>
          <span class="settings-feed-preferences__column-title">
            {{ $t('ui.app.text.settings_feed_preferences_default_mode_column') }}
          </span>
        </div>

        <div
          v-for="item in columnItems"
          :key="`settings-feed-mode-${item.itemType}-${item.key}`"
          class="settings-feed-preferences__row"
        >
          <div class="settings-feed-preferences__label-wrap">
            <div class="settings-feed-preferences__name-line">
              <span class="settings-feed-preferences__label">
                {{ item.displayLabel }}
              </span>
              <span v-if="item.hintText || item.englishLabel" class="settings-feed-preferences__hint">
                {{ item.hintText || item.englishLabel }}
              </span>
            </div>
          </div>

          <div class="settings-feed-preferences__mode-row">
            <template v-for="option in feedModeOptions" :key="`${item.itemType}-${item.key}-${option.id}`">
              <FloatingTooltip
                placement="top"
                align="center"
                tooltip-class="settings-feed-lock-floating-tooltip"
                :disabled="!item.feedModeLockTooltipKey"
              >
                <input
                  :id="`settings-feed-mode-${item.itemType}-${item.key}-${option.id}`"
                  class="account-radio-input"
                  type="radio"
                  :checked="item.feedMode === option.value"
                  :value="option.value"
                  :disabled="item.feedModeLocked"
                  @change="handleFeedModeChange(item, option.value)"
                />
                <label
                  :for="`settings-feed-mode-${item.itemType}-${item.key}-${option.id}`"
                  class="account-radio-label settings-panel-preferences__chip-label settings-feed-preferences__chip-label"
                  :class="{ 'is-feed-locked': item.feedModeLocked }"
                >
                  <span>{{ $t(option.labelKey) }}</span>
                </label>
                <template #content>
                  <span class="tt-desc">{{ $t(item.feedModeLockTooltipKey) }}</span>
                </template>
              </FloatingTooltip>
            </template>
          </div>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
:global(body .floating-tooltip.settings-feed-lock-floating-tooltip) {
  min-width: 180px;
  max-width: min(260px, calc(100vw - 16px));
  padding: 10px 12px;
  font-size: 12px;
  line-height: 1.45;
  white-space: nowrap;
}

.settings-feed-preferences {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.settings-feed-preferences__columns {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
}

.settings-feed-preferences__group {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px;
  border: 1px solid color-mix(in srgb, var(--border-color) 82%, transparent);
  border-radius: 12px;
  background: color-mix(in srgb, var(--bg-card) 94%, black 6%);
}

.settings-feed-preferences__group-header {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  gap: 12px;
  padding-bottom: 8px;
  border-bottom: 1px solid color-mix(in srgb, var(--border-color) 78%, transparent);
}

.settings-feed-preferences__group-title {
  margin: 0;
  min-width: 0;
  font-size: 12px;
  font-weight: 700;
  color: color-mix(in srgb, var(--text-primary) 88%, var(--text-secondary));
  letter-spacing: 0.02em;
}

.settings-feed-preferences__column-title {
  font-size: 12px;
  font-weight: 700;
  color: color-mix(in srgb, var(--text-primary) 88%, var(--text-secondary));
  white-space: nowrap;
}

.settings-feed-preferences__row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  gap: 12px;
}

.settings-feed-preferences__label-wrap {
  min-width: 0;
  display: flex;
  align-items: center;
}

.settings-feed-preferences__name-line {
  min-width: 0;
  display: flex;
  align-items: baseline;
  flex-wrap: nowrap;
  gap: 8px;
  width: 100%;
}

.settings-feed-preferences__label {
  flex: 0 1 auto;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 13px;
  color: var(--text-primary);
}

.settings-feed-preferences__hint {
  flex: 1 1 auto;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  font-size: 11px;
  color: color-mix(in srgb, var(--text-tertiary) 88%, transparent);
  line-height: 1.2;
  white-space: nowrap;
}

.settings-feed-preferences__mode-row {
  display: inline-flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 8px;
}

.settings-feed-preferences__chip-label {
  position: relative;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.settings-feed-preferences__chip-label.is-feed-locked {
  cursor: not-allowed;
}

@media (max-width: 1100px) {
  .settings-feed-preferences__columns {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 720px) {
  .settings-feed-preferences__row {
    grid-template-columns: 1fr;
    gap: 8px;
  }

  .settings-feed-preferences__mode-row {
    justify-content: flex-start;
  }

  .settings-feed-preferences__column-title {
    display: none;
  }
}
</style>
