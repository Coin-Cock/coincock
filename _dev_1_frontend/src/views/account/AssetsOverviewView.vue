<script setup>
import DockedPageMenu from '@/components/sidebar/DockedPageMenu.vue'
import { useHotkeyPageTarget } from '@/components/hotkeys/hotkeyPages'
import { computed, ref, watch } from 'vue'
import FundTransferAndRedeemView from '@/components/account/FundTransferAndRedeemView.vue'
import PositionStatsView from '@/components/account/PositionStatsView.vue'
import ProfitLossStatsView from '@/components/account/ProfitLossStatsView.vue'
import FeaturePlaceholderPanel from '@/components/shared/FeaturePlaceholderPanel.vue'
import {
  ASSETS_OVERVIEW_SECTION_ID_FUND_TRANSFER,
  ASSETS_OVERVIEW_SECTION_ID_POSITION_STATS,
  ASSETS_OVERVIEW_SECTION_ID_PROFIT_LOSS,
  ASSETS_OVERVIEW_SECTION_IDS,
  ASSETS_OVERVIEW_SECTION_ITEMS,
  ASSETS_OVERVIEW_STORAGE_KEY,
  DEFAULT_ASSETS_OVERVIEW_SECTION_ID,
} from '@/constants/account/assetsOverviewSections'

const sanitizeSectionId = (rawSectionId) => {
  if (ASSETS_OVERVIEW_SECTION_IDS.includes(rawSectionId)) return rawSectionId
  return DEFAULT_ASSETS_OVERVIEW_SECTION_ID
}

const readActiveSectionId = () => {
  try {
    return sanitizeSectionId(localStorage.getItem(ASSETS_OVERVIEW_STORAGE_KEY))
  } catch {
    return DEFAULT_ASSETS_OVERVIEW_SECTION_ID
  }
}

const persistActiveSectionId = (sectionId) => {
  try {
    localStorage.setItem(ASSETS_OVERVIEW_STORAGE_KEY, sectionId)
  } catch {
    // ignore localStorage persistence failures
  }
}

const activeSectionId = ref(readActiveSectionId())
useHotkeyPageTarget('assets-overview', (id) => { activeSectionId.value = id })

const sectionEntries = computed(() => ASSETS_OVERVIEW_SECTION_ITEMS)

const activeSection = computed(
  () => sectionEntries.value.find((item) => item.id === activeSectionId.value) || sectionEntries.value[0],
)

const activeSectionComponent = computed(() => {
  if (activeSectionId.value === ASSETS_OVERVIEW_SECTION_ID_FUND_TRANSFER) return FundTransferAndRedeemView
  if (activeSectionId.value === ASSETS_OVERVIEW_SECTION_ID_POSITION_STATS) return PositionStatsView
  if (activeSectionId.value === ASSETS_OVERVIEW_SECTION_ID_PROFIT_LOSS) return ProfitLossStatsView
  return FeaturePlaceholderPanel
})

const activeSectionProps = computed(() => {
  if (activeSectionId.value === ASSETS_OVERVIEW_SECTION_ID_FUND_TRANSFER) return {}
  if (activeSectionId.value === ASSETS_OVERVIEW_SECTION_ID_POSITION_STATS) return {}
  if (activeSectionId.value === ASSETS_OVERVIEW_SECTION_ID_PROFIT_LOSS) return {}
  return {
    titleKey: activeSection.value?.titleKey,
    descriptionKey: activeSection.value?.descriptionKey,
  }
})

watch(activeSectionId, (sectionId) => {
  persistActiveSectionId(sectionId)
})
</script>

<template>
  <div class="main-layout layout-docked-aside assets-overview-view">
    <div class="layout-docked-aside__shell">
      <DockedPageMenu page="assets-overview">
        <button
          v-for="section in sectionEntries"
          :key="section.id"
          type="button"
          class="layout-docked-menu__item"
          :class="{ 'is-active': section.id === activeSectionId }"
          @click="activeSectionId = section.id"
        >
          <div class="layout-docked-menu__item-title">{{ $t(section.titleKey) }}</div>
        </button>
      </DockedPageMenu>

      <div class="layout-docked-aside__main">
        <KeepAlive>
          <component :is="activeSectionComponent" :key="activeSection.id" v-bind="activeSectionProps" />
        </KeepAlive>
      </div>
    </div>
  </div>
</template>
