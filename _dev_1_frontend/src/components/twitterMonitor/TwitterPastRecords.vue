<script setup>
import { ref, watch } from 'vue'
import AccountPagination from '@/components/account/AccountPagination.vue'
import TrashButton from '@/components/shared/TrashButton.vue'
import { twitterPastPostsPageSize } from '@/composables/user/useSocialMonitorRecordPageSize'
import { formatDateTimeInAppTimeZone } from '@/utils/appDateTime'
import api from '@/services/api/client'
import { copyText } from './twitterClipboard'
import { pastKey } from './twitterPastPosts'
import { tGlobal } from '@/i18n'
import KolMarkButton from '@/components/kolHistory/KolMarkButton.vue'
import MonitorRecordLink from '@/components/socialMedia/MonitorRecordLink.vue'
import { getTwitterPostLink } from '@/components/socialMedia/monitorRecordLinks'
import { useSocialRecordPageWindow } from '@/composables/socialMedia/useSocialRecordPageWindow'
import { kolText, useKolTarget } from '@/components/kolHistory/useKolHistory'

const props = defineProps({ path: { type: String, required: true }, cardId: String, fetching: Boolean })
const emit = defineEmits(['select'])
const records = ref([])
const page = ref(1)
const pages = ref(1)
const loading = ref(false)
const failed = ref(false)
const deleting = ref(false)
const downloads = ref(new Set())
const size = twitterPastPostsPageSize.size
let sequence = 0

const pageWindow = useSocialRecordPageWindow({
  page, pages,
  async fetchPage(next, { locateId, signal }) {
    const { data } = await api.get(props.path, { signal, params: { page: next, page_size: size.value, locate_id: locateId } })
    return data
  },
})

async function loadPage(next, { locateId, fromCache = false } = {}) {
  const id = ++sequence
  failed.value = false
  loading.value = true
  try {
    const data = await pageWindow.read(next, { locateId, fromCache, reset: !fromCache })
    if (id !== sequence) return
    records.value = data.records
    page.value = data.page
    pages.value = data.pages
    pageWindow.accept(data)
  } catch {
    if (id === sequence) failed.value = true
  } finally {
    if (id === sequence) loading.value = false
  }
}

watch([() => props.path, size], () => {
  records.value = []
  page.value = pages.value = 1
  void loadPage(1)
}, { immediate: true })
defineExpose({ reload: () => loadPage(1), deleting })
const highlighted = useKolTarget('twitter', 'past', async (target) => {
  await loadPage(1, { locateId: target.record_id })
  return !failed.value && records.value.some(post => post.post_id === target.record_id)
}, target => props.cardId === target?.card_id)
watch(page, () => { highlighted.value = '' })

async function deletePosts(postId) {
  if (props.fetching || loading.value || deleting.value) return
  const confirmKey = postId ? 'delete_one_confirm' : 'delete_all_confirm'
  if (!window.confirm(tGlobal(pastKey + confirmKey, { id: postId }))) return
  deleting.value = true
  try {
    await api.delete(postId ? props.path + '/' + encodeURIComponent(postId) : props.path)
    await loadPage(postId ? page.value : 1)
  } catch (error) {
    const key = error?.response?.data?.detail === 'twitter_search_busy' ? 'busy' : 'delete_failed'
    window.alert(tGlobal(pastKey + key))
  } finally {
    deleting.value = false
  }
}

const selectPost = async id => {
  emit('select', id)
  try {
    await copyText(id)
  } catch {
    window.alert(tGlobal(pastKey + 'copy_failed'))
  }
}

async function download(postId, index, name) {
  const url = `${props.path}/${postId}/media/${index}`
  if (downloads.value.has(url)) return
  downloads.value.add(url)
  try {
    const { data } = await api.get(url, { responseType: 'blob', timeout: 120000 })
    const link = document.createElement('a')
    link.href = URL.createObjectURL(data)
    link.download = name
    link.click()
    setTimeout(() => URL.revokeObjectURL(link.href), 30000)
  } catch {
    window.alert(tGlobal('ui.app.text.twitter_monitor_media_download_failed'))
  } finally {
    downloads.value.delete(url)
  }
}
</script>

