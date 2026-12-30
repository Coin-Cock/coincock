<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import ConditionMultiSelect from '@/components/shared/ConditionMultiSelect.vue'
import CustomSelect from '@/components/shared/CustomSelect.vue'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import { orderEntryTitle as vOrderEntryTitle } from '@/directives/orderEntryTitle'
import { tGlobal } from '@/i18n'
import api from '@/services/api/client'
import PastTime from '../twitterMonitor/TwitterPastTime.vue'
import { getTwitterMonitorTooltipTokenSegments as segments } from '../twitterMonitor/twitterMonitorTooltipTokens'
import TelegramPastRecords from './TelegramPastRecords.vue'
import { useKolHistory } from '@/components/kolHistory/useKolHistory'

const props = defineProps({
  account: String,
  cards: Object,
  toolbar: Object,
  avatarUrls: { type: Object, default: () => ({}) },
})
const kol = useKolHistory()
const openedFromKol = kol?.target.value?.platform === 'telegram' && kol.target.value.tab === 'past'
const pastKey = 'ui.app.text.telegram_past_'
const base = '/telegram-monitor/past'
const publisher = ref('')
const venue = ref('')
const topics = ref(['all'])
const link = ref('')
const count = ref('')
const startTime = ref('')
const records = ref(null)
const status = ref({})
const pending = ref(false)
const busy = computed(() => !!status.value.busy || pending.value)
const path = computed(() => publisher.value ? base + '/' + encodeURIComponent(publisher.value) : '')
const choices = cards => cards.filter(card => !card.telegram_card_id.startsWith('telegram_monitor_card_pending_'))
  .map(card => ({ value: card.telegram_card_id, label: card.telegram_card_nickname || card.telegram_object_name }))
const users = computed(() => choices(props.cards.privateChats).map(option => {
  const avatarUrl = props.avatarUrls[option.value]
  return {
    ...option,
    avatarUrl,
    iconText: avatarUrl ? '' : option.label?.slice(0, 1),
  }
}))
const places = computed(() => choices([...props.cards.groups, ...props.cards.channels]))
const options = computed(() => {
  const group = props.cards.groups.find(card => card.telegram_card_id === venue.value)
  return [
    { id: 'all', label: tGlobal(pastKey + 'all'), dividerAfter: true },
    ...(group?.telegram_topics || []).map(topic => ({ id: topic.topic_id, label: topic.name })),
  ]
})

for (const [list, selection] of [[users, publisher], [places, venue]]) {
  watch(list, items => {
    if (!items.some(item => item.value === selection.value)) selection.value = items[0]?.value || ''
  }, { immediate: true })
}
watch([() => kol?.target.value, users], ([target, cards]) => {
  if (target?.platform !== 'telegram' || target.tab !== 'past') return
  if (!cards.some(card => card.value === target.card_id)) return kol.missingTarget(target)
  publisher.value = target.card_id
}, { immediate: true })
watch(venue, () => {
  topics.value = ['all']
  link.value = ''
}, { flush: 'sync' })
function toggle({ id }) {
  const current = topics.value.filter(item => item !== 'all')
  const selected = current.includes(id) ? current.filter(item => item !== id) : [...current, id]
  topics.value = id === 'all' || !selected.length || selected.length === options.value.length - 1
    ? ['all'] : selected
}

let timer
let sequence = 0
function schedule() {
  clearTimeout(timer)
  timer = setTimeout(() => update(), 1200)
}
async function update(action, query) {
  const id = ++sequence
  clearTimeout(timer)
  pending.value = Boolean(action)
  try {
    const { data } = action ? await api.post(action === 'start' ? base : base + action, query) : await api.get(base)
    if (id !== sequence) return
    if (data.busy && data.job !== status.value.job && !openedFromKol) {
      publisher.value = data.publisher
      venue.value = data.venue
      topics.value = data.topics.length ? data.topics : ['all']
    }
    if (data.publisher === publisher.value && data.job && status.value.job === data.job &&
      (status.value.added !== data.added || (status.value.busy && !data.busy))) void records.value?.reload()
    status.value = data
    if (data.busy) schedule()
  } catch (error) {
    if (id !== sequence) return
    const issue = error.response?.data?.detail
    const key = ['invalid_link', 'wrong_chat', 'invalid_time', 'invalid_card', 'busy'].includes(issue)
      ? issue : 'failed'
    if (action) window.alert(tGlobal(pastKey + key))
    schedule()
  } finally {
    if (id === sequence) pending.value = false
  }
}
void update()
onBeforeUnmount(() => { sequence++; clearTimeout(timer) })

