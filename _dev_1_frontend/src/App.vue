<script setup>
import { computed, onMounted, provide, ref, watch } from 'vue'
import AppShell from '@/layouts/AppShell.vue'
import AuthorizationLogin from '@/components/user/authorization/AuthorizationLogin.vue'
import RiskDisclosureDialog from '@/components/user/RiskDisclosureDialog.vue'
import TwitterRecommendationsDialog from '@/components/user/TwitterRecommendationsDialog.vue'
import { setDemoTipPending } from '@/components/account/apiKeys/demoWelcomeTip'
import DesktopTitleBar from '@/components/shared/DesktopTitleBar.vue'
import DesktopPageZoom from '@/components/shared/DesktopPageZoom.vue'
import { useBaseData } from '@/composables/app/useBaseData'
import { hasPendingSoftwareUpdate } from '@/composables/app/useSoftwareUpdate'
import { useUserCenterIdentity } from '@/composables/user/useUserCenterIdentity'
import { authorizationState, serverAddress } from '@/services/api/connection'
import { isAppleMobile, isDesktop, isMobile } from '@/services/api/clientPlatform'
import { provideMobileLayout } from '@/composables/app/useMobileLayout'
import { verifyConnection } from '@/services/api/authorization'
import { getAppScrollViewport } from '@/utils/appScrollViewport'
import { isWebsiteDemo } from '@/websiteDemo/mode'

const authorized = computed(() => authorizationState.value === 'authorized')
provideMobileLayout()
const screenOverride = ref(null)
const reconnectingAfterUpdate = ref(false)
provide('reconnectingAfterUpdate', reconnectingAfterUpdate)
const showApp = computed(() => isWebsiteDemo || screenOverride.value === 'home' ||
  (screenOverride.value !== 'login' && (authorized.value || reconnectingAfterUpdate.value)))

watch([authorizationState, serverAddress, screenOverride], async ([state, address, screen], previous, onCleanup) => {
  if (screen === 'login' || !['checking', 'disconnected'].includes(state)) {
    reconnectingAfterUpdate.value = false
    return
  }
  if (address !== previous?.[1]) reconnectingAfterUpdate.value = false
  let current = true
  let retryTimer
  onCleanup(() => {
    current = false
    window.clearTimeout(retryTimer)
  })
  const pending = await hasPendingSoftwareUpdate(address)
  if (!current) return
  reconnectingAfterUpdate.value = pending
  if (pending && state === 'disconnected') {
    retryTimer = window.setTimeout(() => void verifyConnection({ load: true }), 1500)
  }
}, { immediate: true })
const RISK_ACCEPTANCE_KEY = 'trade_risk_disclosure_accepted'

function readRiskAcceptance() {
  try {
    return localStorage.getItem(RISK_ACCEPTANCE_KEY) === '1'
  } catch {
    return false
  }
}

const riskAccepted = ref(!isWebsiteDemo && readRiskAcceptance())
const riskPromptStarted = ref(false)
const riskReviewOpen = ref(false)
const twitterRecommendationsOpen = ref(false)
watch(showApp, (visible) => {
  if (!isWebsiteDemo && visible && !riskAccepted.value) riskPromptStarted.value = true
  if (!visible) riskReviewOpen.value = false
}, { immediate: true })

provide('riskDisclosureReview', {
  open: riskReviewOpen,
  show: () => {
    if (riskAccepted.value) riskReviewOpen.value = true
  },
})

function acceptRiskDisclosure() {
  twitterRecommendationsOpen.value = !readRiskAcceptance()
  if (twitterRecommendationsOpen.value) setDemoTipPending(true)
  try {
    localStorage.setItem(RISK_ACCEPTANCE_KEY, '1')
  } catch {
    // Retain acceptance for the current session if storage is unavailable.
  }
  riskAccepted.value = true
}

provide('openAuthorizationLogin', () => {
  if (!isWebsiteDemo) screenOverride.value = 'login'
})

function openHome() {
  screenOverride.value = authorized.value ? null : 'home'
}

watch(authorized, (value) => {
  if (value) screenOverride.value = null
})

if (isWebsiteDemo) document.documentElement.classList.add('is-website-demo')
else useUserCenterIdentity()
useBaseData().loadTheme()

if (isMobile || (!isWebsiteDemo && isAppleMobile)) {
  document.documentElement.classList.add('is-mobile-client')
}

