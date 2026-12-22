<script setup>
import DockedPageMenu from '@/components/sidebar/DockedPageMenu.vue'
import { useHotkeyPageTarget } from '@/components/hotkeys/hotkeyPages'
import { computed, ref } from 'vue'
import BayesStatisticsView from '@/components/order/BayesStatisticsView.vue'
import HistoryProcessesView from '@/components/account/HistoryProcessesView.vue'
import {
  ORDER_CENTER_SECTION_ID_BAYES_STATISTICS,
  ORDER_CENTER_SECTION_ID_HISTORY_PROCESSES,
  ORDER_CENTER_SECTION_ITEMS,
} from '@/constants/order/orderCenterSections'

const BAYES_STATISTICS_LEAVE_REQUEST_EVENT = 'trade-bayes-statistics-leave-request'

const activeSectionId = ref(ORDER_CENTER_SECTION_ID_HISTORY_PROCESSES)
const sectionEntries = computed(() => ORDER_CENTER_SECTION_ITEMS)
const activeSection = computed(
  () => sectionEntries.value.find((item) => item.id === activeSectionId.value) || sectionEntries.value[0],
)
const activeSectionComponent = computed(() =>
  activeSection.value?.id === ORDER_CENTER_SECTION_ID_BAYES_STATISTICS
    ? BayesStatisticsView
    : HistoryProcessesView,
)

const handleSectionClick = (sectionId) => {
  if (sectionId === activeSectionId.value) return
  if (activeSectionId.value === ORDER_CENTER_SECTION_ID_BAYES_STATISTICS) {
    const event = new Event(BAYES_STATISTICS_LEAVE_REQUEST_EVENT, { cancelable: true })
    window.dispatchEvent(event)
    if (event.defaultPrevented) return
  }
  activeSectionId.value = sectionId
}
useHotkeyPageTarget('order-center', handleSectionClick)
</script>

<template>
  <div class="main-layout layout-docked-aside order-center-view">
    <div class="layout-docked-aside__shell">
      <DockedPageMenu page="order-center">
        <button
          v-for="section in sectionEntries"
          :key="section.id"
          type="button"
          class="layout-docked-menu__item"
          :class="{ 'is-active': section.id === activeSectionId }"
          @click="handleSectionClick(section.id)"
        >
          <div class="layout-docked-menu__item-title">{{ $t(section.titleKey) }}</div>
        </button>
      </DockedPageMenu>

      <div class="layout-docked-aside__main">
        <KeepAlive>
          <component :is="activeSectionComponent" :key="activeSection.id" />
        </KeepAlive>
      </div>
    </div>
  </div>
</template>
