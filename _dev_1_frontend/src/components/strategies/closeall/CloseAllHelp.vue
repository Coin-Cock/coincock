<script setup>
import { Translation as I18nT } from 'vue-i18n'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import TooltipJumpButton from '@/components/shared/TooltipJumpButton.vue'
import { openPositionQuantityScope } from '@/components/strategies/alert/objects/positionQuantity/usePositionQuantityScopeJump'
import { useSidebarNavigation } from '@/composables/app/useSidebarNavigation'
import {
  SETTINGS_SECTION_ID_POSITION_DATA,
  SETTINGS_SECTION_SWITCH_EVENT,
  SETTINGS_STORAGE_KEY,
} from '@/constants/user/settingsSections'
import { closeAllText as text } from './closeAllConfig'

const { selectNav } = useSidebarNavigation()
const openPositionData = () => {
  localStorage.setItem('trade_settings_position_data_target', JSON.stringify({ highlightSpotAvg: true }))
  localStorage.setItem('trade_current_view', 'USER')
  localStorage.setItem(SETTINGS_STORAGE_KEY, SETTINGS_SECTION_ID_POSITION_DATA)
  selectNav('settings')
  window.dispatchEvent(new CustomEvent(SETTINGS_SECTION_SWITCH_EVENT, {
    detail: { sectionId: SETTINGS_SECTION_ID_POSITION_DATA },
  }))
}
</script>

<template>
  <div class="abs-help-container">
    <InfoIcon :title="text('help_title')" align="right" width="380px">
      <div class="tt-desc closeall-help-text">{{ text('help_core') }}</div>
      <template
        v-for="section in ['scope', 'filters', 'confirmation']"
        :key="section"
      >
        <div class="tt-divider-small"></div>
        <div class="tt-item">
          <b>{{ text(`help_${section}_title`) }}</b>
          <br />
          <I18nT
            v-if="section === 'scope'"
            keypath="strategy.strategy_closeall.help_scope"
            scope="global"
            tag="span"
            class="closeall-help-text"
          >
            <template #futures><strong class="closeall-help-market">{{ text('futures') }}</strong></template>
            <template #spot><strong class="closeall-help-market">{{ text('spot') }}</strong></template>
            <template #positionQuantityLink>
              <TooltipJumpButton :label="text('help_position_quantity_link')" @click.stop="openPositionQuantityScope(selectNav)" />
            </template>
          </I18nT>
          <I18nT
            v-else-if="section === 'filters'"
            keypath="strategy.strategy_closeall.help_filters"
            scope="global"
            tag="span"
            class="closeall-help-text"
          >
            <template #positionDataLink>
              <TooltipJumpButton :label="text('help_position_data_link')" @click.stop="openPositionData" />
            </template>
          </I18nT>
          <span v-else class="closeall-help-text">{{ text(`help_${section}`) }}</span>
        </div>
      </template>
    </InfoIcon>
  </div>
</template>

<style scoped>
.closeall-help-text {
  white-space: pre-line;
}
.closeall-help-market {
  color: color-mix(in srgb, var(--tooltip-text-primary) 50%, var(--tooltip-text-secondary));
}
</style>
