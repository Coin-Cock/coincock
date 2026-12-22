<script setup>
import DockedPageMenu from '@/components/sidebar/DockedPageMenu.vue'
import { useHotkeyPageTarget } from '@/components/hotkeys/hotkeyPages'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import SocialMediaAccountsView from '@/components/account/accountManagement/SocialMediaAccountsView.vue'
import TradingPlatformAccountsView from '@/components/account/accountManagement/TradingPlatformAccountsView.vue'
import DiscordSocialAccountsPanel from '@/components/account/socialAccounts/DiscordSocialAccountsPanel.vue'
import TwitterSocialAccountsPanel from '@/components/account/socialAccounts/TwitterSocialAccountsPanel.vue'
import UnderConstructionPage from '@/components/shared/UnderConstructionPage.vue'
import { isWebsiteDemo } from '@/websiteDemo/mode'
import {
  TWITTER_PAGES_AVAILABLE,
  DISCORD_PAGES_AVAILABLE,
} from '@/constants/socialMediaFeatureAvailability'
import {
  ACCOUNT_MANAGEMENT_PENDING_SECTION_STORAGE_KEY,
  ACCOUNT_MANAGEMENT_SECTION_ID_SOCIAL_MEDIA,
  ACCOUNT_MANAGEMENT_SECTION_ID_DISCORD_SOCIAL,
  ACCOUNT_MANAGEMENT_SECTION_ID_TRADING_PLATFORM,
  ACCOUNT_MANAGEMENT_SECTION_ID_TWITTER_SOCIAL,
  ACCOUNT_MANAGEMENT_SECTION_IDS,
  ACCOUNT_MANAGEMENT_SECTION_ITEMS,
  ACCOUNT_MANAGEMENT_SECTION_SWITCH_EVENT,
  ACCOUNT_MANAGEMENT_STORAGE_KEY,
  DEFAULT_ACCOUNT_MANAGEMENT_SECTION_ID,
} from '@/constants/account/accountManagementSections'

const sanitizeSectionId = (rawSectionId) => {
  if (ACCOUNT_MANAGEMENT_SECTION_IDS.includes(rawSectionId)) return rawSectionId
  return DEFAULT_ACCOUNT_MANAGEMENT_SECTION_ID
}

const readActiveSectionId = () => {
  try {
    return sanitizeSectionId(localStorage.getItem(ACCOUNT_MANAGEMENT_STORAGE_KEY))
  } catch {
    return DEFAULT_ACCOUNT_MANAGEMENT_SECTION_ID
  }
}

const persistActiveSectionId = (sectionId) => {
  try {
    localStorage.setItem(ACCOUNT_MANAGEMENT_STORAGE_KEY, sectionId)
  } catch {
    // ignore localStorage persistence failures
  }
}

const readPendingSectionId = () => {
  try {
    const rawSectionId = sessionStorage.getItem(ACCOUNT_MANAGEMENT_PENDING_SECTION_STORAGE_KEY)
    sessionStorage.removeItem(ACCOUNT_MANAGEMENT_PENDING_SECTION_STORAGE_KEY)
    if (!rawSectionId || !ACCOUNT_MANAGEMENT_SECTION_IDS.includes(rawSectionId)) return ''
    return rawSectionId
  } catch {
    return ''
  }
}

const activeSectionId = ref(readPendingSectionId() || readActiveSectionId())
useHotkeyPageTarget('api-keys', (id) => { activeSectionId.value = id })

const sectionEntries = computed(() => ACCOUNT_MANAGEMENT_SECTION_ITEMS)

const activeSection = computed(
  () => sectionEntries.value.find((item) => item.id === activeSectionId.value) || sectionEntries.value[0],
)

const activeSectionComponent = computed(() => {
  if (activeSectionId.value === ACCOUNT_MANAGEMENT_SECTION_ID_TRADING_PLATFORM) {
    return TradingPlatformAccountsView
  }
  if (activeSectionId.value === ACCOUNT_MANAGEMENT_SECTION_ID_SOCIAL_MEDIA) {
    return SocialMediaAccountsView
  }
  if (activeSectionId.value === ACCOUNT_MANAGEMENT_SECTION_ID_DISCORD_SOCIAL) {
    return DISCORD_PAGES_AVAILABLE ? DiscordSocialAccountsPanel : UnderConstructionPage
  }
  if (activeSectionId.value === ACCOUNT_MANAGEMENT_SECTION_ID_TWITTER_SOCIAL) {
    return TWITTER_PAGES_AVAILABLE ? TwitterSocialAccountsPanel : UnderConstructionPage
  }
  return TradingPlatformAccountsView
})

watch(activeSectionId, (sectionId) => {
  persistActiveSectionId(sectionId)
})

const handleAccountManagementSectionSwitch = (event) => {
  const sectionId = sanitizeSectionId(event?.detail?.sectionId)
  activeSectionId.value = sectionId
}

onMounted(() => {
  window.addEventListener(ACCOUNT_MANAGEMENT_SECTION_SWITCH_EVENT, handleAccountManagementSectionSwitch)
})

onBeforeUnmount(() => {
  window.removeEventListener(ACCOUNT_MANAGEMENT_SECTION_SWITCH_EVENT, handleAccountManagementSectionSwitch)
})
</script>

<template>
  <div class="main-layout layout-docked-aside api-keys-view">
    <div class="layout-docked-aside__shell">
      <DockedPageMenu page="api-keys">
        <button
          v-for="section in sectionEntries"
          :key="section.id"
          type="button"
          class="layout-docked-menu__item"
          :class="{ 'is-active': section.id === activeSectionId }"
          @click="activeSectionId = section.id"
        >
          <div class="layout-docked-menu__item-title">
            {{ $t(section.titleKey) }}
          </div>
        </button>
      </DockedPageMenu>

      <div class="layout-docked-aside__main">
        <p v-if="isWebsiteDemo" class="trade-panel">{{ $t('ui.website_demo.accounts') }}</p>
        <KeepAlive>
          <component :is="activeSectionComponent" :key="activeSection.id" />
        </KeepAlive>
      </div>
    </div>
  </div>
</template>
