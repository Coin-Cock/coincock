<script setup>
import { computed, nextTick, onScopeDispose, ref, watch } from 'vue'
import AccountPagination from '@/components/account/AccountPagination.vue'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import InlineEditActions from '@/components/shared/InlineEditActions.vue'
import TooltipJumpButton from '@/components/shared/TooltipJumpButton.vue'
import TrashButton from '@/components/shared/TrashButton.vue'
import TaskCardDetailPMMarketCopyButton from '@/components/tasks/TaskCard_Parts/TaskCard_StrategyDetails/TaskCard_Detail_PMMarketCopyButton.vue'
import { parsePmCentsNumber } from '@/components/strategies/predictionMarket/pmShared'
import { kolCallsPageSize } from '@/composables/user/useSocialMonitorRecordPageSize'
import { useSocialRecordPageWindow } from '@/composables/socialMedia/useSocialRecordPageWindow'
import { useSidebarNavigation } from '@/composables/app/useSidebarNavigation'
import api from '@/services/api/client'
import { tGlobal } from '@/i18n'
import { formatDateTimeInAppTimeZone } from '@/utils/appDateTime'
import { kolText, useKolHistory } from './useKolHistory'
import { benefitsFromRise, compareKolPrices, formatKolPrice } from './kolCallPriceDisplay'
import KolLatestPrice from './KolLatestPrice.vue'
import { useKolLatestPrices } from './useKolLatestPrices'

const props = defineProps({ path: { type: String, required: true }, alias: String })
const kol = useKolHistory()
const { activeNavId } = useSidebarNavigation()
const latestPrices = useKolLatestPrices(() => props.path)
const { enabled: showLatest, latest, updating: updatingLatest } = latestPrices
const records = ref([])
const page = ref(1)
const pages = ref(1)
const loading = ref(false)
const failed = ref(false)
const dots = ref(1)
const editingId = ref(null)
const editor = ref(null)
const draftPrice = ref('')
const savingPrice = ref(false)
const deleting = ref(false)
const deleteDisabled = computed(() => deleting.value || loading.value || savingPrice.value || failed.value)
const columns = computed(() => [
  'asset', 'call_direction', ...(showLatest.value ? ['latest_price'] : []),
  'price', 'strength_column', 'mark', 'delete_header', 'time', 'price_provider',
])
const compactColumns = ['strength_column', 'mark', 'delete_header']
const size = kolCallsPageSize.size
const pageWindow = useSocialRecordPageWindow({
  page, pages,
  async fetchPage(next, { locateId, signal }) {
    const { data } = await api.get(props.path, { signal, params: { page: next, page_size: size.value, locate_id: locateId } })
    if (!Array.isArray(data?.records)) throw new TypeError('Invalid shill record page')
    return data
  },
})
let sequence = 0
let poll
let disposed = false
let latestRefreshPending = false
const animation = setInterval(() => { dots.value = dots.value % 3 + 1 }, 400)

async function loadPage(next, { quiet = false, locateId, updateLatest = !quiet, fromCache = false } = {}) {
  if (disposed) return
  const request = ++sequence
  clearTimeout(poll)
  if (!quiet) {
    loading.value = true
    failed.value = false
  }
  if (updateLatest) {
    latestRefreshPending = true
    latestPrices.cancel({ clear: true })
  }
  try {
    const data = await pageWindow.read(next, { locateId, fromCache, reset: !quiet && !fromCache })
    if (request !== sequence) return
    const changedPage = page.value !== data.page
    records.value = data.records
    page.value = data.page
    pages.value = data.pages
    pageWindow.accept(data, { prefetch: !quiet || changedPage })
    if (latestRefreshPending || changedPage) {
      latestRefreshPending = false
      refreshLatest({ clear: true })
    }
  } catch {
    if (request === sequence && !quiet) failed.value = true
  } finally {
    if (request === sequence) {
      loading.value = false
      if (!failed.value && records.value.some(row => row.price_state === 'pending')) {
        poll = setTimeout(() => loadPage(page.value, { quiet: true }), 2000)
      }
    }
  }
}

watch([() => props.path, size], () => { editingId.value = null; void loadPage(1) }, { immediate: true })
watch(page, () => { editingId.value = null })
watch(activeNavId, (nav) => {
  if (nav === 'social-media-monitor') requestLatestRefresh()
  else latestPrices.cancel({ clear: true })
})
onScopeDispose(() => { disposed = true; sequence++; clearTimeout(poll); clearInterval(animation) })
defineExpose({ reload: id => loadPage(1, { locateId: id, updateLatest: false }) })

