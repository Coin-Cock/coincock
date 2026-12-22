<script setup>
import DockedPageMenu from '@/components/sidebar/DockedPageMenu.vue'
import { useHotkeyPageTarget } from '@/components/hotkeys/hotkeyPages'
import { computed, onUnmounted, ref, watch } from 'vue'
import ReleaseNotes from '@/components/shared/ReleaseNotes.vue'
import NavigationDialogButton from '@/components/shared/NavigationDialogButton.vue'
import TwitterRecommendationsDialog from '@/components/user/TwitterRecommendationsDialog.vue'
import NotificationCenterView from './notifications/NotificationCenterView.vue'
import { pendingNoticeJump } from './notifications/noticeJump'
import { onPageRefreshMounted as onMounted } from '@/composables/app/usePageRefresh'
import { useVersionInfo } from '@/composables/app/useVersionInfo'
import {
  DEFAULT_USAGE_GUIDE_SECTION_ID,
  USAGE_GUIDE_SECTION_ID_CHANGELOG,
  USAGE_GUIDE_SECTION_ID_DOCS,
  USAGE_GUIDE_SECTION_ID_NOTIFICATIONS,
  USAGE_GUIDE_SECTION_IDS,
  USAGE_GUIDE_SECTION_ITEMS,
  USAGE_GUIDE_SECTION_SWITCH_EVENT,
  USAGE_GUIDE_STORAGE_KEY,
} from '@/constants/guide/usageGuideSections'

const twitterRecommendationsOpen = ref(false)

const sanitizeSectionId = (rawSectionId) => {
  if (USAGE_GUIDE_SECTION_IDS.includes(rawSectionId)) return rawSectionId
  return DEFAULT_USAGE_GUIDE_SECTION_ID
}

const readActiveSectionId = () => {
  try {
    return sanitizeSectionId(localStorage.getItem(USAGE_GUIDE_STORAGE_KEY))
  } catch {
    return DEFAULT_USAGE_GUIDE_SECTION_ID
  }
}

const persistActiveSectionId = (sectionId) => {
  localStorage.setItem(USAGE_GUIDE_STORAGE_KEY, sectionId)
}

const activeSectionId = ref(readActiveSectionId())
const { versionInfo, loadVersionInfo, loadVersionReleaseBlock } = useVersionInfo()
const expandedReleaseVersionMap = ref({})
const loadingReleaseVersionMap = ref({})
const transientReleaseBlockMap = ref({})
let usageGuideViewMounted = false
let releaseStateRevision = 0

const sectionEntries = computed(() => USAGE_GUIDE_SECTION_ITEMS)
const releaseBlocks = computed(() => versionInfo.value.releaseBlocks)
const latestReleaseVersionText = computed(() => releaseBlocks.value[0]?.versionText || '')
const releaseBlocksForDisplay = computed(() =>
  releaseBlocks.value.map((block) => transientReleaseBlockMap.value[block.versionText] || block),
)
const releaseBlockVersionSignature = computed(() =>
  releaseBlocks.value.map((block) => block.versionText).join('\n'),
)
const hasReleaseBlocks = computed(() => releaseBlocks.value.length > 0)