function search() {
  if (status.value.busy) {
    if (window.confirm(tGlobal(pastKey + 'stop'))) void update('/stop/' + status.value.job)
    return
  }
  const amount = count.value === '' ? 100 : Number(count.value)
  if (!/^\d*$/.test(count.value) || amount < 1 || amount > 2147483647) {
    return window.alert(tGlobal(pastKey + 'invalid_count'))
  }
  if (startTime.value === null || (startTime.value && Date.parse(startTime.value) >= Date.now())) {
    return window.alert(tGlobal(pastKey + 'invalid_time'))
  }
  void update('start', {
    account: props.account, publisher: publisher.value, venue: venue.value,
    topics: topics.value.includes('all') ? [] : topics.value,
    link: link.value, since: startTime.value || null, count: amount,
  })
}
</script>

<template>
  <Teleport v-if="toolbar" :to="toolbar">
    <div class="past-group">
      {{ $t('ui.app.text.twitter_monitor_rule_publisher') }}
      <CustomSelect v-model="publisher" class="past-types past-publisher-select"
        :options="users" :disabled="busy || records?.deleting" />
    </div>
  </Teleport>
  <section v-order-entry-title class="trade-panel monitor-archive-record-panel past-panel">
    <div class="past-query">
      <label class="past-group">
        <span>{{ $t(pastKey + 'from') }}</span>
        <input v-model.trim="link" class="past-boundary" type="text"
          :placeholder="$t(pastKey + 'boundary')" :disabled="busy" />
        <span>{{ $t(pastKey + 'boundary_suffix') }}</span>
      </label>
      <div class="past-group">
        <label class="past-group">
          {{ $t(pastKey + 'earlier') }}
          <span class="past-count">
            <input v-model.trim="count" inputmode="numeric" type="text" placeholder="100" :disabled="busy" />
            <span>{{ $t(pastKey + 'unit') }}</span>
          </span>
        </label>
        <span>{{ $t(pastKey + 'count_suffix') }}</span>
        <InfoIcon width="400px">
          <div class="tt-desc past-info">
            <span v-for="(part, i) in segments($t(pastKey + 'count_hint'))" :key="i"
              :class="{ 'twitter-monitor-tooltip-token': part.type === 'token' }">{{ part.text }}</span>
          </div>
        </InfoIcon>
        <span class="past-comma">{{ $t(pastKey + 'clause_comma') }}</span>
      </div>
      <div class="past-group">
        {{ $t(pastKey + 'since') }}
        <PastTime v-model="startTime" :disabled="busy" />
        <InfoIcon width="440px">
          <div class="tt-desc past-info">
            <span v-for="(part, i) in segments($t(pastKey + 'time_hint'))" :key="i"
              :class="{ 'twitter-monitor-tooltip-token': part.type === 'token' }">{{ part.text }}</span>
          </div>
        </InfoIcon>
        <span class="past-comma">{{ $t(pastKey + 'clause_comma') }}</span>
      </div>
      <div class="past-group past-scope">
        <i18n-t :keypath="pastKey + 'scope'" tag="span" scope="global">
          <template #scope><strong>{{ $t(pastKey + 'scope_name') }}</strong></template>
        </i18n-t>
        <CustomSelect v-model="venue" class="past-types past-venue-select" :options="places" :disabled="busy" />
        <span v-if="options.length > 1">{{ $t(pastKey + 'under') }}</span>
        <ConditionMultiSelect v-if="options.length > 1"
          class="past-types past-topic-select"
          :options="options"
          :selected-ids="topics"
          selection-separator=", "
          :disabled="busy"
          @toggle-item="toggle"
        />
        <button type="button" class="twitter-monitor-capture__generate past-fetch-trigger"
          :class="{ 'is-fetching': status.busy }"
          :disabled="pending || (!status.busy && (!account || !publisher || !venue || records?.deleting))"
          @click="search">{{ $t(pastKey + (status.busy ? 'running' : 'fetch')) }}</button>
      </div>
    </div>
    <div v-if="status.job && status.publisher === publisher" class="past-status" role="status">
      {{ $t(pastKey + 'result', { received: status.received, added: status.added }) }}
      <span v-if="status.issue">{{ $t(pastKey + status.issue) }}</span>
    </div>
    <TelegramPastRecords ref="records" :path="path" :card-id="publisher" :fetching="busy" />
  </section>
</template>

<style scoped src="../twitterMonitor/twitter-monitor-tooltip-tokens.css"></style>
<style scoped src="../socialMedia/monitorPastForm.css"></style>
<style scoped>
.past-boundary { width: 345px; }
.past-venue-select,
.past-topic-select { width: 138px; }
.past-count:lang(en) input { width: 126px; padding-right: 68px; }
.is-fetching, .is-fetching:hover:not(:disabled) {
  background: color-mix(in srgb, var(--accent-red) 14%, var(--bg-card));
  color: var(--accent-red);
  border-color: var(--accent-red);
}
</style>