function refreshLatest(options) {
  if (activeNavId.value === 'social-media-monitor' && !failed.value) {
    void latestPrices.update(records.value, options)
  }
}

function requestLatestRefresh() {
  if (loading.value) latestRefreshPending = true
  else refreshLatest({ clear: true })
}

function toggleLatest() {
  showLatest.value = !showLatest.value
  if (showLatest.value) requestLatestRefresh()
}

function directionKey(row) {
  return row.market === 'FUTURES' ? `${row.action}_${row.side}`.toLowerCase() : row.action.toLowerCase()
}

function directionParts(row) {
  return [
    row.market === 'FUTURES' ? tGlobal(kolText + row.action.toLowerCase()) : '',
    tGlobal(kolText + directionKey(row)),
    row.market === 'PM' ? tGlobal(kolText + row.side.toLowerCase()) : '',
  ]
}

function marketCopyTask(row) {
  return {
    provider_id: row.prediction_provider,
    original_event_identifier: row.identifier,
    token_id: row.token_id,
  }
}

function priceLabel(row) {
  if (row.price_state === 'pending') return tGlobal(kolText + 'fetching') + '.'.repeat(dots.value)
  if (row.price === null) return tGlobal(kolText + 'unavailable')
  return formatKolPrice(row.price, row.market)
}

async function editPrice(row) {
  if (savingPrice.value || deleting.value) return
  editingId.value = row.id
  draftPrice.value = ''
  await nextTick()
  editor.value?.[0]?.focus()
}

function validPrice(row) {
  const price = draftPrice.value.trim()
  if (!/^(?:\d{1,20}(?:\.\d{1,16})?|\.\d{1,16})$/.test(price)) return false
  if (row.market === 'PM') {
    return parsePmCentsNumber(price, { allowZero: true, allowHundred: true }) !== null
  }
  return Number(price) > 0
}

async function savePrice(row) {
  if (savingPrice.value || deleting.value || !validPrice(row)) return
  const confirmKey = 'price_confirm_' + row.price_state
  if (!window.confirm(tGlobal(kolText + confirmKey))) return
  savingPrice.value = true
  try {
    const { data } = await api.put(`${props.path}/${row.id}/price`, {
      price: draftPrice.value.trim(), expected_state: row.price_state, expected_price: row.price,
    })
    if (disposed) return
    sequence++
    records.value = records.value.map(item => item.id === row.id ? { ...item, ...data } : item)
    editingId.value = null
    await loadPage(page.value, { updateLatest: false })
  } catch (error) {
    if (disposed) return
    if (error.response?.status === 409) {
      await loadPage(page.value, { updateLatest: false })
      window.alert(tGlobal(kolText + 'price_changed'))
    } else {
      window.alert(tGlobal(kolText + 'failed'))
    }
  } finally {
    savingPrice.value = false
  }
}

async function deleteCalls(row) {
  if (deleteDisabled.value) return
  const confirmKey = row ? 'delete_call_confirm' : 'delete_all_calls_confirm'
  if (!window.confirm(tGlobal(kolText + confirmKey))) return

  deleting.value = true
  try {
    await api.delete(row ? `${props.path}/${row.id}` : props.path)
    if (!disposed) {
      records.value = row ? records.value.filter(item => item.id !== row.id) : []
      editingId.value = null
    }
    await loadPage(row ? page.value : 1, { updateLatest: false })
  } catch {
    if (!disposed) window.alert(tGlobal(kolText + 'delete_calls_failed'))
  } finally {
    deleting.value = false
  }
}
</script>