if (isDesktop) {
  const desktopRoot = document.documentElement
  desktopRoot.classList.add('is-desktop-client')

  onMounted(() => {
    watch(showApp, (_, __, onCleanup) => {
      const viewport = getAppScrollViewport()
      if (viewport === window) return

      const updateScrollbarWidth = () => {
        const width = viewport.offsetWidth - viewport.clientWidth
        desktopRoot.style.setProperty('--tauri-global-scrollbar-width', `${width}px`)
      }
      updateScrollbarWidth()
      const observer = new ResizeObserver(updateScrollbarWidth)
      observer.observe(viewport)
      onCleanup(() => {
        observer.disconnect()
        desktopRoot.style.removeProperty('--tauri-global-scrollbar-width')
      })
    }, { flush: 'post', immediate: true })
  })
}
</script>

<template>
  <DesktopTitleBar v-if="isDesktop" />
  <header v-if="isWebsiteDemo" class="website-demo-banner">
    <a href="/"><span aria-hidden="true">←</span> {{ $t('ui.website_demo.website') }}</a>
    <p>{{ $t('ui.website_demo.notice') }}</p>
  </header>
  <AppShell v-if="showApp" />
  <AuthorizationLogin v-else-if="!isWebsiteDemo" data-app-scroll-viewport @open-home="openHome" />
  <RiskDisclosureDialog
    v-if="(!riskAccepted && riskPromptStarted) || riskReviewOpen"
    :require-acceptance="!riskAccepted"
    @accept="acceptRiskDisclosure"
    @close="riskReviewOpen = false"
  />
  <TwitterRecommendationsDialog v-if="twitterRecommendationsOpen" v-model="twitterRecommendationsOpen" />
  <DesktopPageZoom v-if="isDesktop" />
</template>

<style>
.is-website-demo #app {
  display: grid;
  grid-template: auto minmax(0, 1fr) / minmax(0, 1fr);
  height: 100dvh;
  overflow: hidden;
}

.website-demo-banner {
  display: grid;
  grid-template-columns: minmax(8rem, 1fr) minmax(0, max-content) minmax(8rem, 1fr);
  align-items: center;
  gap: 4px 12px;
  margin: 3px 8px 4px;
  padding: 3px 10px;
  border: 1px solid color-mix(in srgb, var(--border-color) 82%, var(--text-secondary));
  border-radius: 999px;
  color: var(--text-primary);
  background: linear-gradient(
    180deg,
    color-mix(in srgb, var(--bg-input) 80%, var(--text-secondary)),
    color-mix(in srgb, var(--bg-input) 88%, var(--bg-card))
  );
  box-shadow: inset 0 1px #fff3, inset 0 -1px #0003, 0 1px 2px #0003;
  font-size: 12px;
  line-height: 1.35;
}

.website-demo-banner p {
  grid-column: 2;
  margin: 0;
  text-align: center;
  text-wrap: balance;
}

.website-demo-banner a {
  justify-self: start;
  padding: 1px 2px;
  color: inherit;
  white-space: nowrap;
  text-decoration: none;
}

.website-demo-banner a:hover,
.website-demo-banner a:focus-visible {
  text-decoration: underline;
}

@media (max-width: 720px) {
  .website-demo-banner {
    grid-template-columns: minmax(0, 1fr);
    border-radius: 12px;
  }

  .website-demo-banner p {
    grid-column: 1;
  }
}

.is-website-demo .app-shell {
  position: relative;
  display: grid;
  grid-template: minmax(0, 1fr) auto / minmax(0, 1fr);
  min-height: 0;
  isolation: isolate;
}

html.is-website-demo .app-shell__content {
  min-height: 0;
  overflow: auto;
  padding-bottom: 20px;
}

html.is-website-demo .app-sidebar,
html.is-website-demo .app-shell__scroll-top,
html.is-website-demo .app-shell__page-refresh {
  position: absolute;
}

html.is-website-demo .app-shell__bottom-bar {
  position: relative;
}

.is-desktop-client {
  --desktop-page-zoom-inverse: calc(1 / var(--desktop-page-zoom, 1));
  --desktop-titlebar-height: calc(28px * var(--desktop-page-zoom-inverse));
  --tauri-global-scrollbar-width: 0px;
  overflow: clip;
}

.is-desktop-client #app {
  display: grid;
  grid-template: var(--desktop-titlebar-height) minmax(0, 1fr) / minmax(0, 1fr);
  height: 100dvh;
}

html.is-desktop-client [data-app-scroll-viewport] {
  min-height: 0;
  overflow: auto;
}

.is-mobile-client #app {
  box-sizing: border-box;
  min-height: 100dvh;
  padding: env(safe-area-inset-top) env(safe-area-inset-right)
    env(safe-area-inset-bottom) env(safe-area-inset-left);
  background: var(--bg-body);
}
</style>