const formatReleaseLogsForDisplay = (logs) =>
  Object.fromEntries(
    Object.entries(logs).map(([language, text]) => [
      language,
      text
        .replace(/^# (?:Changelog \(English\)|更新日志 中文)[ \t]*(?:\r?\n|$)/, '')
        .replace(/^(?:[ \t]*\r?\n)*\d+\.\d+\.\d+ - (?=(?:Release Date|发布日期)[ \t]*:)/, ''),
    ]),
  )

const resetReleaseBlockExpansion = () => {
  releaseStateRevision += 1
  const latestVersionText = latestReleaseVersionText.value
  expandedReleaseVersionMap.value = latestVersionText ? { [latestVersionText]: true } : {}
  loadingReleaseVersionMap.value = {}
  transientReleaseBlockMap.value = {}
}

const isReleaseBlockExpanded = (block) =>
  expandedReleaseVersionMap.value[block.versionText] === true

const isReleaseBlockLoading = (block) =>
  loadingReleaseVersionMap.value[block.versionText] === true

const setReleaseBlockExpanded = (block, expanded) => {
  expandedReleaseVersionMap.value = {
    ...expandedReleaseVersionMap.value,
    [block.versionText]: expanded,
  }
}

const setReleaseBlockLoading = (block, loading) => {
  loadingReleaseVersionMap.value = {
    ...loadingReleaseVersionMap.value,
    [block.versionText]: loading,
  }
}

const setTransientReleaseBlock = (block) => {
  if (!block?.versionText || block.versionText === latestReleaseVersionText.value) return
  if (!releaseBlocks.value.some((releaseBlock) => releaseBlock.versionText === block.versionText)) return
  transientReleaseBlockMap.value = {
    ...transientReleaseBlockMap.value,
    [block.versionText]: block,
  }
}

const toggleReleaseBlock = async (block) => {
  if (isReleaseBlockLoading(block)) return
  if (isReleaseBlockExpanded(block)) {
    setReleaseBlockExpanded(block, false)
    return
  }

  setReleaseBlockExpanded(block, true)
  if (block.contentLoaded) return

  const requestStateRevision = releaseStateRevision
  setReleaseBlockLoading(block, true)
  try {
    const loadedBlock = await loadVersionReleaseBlock(block.versionText)
    if (
      usageGuideViewMounted &&
      activeSectionId.value === USAGE_GUIDE_SECTION_ID_CHANGELOG &&
      requestStateRevision === releaseStateRevision
    ) {
      setTransientReleaseBlock(loadedBlock)
    }
  } catch {
    if (
      usageGuideViewMounted &&
      activeSectionId.value === USAGE_GUIDE_SECTION_ID_CHANGELOG &&
      requestStateRevision === releaseStateRevision
    ) {
      setReleaseBlockExpanded(block, false)
    }
  } finally {
    if (
      usageGuideViewMounted &&
      activeSectionId.value === USAGE_GUIDE_SECTION_ID_CHANGELOG &&
      requestStateRevision === releaseStateRevision
    ) {
      setReleaseBlockLoading(block, false)
    }
  }
}

watch(activeSectionId, (sectionId, previousSectionId) => {
  persistActiveSectionId(sectionId)
  if (
    previousSectionId === USAGE_GUIDE_SECTION_ID_CHANGELOG &&
    sectionId !== USAGE_GUIDE_SECTION_ID_CHANGELOG
  ) {
    resetReleaseBlockExpansion()
  }
})

watch(pendingNoticeJump, (target) => {
  if (target) activeSectionId.value = USAGE_GUIDE_SECTION_ID_NOTIFICATIONS
}, { immediate: true })

watch(releaseBlockVersionSignature, resetReleaseBlockExpansion, { immediate: true })

const handleExternalSectionSwitch = (event) => {
  activeSectionId.value = sanitizeSectionId(event?.detail?.sectionId)
}

onMounted(() => {
  usageGuideViewMounted = true
  window.addEventListener(USAGE_GUIDE_SECTION_SWITCH_EVENT, handleExternalSectionSwitch)
  return loadVersionInfo().catch(() => {})
})

onUnmounted(() => {
  usageGuideViewMounted = false
  releaseStateRevision += 1
  window.removeEventListener(USAGE_GUIDE_SECTION_SWITCH_EVENT, handleExternalSectionSwitch)
  transientReleaseBlockMap.value = {}
  loadingReleaseVersionMap.value = {}
})
useHotkeyPageTarget('usage-guide', (id) => { activeSectionId.value = id })
</script>

<template>
  <div class="main-layout layout-docked-aside usage-guide-view">
    <div class="layout-docked-aside__shell">
      <DockedPageMenu page="usage-guide">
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
        <NotificationCenterView v-if="activeSectionId === USAGE_GUIDE_SECTION_ID_NOTIFICATIONS" />
        <section v-else class="trade-panel usage-guide__panel">
          <template v-if="activeSectionId === USAGE_GUIDE_SECTION_ID_CHANGELOG">
            <NavigationDialogButton
              trigger-class="usage-guide__community"
              :dialog-open="twitterRecommendationsOpen"
              :name="$t('ui.twitter_recommendations.title')"
              @click="twitterRecommendationsOpen = true"
            />
            <TwitterRecommendationsDialog
              v-if="twitterRecommendationsOpen"
              v-model="twitterRecommendationsOpen"
            />
            <div v-if="hasReleaseBlocks" class="usage-guide__release-list">
              <section
                v-for="block in releaseBlocksForDisplay"
                :key="block.versionText"
                class="usage-guide__release-block"
              >
                <div class="usage-guide__release-header">
                  <button
                    type="button"
                    class="usage-guide__release-toggle-btn"
                    :class="{ 'is-collapsed': !isReleaseBlockExpanded(block) }"
                    :aria-expanded="isReleaseBlockExpanded(block)"
                    :aria-label="
                      $t(
                        isReleaseBlockExpanded(block)
                          ? 'ui.app.text.usage_guide_changelog_collapse_version_tooltip'
                          : 'ui.app.text.usage_guide_changelog_expand_version_tooltip',
                      )
                    "
                    :disabled="isReleaseBlockLoading(block)"
                    @click="toggleReleaseBlock(block)"
                  >
                    <svg viewBox="0 0 10 10" aria-hidden="true">
                      <path d="M2 3.5 5 6.5 8 3.5"></path>
                    </svg>
                  </button>
                  <h2 class="usage-guide__release-version">{{ block.versionText }}</h2>
                </div>
                <ReleaseNotes
                  v-if="isReleaseBlockExpanded(block) && block.contentLoaded"
                  :logs="formatReleaseLogsForDisplay(block.versionLogs)"
                />
              </section>
            </div>
            <p v-else class="usage-guide__empty-text">
              {{ $t('ui.app.text.usage_guide_changelog_empty') }}
            </p>
          </template>

          <template v-else-if="activeSectionId === USAGE_GUIDE_SECTION_ID_DOCS">
            <div class="usage-guide__eyebrow">{{ $t('ui.app.text.usage_guide_page_title') }}</div>
            <h1 class="usage-guide__title">{{ $t('ui.app.text.usage_guide_docs_title') }}</h1>
            <p class="usage-guide__empty-text">
              {{ $t('ui.app.text.usage_guide_docs_empty') }}
            </p>
          </template>
        </section>
      </div>
    </div>
  </div>
</template>

<style scoped>
.usage-guide__panel {
  --usage-guide-release-edge-gap: 24px;

  position: relative;
  display: flex;
  flex-direction: column;
  gap: 14px;
  min-height: 360px;
  padding-top: var(--usage-guide-release-edge-gap);
  padding-left: 19.2px;
}

.usage-guide__panel :deep(.usage-guide__community) {
  position: absolute;
  inset: 8px 8px auto auto;
  width: 36px;
  height: 36px;
  padding: 0;
  background: transparent;
  border: 0;
  box-shadow: none;
}

.usage-guide__panel :deep(.usage-guide__community svg) {
  width: 100%;
  height: 100%;
}

.usage-guide__eyebrow {
  font-size: 11px;
  font-weight: 700;
  line-height: 1.2;
  letter-spacing: 0.08em;
  color: var(--accent-gold);
  text-transform: uppercase;
}

.usage-guide__title,
.usage-guide__release-version {
  margin: 0;
  font-size: 24px;
  line-height: 1.2;
  color: var(--text-primary);
}

.usage-guide__release-list {
  display: flex;
  flex-direction: column;
  gap: var(--usage-guide-release-edge-gap);
}

.usage-guide__release-block {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.usage-guide__release-header {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 29px;
}

.usage-guide__release-toggle-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: 0 0 auto;
  width: 10px;
  height: 10px;
  padding: 0;
  border: none;
  border-radius: 2px;
  background: transparent;
  color: var(--text-secondary);
  cursor: pointer;
}

.usage-guide__release-toggle-btn:hover:not(:disabled),
.usage-guide__release-toggle-btn:focus-visible {
  color: var(--accent-gold);
  background: rgba(148, 163, 184, 0.1);
  outline: none;
}

.usage-guide__release-toggle-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.usage-guide__release-toggle-btn svg {
  width: 8px;
  height: 8px;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.8;
  stroke-linecap: round;
  stroke-linejoin: round;
  transition: transform 0.16s ease;
}

.usage-guide__release-toggle-btn.is-collapsed svg {
  transform: rotate(-90deg);
}

.usage-guide__empty-text {
  margin: 0;
  color: var(--text-secondary);
  font-size: 13px;
  line-height: 1.8;
}

</style>
