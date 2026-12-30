<script setup>
import { ref, watch } from 'vue'
import AccountPagination from '@/components/account/AccountPagination.vue'
import TrashButton from '@/components/shared/TrashButton.vue'
import { formatDateTimeInAppTimeZone } from '@/utils/appDateTime'
import api from '@/services/api/client'
import { tGlobal } from '@/i18n'
import KolMarkButton from '@/components/kolHistory/KolMarkButton.vue'
import MonitorRecordLink from '@/components/socialMedia/MonitorRecordLink.vue'
import { getTelegramMessageLink } from '@/components/socialMedia/monitorRecordLinks'
import { useSocialRecordPageWindow } from '@/composables/socialMedia/useSocialRecordPageWindow'
import { telegramPastMessagesPageSize } from '@/composables/user/useSocialMonitorRecordPageSize'
import { kolText, useKolTarget } from '@/components/kolHistory/useKolHistory'

const props = defineProps({ path: { type: String, required: true }, cardId: String, fetching: Boolean })
const pastKey = 'ui.app.text.telegram_past_'
const records = ref([])
const page = ref(1)
const pages = ref(1)
const loading = ref(false)
const failed = ref(false)
const deleting = ref(false)
const size = telegramPastMessagesPageSize.size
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
  if (props.path) void loadPage(1)
  else {
    sequence++
    pageWindow.clear()
    loading.value = failed.value = false
  }
}, { immediate: true })
defineExpose({ reload: () => loadPage(1), deleting })
const recordKey = row => row.chat_id + '/' + row.message_id
const highlighted = useKolTarget('telegram', 'past', async (target) => {
  await loadPage(1, { locateId: target.record_id })
  return !failed.value && records.value.some(row => recordKey(row) === target.record_id)
}, target => props.cardId === target?.card_id)
watch([page, () => props.path], () => { highlighted.value = '' })

async function deleteMessages(row) {
  if (props.fetching || loading.value || deleting.value) return
  const confirmKey = row ? 'delete_one_confirm' : 'delete_all_confirm'
  if (!window.confirm(tGlobal(pastKey + confirmKey, { id: row?.message_id }))) return
  deleting.value = true
  try {
    await api.delete(row ? `${props.path}/${row.chat_id}/${row.message_id}` : props.path)
    await loadPage(row ? page.value : 1)
  } catch (error) {
    const key = error?.response?.data?.detail === 'busy' ? 'busy' : 'delete_failed'
    window.alert(tGlobal(pastKey + key))
  } finally {
    deleting.value = false
  }
}

</script>

<template>
  <div class="past-table simple-scrollbar" :aria-busy="loading">
    <table>
      <colgroup>
        <col span="3" />
        <col class="telegram-past-column--text" />
        <col span="3" class="telegram-past-column--compact" />
        <col span="2" />
      </colgroup>
      <thead class="record-table-header">
        <tr>
          <th v-for="key in ['chat_id','topic_id','message_id','text','mark','link','delete_header','venue','timestamp']"
            :key="key" :class="{ 'past-delete-cell': ['mark', 'link', 'delete_header'].includes(key) }">
            {{ $t(key === 'mark' ? kolText + key : key === 'link' ? 'ui.app.text.monitor_record_link_header' : pastKey + key) }}
          </th>
        </tr>
      </thead>
      <tbody>
        <tr v-if="failed || !records.length">
          <td colspan="9" class="past-empty">
            <button v-if="failed" type="button" @click="loadPage(page)">{{ $t('ui.app.text.twitter_past_retry') }}</button>
            <template v-else>{{ $t(loading ? 'ui.app.text.loading' : pastKey + 'empty') }}</template>
          </td>
        </tr>
        <tr v-for="row in failed ? [] : records" :key="recordKey(row)"
          :class="{ 'kol-jump-highlight': highlighted === recordKey(row) }">
          <td>{{ row.chat_id }}</td>
          <td>{{ row.topic_id ?? '--' }}</td>
          <td>{{ row.message_id }}</td>
          <td class="past-body"><span>{{ row.text || $t(pastKey + 'no_text') }}</span></td>
          <td class="past-delete-cell">
            <KolMarkButton compact platform="telegram" tab="past" :card-id="cardId" :record-id="recordKey(row)"
              :time="row.created_at" :body="row.text" />
          </td>
          <td class="past-delete-cell">
            <MonitorRecordLink compact platform="telegram" :href="getTelegramMessageLink(row.chat_id, row.message_id, row.topic_id)" />
          </td>
          <td class="past-delete-cell">
            <TrashButton :title="$t('ui.app.text.history_processes_delete_one')"
              :aria-label="$t('ui.app.text.history_processes_delete_one')"
              :disabled="fetching || loading || deleting" @click="deleteMessages(row)" />
          </td>
          <td>{{ row.venue }}</td>
          <td>{{ formatDateTimeInAppTimeZone(row.created_at, { includeSeconds: true }) }}</td>
        </tr>
      </tbody>
    </table>
  </div>
  <AccountPagination v-if="pages > 1" :model-value="page" :total-pages="pages"
    @update:model-value="loadPage($event, { fromCache: true })" />
  <div class="past-delete-actions">
    <button type="button" class="twitter-monitor-capture__generate past-delete-all"
      :disabled="fetching || loading || deleting || failed || !records.length" @click="deleteMessages()">
      {{ $t(pastKey + 'delete_all') }}
    </button>
  </div>
</template>

<style scoped src="../socialMedia/monitorPastRecords.css"></style>
<style scoped>
table {
  --telegram-past-column-unit: calc(100% / 17);
  min-width: 844px;
}
col { width: calc(var(--telegram-past-column-unit) * 2); }
.telegram-past-column--text { width: calc(var(--telegram-past-column-unit) * 4); }
.telegram-past-column--compact { width: var(--telegram-past-column-unit); }
</style>
