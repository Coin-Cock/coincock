<script>
// 全页刷新会重建分页，保留最近一次成功的同语言结果。
const loadedPages = new Map()
</script>

<script setup>
import { computed, nextTick, onActivated, onBeforeUnmount, onDeactivated, ref, shallowRef, watch } from 'vue'
import AccountPagination from '@/components/account/AccountPagination.vue'
import { onPageRefreshMounted } from '@/composables/app/usePageRefresh'
import { useAccountRecordPaginationPreferences } from '@/composables/user/useAccountRecordPaginationPreferences'
import { getAppLocale } from '@/utils/appDateTime'
import { fetchOfficialNoticePage, fetchPublishedNoticeIds } from './officialNotifications'
import { pendingNoticeJump } from './noticeJump'
import { useNoticeReadReceipts } from './useNoticeReadReceipts'
import NotificationCenterHeader from './NotificationCenterHeader.vue'
import NotificationNoticeRow from './NotificationNoticeRow.vue'

const { resolvedNotificationCenterPageSize: pageSize } = useAccountRecordPaginationPreferences()
const loadedPage = shallowRef(loadedPages.get(getAppLocale()))
const visiblePage = computed(() => loadedPage.value?.locale === getAppLocale() ? loadedPage.value : null)
const visibleNotices = computed(() => visiblePage.value?.notices ?? [])
const matchesPageSize = computed(() => visiblePage.value?.size === pageSize.value)
const status = ref('loading')
const requestedPage = ref(1)
const active = ref(false)
const noticeList = ref(null)
const targetId = ref(null)
const highlightedId = ref(null)
const targetMissing = ref(false)
const {
  readIds, ready: receiptsReady, busy: receiptsBusy, error: receiptsError,
  connected: receiptsConnected, sync: syncReceipts, update: updateReceipts,
} = useNoticeReadReceipts(active)
let request = null
const noticePageCache = new Map()

function cancelRequest() {
  request?.abort()
  request = null
}

async function loadPage(targetPage, noticeId = null) {
  cancelRequest()
  const controller = new AbortController()
  request = controller
  targetId.value = noticeId
  highlightedId.value = null
  targetMissing.value = false
  requestedPage.value = targetPage
  status.value = 'loading'
  const size = pageSize.value
  const locale = getAppLocale()

  try {
    const { prefetch, ...result } = await fetchOfficialNoticePage(
      targetPage, size, locale, controller.signal, noticeId, noticePageCache,
    )
    if (request !== controller) return
    const prefetchTimeout = AbortSignal.timeout(5000)
    const prefetching = prefetch(AbortSignal.any([controller.signal, prefetchTimeout]))
    loadedPage.value = { ...result, locale, size }
    loadedPages.set(locale, loadedPage.value)
    requestedPage.value = result.page
    status.value = result.notices.length ? 'ready' : 'empty'
    targetId.value = null
    if (noticeId) {
      targetMissing.value = !result.targetFound
      if (result.targetFound) {
        if (!readIds.value.has(noticeId)) highlightedId.value = noticeId
        await nextTick()
        if (request === controller && noticeList.value) {
          const item = Array.from(noticeList.value.children).find((row) => row.dataset.noticeId === noticeId)
          item?.scrollIntoView({ block: 'center' })
        }
      }
    }
    await prefetching
  } catch {
    if (request === controller) status.value = 'load_failed'
  } finally {
    controller.abort()
    if (request === controller) request = null
  }
}

function openPendingNotice() {
  const target = pendingNoticeJump.value
  pendingNoticeJump.value = null
  return loadPage(1, target.id)
}

function activate() {
  if (active.value) return
  active.value = true
  if (pendingNoticeJump.value) return openPendingNotice()
  return loadPage(matchesPageSize.value ? visiblePage.value.page : 1)
}

function deactivate() {
  active.value = false
  highlightedId.value = null
  targetId.value = null
  targetMissing.value = false
  cancelRequest()
}

onPageRefreshMounted(activate)
onActivated(activate)
onDeactivated(deactivate)
onBeforeUnmount(deactivate)
watch(pendingNoticeJump, (target) => {
  if (target && active.value) void openPendingNotice()
})
watch(readIds, (ids) => {
  if (ids.has(highlightedId.value)) highlightedId.value = null
})
watch([pageSize, getAppLocale], ([size, locale], [previousSize, previousLocale]) => {
  if (locale !== previousLocale) loadedPage.value = loadedPages.get(locale)
  if (active.value) void loadPage(size === previousSize ? requestedPage.value : 1, targetId.value)
})

