<script setup>
import DockedPageMenu from '@/components/sidebar/DockedPageMenu.vue'
import { useHotkeyPageTarget } from '@/components/hotkeys/hotkeyPages'
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import {
  confirmDiscardSettings,
  DISCARD_SETTINGS_DRAFTS_EVENT,
  warnBeforeUnloadingSettings,
} from '@/composables/settings/settingsUnsavedChanges'
import FeaturePlaceholderPanel from '@/components/shared/FeaturePlaceholderPanel.vue'
import BinanceUsdcPairsSettingsView from '@/components/user/settings/BinanceUsdcPairsSettingsView.vue'
import FeeRateSettingsView from '@/components/user/settings/FeeRateSettingsView.vue'
import GeneralSettingsView from '@/components/user/settings/GeneralSettingsView.vue'
import HyperliquidHip3SettingsView from '@/components/user/settings/HyperliquidHip3SettingsView.vue'
import OrderDataSettingsView from '@/components/user/settings/OrderDataSettingsView.vue'
import PositionDataSettingsView from '@/components/user/settings/PositionDataSettingsView.vue'
import SubscriptionDataSettingsView from '@/components/user/settings/SubscriptionDataSettingsView.vue'
import MarketRuleDataSettingsView from '@/components/user/settings/MarketRuleDataSettingsView.vue'
import TradingPanelPreferencesSettingsView from '@/components/user/settings/TradingPanelPreferencesSettingsView.vue'
import TradingPanelSelectDefaultsView from '@/components/user/settings/TradingPanelSelectDefaultsView.vue'
import { useMobileLayout } from '@/composables/app/useMobileLayout'
import {
  DEFAULT_SETTINGS_SECTION_ID,
  SETTINGS_SECTION_ID_BINANCE_USDC_PAIRS,
  SETTINGS_SECTION_ID_FEE_RATE,
  SETTINGS_SECTION_ID_GENERAL,
  SETTINGS_SECTION_ID_HYPERLIQUID_HIP3,
  SETTINGS_SECTION_ID_ORDER_DATA,
  SETTINGS_SECTION_ID_POSITION_DATA,
  SETTINGS_SECTION_ID_SUBSCRIPTION_DATA,
  SETTINGS_SECTION_ID_MARKET_RULE_DATA,
  SETTINGS_SECTION_ID_PANEL_PREFERENCES,
  SETTINGS_SECTION_IDS,
  SETTINGS_SECTION_ITEMS,
  SETTINGS_SECTION_SWITCH_EVENT,
  SETTINGS_STORAGE_KEY,
} from '@/constants/user/settingsSections'

const { compact } = useMobileLayout()
const defaultsSection = {
  id: 'trading-panel-select-defaults',
  titleKey: 'ui.trading_panel_select_defaults.title',
}

const sanitizeSectionId = (rawSectionId) => {
  if (compact.value && rawSectionId === defaultsSection.id) return rawSectionId
  if (SETTINGS_SECTION_IDS.includes(rawSectionId)) return rawSectionId
  return DEFAULT_SETTINGS_SECTION_ID
}

const readActiveSectionId = () => {
  try {
    return sanitizeSectionId(localStorage.getItem(SETTINGS_STORAGE_KEY))
  } catch {
    return DEFAULT_SETTINGS_SECTION_ID
  }
}

const persistActiveSectionId = (sectionId) => {
  localStorage.setItem(SETTINGS_STORAGE_KEY, sectionId)
}

const activeSectionId = ref(readActiveSectionId())
const sectionRevision = ref(0)
const discardDrafts = () => { sectionRevision.value += 1 }

const sectionEntries = computed(() => compact.value
  ? SETTINGS_SECTION_ITEMS.flatMap(item => item.id === SETTINGS_SECTION_ID_PANEL_PREFERENCES
    ? [item, defaultsSection] : [item])
  : SETTINGS_SECTION_ITEMS)

const activeSection = computed(
  () => sectionEntries.value.find((item) => item.id === activeSectionId.value) || sectionEntries.value[0],
)

