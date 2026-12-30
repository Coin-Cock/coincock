<script setup>
import { computed, onBeforeUnmount, reactive, ref } from 'vue'
import ConditionMultiSelect from '@/components/shared/ConditionMultiSelect.vue'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import FloatingTooltip from '@/components/shared/FloatingTooltip.vue'
import { orderEntryTitle as vOrderEntryTitle } from '@/directives/orderEntryTitle'
import { tGlobal } from '@/i18n'
import TwitterPastTime from './TwitterPastTime.vue'
import TwitterPastRecords from './TwitterPastRecords.vue'
import { twitterContentModeOptions, getTwitterContentModeLabel, toggleTwitterFilteredMode } from './twitterContentModes'
import { getTwitterMonitorTooltipTokenSegments as segments } from './twitterMonitorTooltipTokens'
import { confirmPastSearch, fetchPastPages, pastError, pastKey } from './twitterPastPosts'

const props = defineProps({ publisher: Object, path: String, balance: Object, selectedAccountId: String })
const records = ref(null)
const untilId = ref('')
const count = ref('')
const startTime = ref('')
const modes = ref(['all'])
const options = computed(() => twitterContentModeOptions.map(({ id }) => ({
  id, label: getTwitterContentModeLabel(id), dividerAfter: id === 'all',
})))
const busy = ref(false)
defineExpose({ busy })
const progress = reactive({ received: 0, added: 0, issue: '', started: false })
const controller = new AbortController()
onBeforeUnmount(() => controller.abort())

function toggle({ id }) {
  const next = toggleTwitterFilteredMode(modes.value, id)
  if (next === null) return
  modes.value = next.length ? next : ['all']
}

function search() {
  if (!props.selectedAccountId || busy.value || records.value?.deleting) return
  const amount = count.value === '' ? 10 : Number(count.value)
  if (!/^\d*$/.test(count.value) || !Number.isSafeInteger(amount) || amount < 10) {
    return window.alert(tGlobal(pastKey + 'invalid_count'))
  }
  if (untilId.value && !/^[1-9]\d{0,18}$/.test(untilId.value)) {
    return window.alert(tGlobal(pastKey + 'invalid_id'))
  }
  if (startTime.value === null || (startTime.value && Date.parse(startTime.value) >= Date.now())) {
    return window.alert(tGlobal(pastKey + 'invalid_time'))
  }
  if (!startTime.value && !props.publisher.twitter_user_created_at) {
    return window.alert(tGlobal(pastKey + 'creation_missing'))
  }
  const query = {
    accountId: props.selectedAccountId,
    username: props.publisher.twitter_username,
    user_id: props.publisher.twitter_user_id,
    count: amount,
    modes: modes.value,
    start_time: startTime.value || null,
    until_id: untilId.value || null,
  }
  if (!confirmPastSearch(query, props.balance?.getBalance())) return
  if (query.modes.includes('all')) query.modes = options.value.slice(1).map(item => item.id)
  void runSearch(query)
}

async function runSearch(query) {
  busy.value = true
  Object.assign(progress, { received: 0, added: 0, issue: '', started: true })
  try {
    await fetchPastPages(props.path, query, progress, controller.signal)
  } catch (error) {
    progress.issue = pastError(error)
  } finally {
    if (!controller.signal.aborted) {
      await records.value?.reload()
      busy.value = false
      void props.balance?.refresh()
    }
  }
}
</script>

<template>
  <section v-order-entry-title class="trade-panel monitor-archive-record-panel past-panel">
    <div class="past-query">
      <label class="past-group">
        <span>{{ $t(pastKey + 'from') }}</span>
        <input v-model.trim="untilId" inputmode="numeric" class="past-boundary" type="text"
          :placeholder="$t(pastKey + 'boundary')" :disabled="busy" />
        <span>{{ $t(pastKey + 'boundary_suffix') }}</span>
      </label>
      <div class="past-group">
        <label class="past-group">
          {{ $t(pastKey + 'earlier') }}
          <span class="past-count">
            <input v-model.trim="count" inputmode="numeric" type="text" placeholder="10" :disabled="busy" />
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
        <TwitterPastTime v-model="startTime" :disabled="busy" />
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
        <ConditionMultiSelect
          class="past-types"
          :options="options"
          :selected-ids="modes"
          selection-separator=", "
          :disabled="busy"
          @toggle-item="toggle"
        />
        <FloatingTooltip placement="top" align="right" width="460px" trigger-class="past-fetch-trigger">
          <button type="button" class="twitter-monitor-capture__generate"
            :disabled="!selectedAccountId || busy || records?.deleting || !balance || balance.isLoading()" @click="search">
            {{ $t(pastKey + (busy ? 'running' : 'fetch')) }}
          </button>
          <template #content>
            <div class="tt-desc past-info">
              <span v-for="(part, i) in segments($t(pastKey + 'fetch_hint'))" :key="i"
                :class="{ 'twitter-monitor-tooltip-token': part.type === 'token' }">{{ part.text }}</span>
            </div>
          </template>
        </FloatingTooltip>
      </div>
    </div>
    <div v-if="progress.started" class="past-status" role="status">
      {{ $t(pastKey + 'result', { received: progress.received, added: progress.added }) }}
      <span v-if="progress.issue">{{ $t(pastKey + progress.issue) }}</span>
    </div>
    <TwitterPastRecords ref="records" :path="path" :card-id="publisher.twitter_card_id" :fetching="busy" @select="untilId = $event" />
  </section>
</template>

<style scoped src="./twitter-monitor-tooltip-tokens.css"></style>
<style scoped src="../socialMedia/monitorPastForm.css"></style>