const markAllRead = () => updateReceipts(fetchPublishedNoticeIds, true)
const toggleRead = (id) => updateReceipts(() => [id], !readIds.value.has(id))
</script>

<template>
  <section class="notification-center" data-notification-center aria-labelledby="notification-center-title">
    <NotificationCenterHeader
      :mark-all-disabled="status !== 'ready' || !receiptsReady || receiptsBusy"
      @mark-all="markAllRead"
    />

    <div class="notification-center__feed">
      <div v-if="status !== 'ready'" class="notification-center__state" role="status">
        {{ $t(`ui.notification_center.${status === 'load_failed' && visibleNotices.length ? 'showing_previous_page' : status}`) }}
        <button v-if="status === 'load_failed'" type="button" @click="loadPage(requestedPage, targetId)">
          {{ $t('ui.notification_center.retry') }}
        </button>
      </div>
      <p v-if="targetMissing" class="notification-center__status" role="status">
        {{ $t('ui.notification_center.popup_target_missing') }}
      </p>

      <template v-if="visibleNotices.length">
        <div v-if="receiptsError || !receiptsConnected" class="notification-center__status" role="status">
          {{ $t(`ui.notification_center.${receiptsError || 'read_requires_connection'}`) }}
          <button v-if="receiptsError === 'read_load_failed'" type="button" @click="syncReceipts">
            {{ $t('ui.notification_center.retry') }}
          </button>
        </div>
        <ul ref="noticeList" class="notification-center__list">
          <li v-for="notice in visibleNotices" :key="notice.id" :data-notice-id="notice.id">
            <NotificationNoticeRow
              :class="{ 'jump-highlight-outline': highlightedId === notice.id && (receiptsReady || !receiptsConnected) && !readIds.has(notice.id) }"
              :notice="notice"
              :read="readIds.has(notice.id)"
              :read-disabled="!receiptsReady || receiptsBusy"
              @toggle-read="toggleRead(notice.id)"
            />
          </li>
        </ul>
      </template>
      <div v-if="matchesPageSize && visiblePage.totalPages > 1" class="notification-center__pagination">
        <AccountPagination
          :model-value="visiblePage.page"
          :total-pages="visiblePage.totalPages"
          @update:model-value="loadPage($event)"
        />
      </div>
    </div>
  </section>
</template>

<style scoped>
.notification-center {
  --notice-action-inset: 12px;
  --notice-content-inset: 14px;
  display: grid;
  gap: 12px;
  min-width: 0;
}

.notification-center__feed {
  border: 1px solid var(--border-color);
  border-radius: 14px;
  background: var(--bg-card);
}

.notification-center :deep(.notification-center__read-button) {
  padding: 2px 7px;
  min-height: 24px;
  border: 1px solid var(--border-color);
  border-radius: 6px;
  color: inherit;
  background: transparent;
  font: inherit;
  font-size: 0.76rem;
  line-height: 1.2;
  cursor: pointer;
}

.notification-center :deep(.notification-center__read-button:not(:disabled):hover) {
  border-color: currentColor;
}

.notification-center :deep(.notification-center__read-button:disabled) {
  opacity: 0.6;
  cursor: default;
}

.notification-center__state,
.notification-center__status {
  margin: 0;
  padding: 16px 22px;
  color: var(--text-secondary);
}

.notification-center__status {
  font-size: 0.82rem;
  border-bottom: 1px solid var(--border-color);
}

.notification-center__state button,
.notification-center__status button {
  color: inherit;
  background: transparent;
  cursor: pointer;
  border: 0;
  text-decoration: underline;
}

.notification-center__list {
  margin: 0;
  padding: 0;
  list-style: none;
}

.notification-center__list li + li { border-top: 1px solid var(--border-color); }

.notification-center__list :deep(.jump-highlight-outline) { border-radius: 6px; }

.notification-center__pagination {
  padding: var(--notice-action-inset);
  border-top: 1px solid var(--border-color);
}

.notification-center__pagination :deep(.account-pagination) { margin-top: 0; }
</style>