const activeSectionComponent = computed(() => {
  if (activeSectionId.value === SETTINGS_SECTION_ID_GENERAL) return GeneralSettingsView
  if (activeSectionId.value === SETTINGS_SECTION_ID_POSITION_DATA) return PositionDataSettingsView
  if (activeSectionId.value === SETTINGS_SECTION_ID_ORDER_DATA) return OrderDataSettingsView
  if (activeSectionId.value === SETTINGS_SECTION_ID_SUBSCRIPTION_DATA) return SubscriptionDataSettingsView
  if (activeSectionId.value === SETTINGS_SECTION_ID_MARKET_RULE_DATA) return MarketRuleDataSettingsView
  if (activeSectionId.value === SETTINGS_SECTION_ID_PANEL_PREFERENCES) return TradingPanelPreferencesSettingsView
  if (activeSectionId.value === defaultsSection.id) return TradingPanelSelectDefaultsView
  if (activeSectionId.value === SETTINGS_SECTION_ID_FEE_RATE) return FeeRateSettingsView
  if (activeSectionId.value === SETTINGS_SECTION_ID_BINANCE_USDC_PAIRS) return BinanceUsdcPairsSettingsView
  if (activeSectionId.value === SETTINGS_SECTION_ID_HYPERLIQUID_HIP3) return HyperliquidHip3SettingsView
  return FeaturePlaceholderPanel
})

const activeSectionProps = computed(() => {
  if (
    activeSectionId.value === SETTINGS_SECTION_ID_GENERAL ||
    activeSectionId.value === SETTINGS_SECTION_ID_POSITION_DATA ||
    activeSectionId.value === SETTINGS_SECTION_ID_ORDER_DATA ||
    activeSectionId.value === SETTINGS_SECTION_ID_SUBSCRIPTION_DATA ||
    activeSectionId.value === SETTINGS_SECTION_ID_MARKET_RULE_DATA ||
    activeSectionId.value === SETTINGS_SECTION_ID_PANEL_PREFERENCES ||
    activeSectionId.value === defaultsSection.id ||
    activeSectionId.value === SETTINGS_SECTION_ID_FEE_RATE ||
    activeSectionId.value === SETTINGS_SECTION_ID_BINANCE_USDC_PAIRS ||
    activeSectionId.value === SETTINGS_SECTION_ID_HYPERLIQUID_HIP3
  ) {
    return {}
  }
  return {
    titleKey: activeSection.value?.titleKey,
    descriptionKey: activeSection.value?.descriptionKey,
  }
})

watch(activeSectionId, (sectionId) => {
  if (sectionId !== defaultsSection.id) persistActiveSectionId(sectionId)
})

watch(compact, (enabled) => {
  if (!enabled && activeSectionId.value === defaultsSection.id) {
    activeSectionId.value = SETTINGS_SECTION_ID_PANEL_PREFERENCES
  }
})

const selectSection = (sectionId) => {
  const nextSectionId = sanitizeSectionId(sectionId)
  if (nextSectionId !== activeSectionId.value && confirmDiscardSettings()) {
    activeSectionId.value = nextSectionId
  }
}

const handleExternalSectionSwitch = (event) => selectSection(event?.detail?.sectionId)

onMounted(() => {
  window.addEventListener(SETTINGS_SECTION_SWITCH_EVENT, handleExternalSectionSwitch)
  window.addEventListener(DISCARD_SETTINGS_DRAFTS_EVENT, discardDrafts)
  window.addEventListener('beforeunload', warnBeforeUnloadingSettings)
})

onUnmounted(() => {
  window.removeEventListener(SETTINGS_SECTION_SWITCH_EVENT, handleExternalSectionSwitch)
  window.removeEventListener(DISCARD_SETTINGS_DRAFTS_EVENT, discardDrafts)
  window.removeEventListener('beforeunload', warnBeforeUnloadingSettings)
})
useHotkeyPageTarget('settings', selectSection)
</script>

<template>
  <div class="main-layout layout-docked-aside settings-view">
    <div class="layout-docked-aside__shell">
      <DockedPageMenu page="settings">
        <button
          v-for="section in sectionEntries"
          :key="section.id"
          type="button"
          class="layout-docked-menu__item"
          :class="{ 'is-active': section.id === activeSectionId }"
          @click="selectSection(section.id)"
        >
          <div class="layout-docked-menu__item-title">{{ $t(section.titleKey) }}</div>
        </button>
      </DockedPageMenu>

      <div class="layout-docked-aside__main">
        <KeepAlive :key="sectionRevision">
          <component :is="activeSectionComponent" :key="activeSection.id" v-bind="activeSectionProps" />
        </KeepAlive>
      </div>
    </div>
  </div>
</template>