<template>
  <section class="trade-panel kol-records">
    <div class="kol-records__actions">
        <button type="button" class="smart-btn smart-btn-unified" :class="{ active: showLatest }"
          :aria-pressed="showLatest" @click="toggleLatest">{{ $t(kolText + 'show_latest_price') }}</button>
        <button v-if="showLatest" type="button" class="smart-btn smart-btn-unified"
          :disabled="loading || updatingLatest || failed || !records.length"
          @click="refreshLatest()">{{ $t(kolText + 'refresh_latest_price') }}</button>
    </div>
    <div class="past-table simple-scrollbar" :aria-busy="loading">
      <table :class="{ 'kol-records__table--latest': showLatest }">
        <colgroup>
          <col v-for="column in columns" :key="column"
            :class="{
              'kol-records__col--compact': compactColumns.includes(column),
              'kol-records__col--time': column === 'time',
            }" />
        </colgroup>
        <thead class="record-table-header">
          <tr>
            <th v-for="column in columns" :key="column" :class="{ 'kol-centered': compactColumns.includes(column) }">
              <div v-if="column === 'price_provider'" class="kol-price-provider-heading">
                <span>{{ $t(kolText + column) }}</span>
                <InfoIcon width="360px" tabindex="0" :aria-label="$t(kolText + 'price_provider_lookup_title')"
                  :title="$t(kolText + 'price_provider_lookup_title')">
                  <div class="tt-item">{{ $t(kolText + 'price_provider_lookup_order') }}</div>
                  <div class="tt-desc">{{ $t(kolText + 'price_provider_lookup_prediction') }}</div>
                </InfoIcon>
              </div>
              <div v-else-if="column === 'latest_price'" class="kol-price-provider-heading">
                <span>{{ $t(kolText + column) }}</span>
                <InfoIcon tabindex="0" :aria-label="$t(kolText + 'latest_price_hint')">
                  <div class="tt-desc">{{ $t(kolText + 'latest_price_hint') }}</div>
                </InfoIcon>
              </div>
              <template v-else>{{ $t(kolText + column) }}</template>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in failed ? [] : records" :key="row.id">
            <td class="kol-asset">
              <div v-if="row.market === 'PM'" class="kol-asset__market">
                <TaskCardDetailPMMarketCopyButton :task="marketCopyTask(row)" />
                <span>{{ row.market_question }}</span>
              </div>
              <template v-else>{{ row.base + (row.market === 'FUTURES' ? '-' : '/') + row.quote }}</template>
            </td>
            <td>
              <template v-if="row.market === 'FUTURES'">{{ $t(kolText + row.action.toLowerCase()) }}-</template>
              <span :class="benefitsFromRise(row) ? 'kol-bull' : 'kol-bear'">
                {{ $t(kolText + directionKey(row)) }}
              </span>
              <template v-if="row.market === 'PM'">-<span :class="row.side === 'YES' ? 'kol-yes' : 'kol-no'">{{ $t(kolText + row.side.toLowerCase()) }}</span></template>
            </td>
            <td v-if="showLatest">
              <KolLatestPrice :row="row" :price="latest[row.id]" :updating="updatingLatest"
                :performance="compareKolPrices(row, latest[row.id])" :direction="directionParts(row)"
                :alias="alias" />
            </td>
            <td>
              <div v-if="editingId === row.id" class="kol-price-editor">
                <div class="input-wrapper suffix-input settings-inline-input-shell">
                  <input ref="editor" v-model="draftPrice" type="text" class="no-border" inputmode="decimal"
                    :aria-label="$t(kolText + 'price')" :disabled="savingPrice || deleting"
                    @keydown.esc="!savingPrice && (editingId = null)" />
                  <span v-if="row.market === 'PM'" class="suffix settings-inline-input-shell__suffix">
                    {{ $t('ui.app.text.prediction_markets_cent_symbol') }}
                  </span>
                </div>
                <InlineEditActions confirm-first :confirm-label="$t(kolText + 'save')" :cancel-label="$t(kolText + 'cancel')"
                  :confirm-disabled="savingPrice || deleting || !validPrice(row)" :cancel-disabled="savingPrice"
                  @confirm="savePrice(row)" @cancel="editingId = null" />
              </div>
              <button v-else type="button" class="past-id kol-price-button" :title="$t(kolText + 'edit_price')"
                @click="editPrice(row)">{{ priceLabel(row) }}</button>
            </td>
            <td class="kol-centered">
              <span class="kol-strength" :class="'kol-strength-' + row.strength">{{ $t(kolText + row.strength) }}</span>
            </td>
            <td class="kol-centered">
              <TooltipJumpButton v-if="row.source" class="kol-source-button"
                :label="$t(kolText + 'open_source')" :title="$t(kolText + 'open_source')"
                @click="kol.navigate(row.source)" />
              <template v-else>--</template>
            </td>
            <td class="kol-centered">
              <TrashButton :title="$t(kolText + 'delete_call')" :aria-label="$t(kolText + 'delete_call')"
                :disabled="deleteDisabled" @click="deleteCalls(row)" />
            </td>
            <td>{{ formatDateTimeInAppTimeZone(row.called_at, { includeSeconds: false }) }}</td>
            <td>
              {{ row.price_state === 'manual' ? $t(kolText + 'manual_price')
                : row.price_provider || '--' }}
            </td>
          </tr>
        </tbody>
      </table>
      <div v-if="failed || !records.length" class="past-empty kol-records__state" role="status">
        <button v-if="failed" type="button" @click="loadPage(page)">{{ $t('ui.app.text.twitter_past_retry') }}</button>
        <template v-else>{{ $t(loading ? 'ui.app.text.loading' : kolText + 'empty') }}</template>
      </div>
    </div>
    <div class="past-delete-actions">
      <button type="button" class="twitter-monitor-capture__generate past-delete-all"
        :disabled="deleteDisabled || !records.length" @click="deleteCalls()">
        {{ $t(kolText + 'delete_all_calls') }}
      </button>
    </div>
    <AccountPagination v-if="pages > 1" :model-value="page" :total-pages="pages"
      @update:model-value="loadPage($event, { fromCache: true })" />
  </section>