<template>
  <div class="past-table simple-scrollbar" :aria-busy="loading">
    <table>
      <colgroup>
        <col class="past-metadata-column" />
        <col />
        <col span="3" class="past-delete-column" />
        <col span="2" class="past-metadata-column" />
      </colgroup>
      <thead class="record-table-header">
        <tr>
          <th>{{ $t(pastKey + 'post_id') }}</th>
          <th>{{ $t(pastKey + 'text') }}</th>
          <th class="past-delete-cell">{{ $t(kolText + 'mark') }}</th>
          <th class="past-delete-cell">{{ $t('ui.app.text.monitor_record_link_header') }}</th>
          <th class="past-delete-cell">{{ $t(pastKey + 'delete_header') }}</th>
          <th>{{ $t(pastKey + 'content_type') }}</th>
          <th>{{ $t(pastKey + 'timestamp') }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-if="failed || !records.length">
          <td colspan="7" class="past-empty">
            <button v-if="failed" type="button" @click="loadPage(page)">{{ $t(pastKey + 'retry') }}</button>
            <template v-else>{{ $t(loading ? 'ui.app.text.loading' : pastKey + 'empty') }}</template>
          </td>
        </tr>
        <tr v-for="post in failed ? [] : records" :key="post.post_id"
          :class="{ 'kol-jump-highlight': highlighted === post.post_id }">
          <td>
            <button class="past-id" type="button" :title="$t(pastKey + 'copy')" @click="selectPost(post.post_id)">
              {{ post.post_id }}
            </button>
          </td>
          <td class="past-body">
            <button
              v-for="(item, index) in post.media"
              :key="index"
              class="past-file"
              type="button"
              :title="item.name"
              :aria-label="item.name"
              :disabled="downloads.has(path + '/' + post.post_id + '/media/' + index)"
              @click="download(post.post_id, index, item.name)"
            >
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true">
                <g v-if="item.kind === 'image'">
                  <rect x="3" y="3" width="18" height="18" rx="3" />
                  <circle cx="9" cy="9" r="2" />
                  <path d="m3 18 5-4 3 3 5-6 5 5" />
                </g>
                <g v-else-if="item.kind === 'video'">
                  <rect x="2" y="5" width="20" height="14" rx="3" />
                  <path d="m10 9 5 3-5 3Z" fill="currentColor" />
                </g>
                <path v-else-if="item.kind === 'audio'" d="M3 9v6m4-9v12m5-16v20m5-16v12m4-9v6" />
                <path v-else d="M5 2h9l5 5v15H5zM14 2v6h5M8 13h8M8 17h6" />
              </svg>
            </button><span>{{ post.text }}</span>
          </td>
          <td class="past-delete-cell">
            <KolMarkButton compact platform="twitter" tab="past" :card-id="cardId" :record-id="post.post_id"
              :time="post.created_at" :body="post.text" />
          </td>
          <td class="past-delete-cell">
            <MonitorRecordLink compact platform="twitter" :href="getTwitterPostLink(post.post_id)" />
          </td>
          <td class="past-delete-cell">
            <TrashButton
              :title="$t('ui.app.text.history_processes_delete_one')"
              :aria-label="$t('ui.app.text.history_processes_delete_one')"
              :disabled="fetching || loading || deleting"
              @click="deletePosts(post.post_id)"
            />
          </td>
          <td>{{ $t(pastKey + 'type_' + post.content_type) }}</td>
          <td>{{ formatDateTimeInAppTimeZone(post.created_at, { includeSeconds: true }) }}</td>
        </tr>
      </tbody>
    </table>
  </div>
  <AccountPagination v-if="pages > 1" :model-value="page" :total-pages="pages"
    @update:model-value="loadPage($event, { fromCache: true })" />
  <div class="past-delete-actions">
    <button type="button" class="twitter-monitor-capture__generate past-delete-all"
      :disabled="fetching || loading || deleting || failed || !records.length" @click="deletePosts()">
      {{ $t(pastKey + 'delete_all') }}
    </button>
  </div>
</template>

<style scoped src="../socialMedia/monitorPastRecords.css"></style>
<style scoped>
table { min-width: calc(var(--past-metadata-width) * 4 + 32ch + 24px); }
</style>