</template>

<style scoped src="../twitterMonitor/twitterCapture.css"></style>
<style scoped src="../socialMedia/monitorPastRecords.css"></style>
<style scoped>
.kol-records { display: grid; min-width: 0; gap: 12px; padding: 16px; }
.kol-records__actions { display: flex; justify-content: space-between; gap: 8px; }
.past-table {
  --kol-records-surface: color-mix(in srgb, var(--bg-body) 60%, black);
  background: var(--kol-records-surface);
}
:global([data-theme='light']) .past-table { --kol-records-surface: var(--bg-input); }
.past-table table { width: 90%; min-width: 702px; }
.past-table col { width: calc(100% * 4 / 27); }
.past-table .kol-records__col--compact { width: calc(100% * 2 / 27); }
.past-table .kol-records__col--time { width: calc(100% * 5 / 27); }
.past-table .kol-records__table--latest { width: 100%; min-width: 806px; }
.kol-records__table--latest col { width: calc(100% * 4 / 31); }
.past-table .kol-records__table--latest .kol-records__col--compact { width: calc(100% * 2 / 31); }
.past-table .kol-records__table--latest .kol-records__col--time { width: calc(100% * 5 / 31); }
.kol-records__state { position: sticky; inset-inline-start: 0; min-height: 68px; color: var(--text-secondary); font-size: 12px; }
.past-table th, .past-table td { vertical-align: middle; }
.past-table .kol-centered { padding-inline: 5px; text-align: center; }
.kol-price-provider-heading { display: flex; align-items: center; gap: 4px; }
.kol-asset { color: var(--text-primary); }
.kol-asset__market { display: flex; align-items: baseline; white-space: normal; overflow-wrap: anywhere; }
.kol-price-editor {
  position: relative;
  z-index: 0;
  display: flex;
  align-items: center;
  gap: 9px;
  margin-inline-end: -24px;
  background: var(--kol-records-surface);
}
.kol-price-editor .input-wrapper {
  flex: 1 1 0;
  min-width: 0;
  height: 20.8px;
  min-height: 20.8px;
  padding: 0 4px 0 6px;
}
.kol-price-editor input { min-width: 0; width: 100%; }
.kol-price-editor :deep(.inline-edit-actions) { flex: none; gap: 4px; }
.kol-price-editor :deep(.inline-edit-actions__button) { width: 14px; padding: 0; }
.kol-price-editor :deep(.inline-edit-actions__button svg) { width: 14px; height: 14px; }
.kol-price-editor :deep(.inline-edit-actions__button--confirm path) {
  d: path("M3.2 9.4 7.2 13.4 14.8 4.6");
}
.past-table .kol-price-button {
  color: var(--text-primary);
  background-image: repeating-linear-gradient(to right, currentColor 0 4px, transparent 4px 6px);
  background-size: 100% 1px;
  background-position: left bottom;
  background-repeat: no-repeat;
}
.past-table .kol-source-button { color: var(--text-secondary); }
.past-table .kol-price-button:hover,
.past-table .kol-source-button:hover { color: var(--accent-gold); }
.past-table .kol-source-button:focus-visible { outline: 1px solid currentColor; }
</style>
