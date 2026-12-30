<script setup>
import { computed, onScopeDispose, provide, ref, watch } from 'vue'
import api from '@/services/api/client'
import { tGlobal } from '@/i18n'
import KolProfile from './KolProfile.vue'
import KolCallDetails from './KolCallDetails.vue'
import KolCallRecords from './KolCallRecords.vue'
import KolStats from './KolStats.vue'
import { kolPath, kolTabs, kolText, useKolHistory } from './useKolHistory'

const { profiles, selected, tab, selectProfile, refresh, failed, loading } = useKolHistory()
const profile = computed(() => profiles.value.find(item => item.id === selected.value))
const records = ref(null)
const busy = ref(false)
const avatars = ref({})
provide('kolChartIdentity', computed(() => ({
  avatar: avatars.value[selected.value],
  initial: (profile.value?.alias || selected.value).slice(0, 1).toUpperCase(),
})))
const requests = new Map()
let disposed = false

async function reloadAvatar(id) {
  const request = Symbol()
  requests.set(id, request)
  const replace = (url) => {
    if (disposed || requests.get(id) !== request) return
    if (avatars.value[id]) URL.revokeObjectURL(avatars.value[id])
    avatars.value[id] = url ? URL.createObjectURL(url) : ''
  }
  try {
    const { data } = await api.get(`${kolPath}/${id}/avatar`, { responseType: 'blob' })
    replace(data)
  } catch {
    replace(null)
  }
}

watch(profiles, (next) => {
  const ids = new Set(next.filter(item => item.has_avatar).map(item => item.id))
  for (const [id] of requests) {
    if (ids.has(id)) continue
    requests.delete(id)
    if (avatars.value[id]) URL.revokeObjectURL(avatars.value[id])
    delete avatars.value[id]
  }
  for (const id of ids) if (!requests.has(id)) void reloadAvatar(id)
}, { immediate: true })

onScopeDispose(() => {
  disposed = true
  Object.values(avatars.value).filter(Boolean).forEach(url => URL.revokeObjectURL(url))
})

async function create() {
  busy.value = true
  try {
    const { data } = await api.post(kolPath)
    await refresh()
    selectProfile(data.id)
    tab.value = 'profile'
  } catch {
    window.alert(tGlobal(kolText + 'failed'))
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section class="kol-history">
    <section class="trade-panel telegram-monitor-page__workspace"
      :class="{ 'social-monitor-order-panel': tab === 'detail' }">
      <div class="telegram-monitor-account-panel">
        <div class="form-item account-header telegram-monitor-account-panel__header">
          <div class="account-selector-group full-width telegram-monitor-account-selector" :aria-label="$t(kolText + 'title')">
            <button v-for="item in profiles" :key="item.id" type="button"
              class="account-radio-label telegram-monitor-account-selector__chip kol-pill"
              :aria-pressed="item.id === selected" @click="selectProfile(item.id)">
              <span class="kol-thumb">
                <img v-if="avatars[item.id]" :src="avatars[item.id]" alt="" />
                <span v-else>{{ (item.alias || item.id).slice(0, 1).toUpperCase() }}</span>
              </span>
              <span class="kol-pill__label">{{ item.alias || $t(kolText + 'unnamed') }}</span>
            </button>
            <button type="button" class="account-radio-label telegram-monitor-account-selector__chip kol-pill kol-pill--add"
              :disabled="busy || loading" @click="create">
              <svg class="kol-pill__outline" aria-hidden="true">
                <rect width="100%" height="100%" rx="6" fill="none" stroke="currentColor" stroke-dasharray="7 4" />
              </svg>
              {{ $t(kolText + 'add') }}
            </button>
          </div>
        </div>
      </div>
      <button v-if="failed" type="button" class="compact-gold-action kol-retry" @click="refresh">
        {{ $t('ui.app.text.twitter_past_retry') }}
      </button>
      <div v-if="profile" class="telegram-monitor-tabs-bar" role="tablist" :aria-label="$t(kolText + 'title')">
        <button v-for="(item, index) in kolTabs" :key="item" type="button" role="tab"
          class="telegram-monitor-tab" :class="{ active: tab === item, 'first-tab': index === 0 }"
          :aria-selected="tab === item" @click="tab = item">
          <span class="telegram-monitor-tab__label">{{ $t(kolText + item) }}</span>
        </button>
      </div>
      <div v-if="profile" class="telegram-monitor-page__tab-content" role="tabpanel">
        <KolProfile v-if="tab === 'profile'" :key="profile.id" :profile="profile"
          :avatar="avatars[profile.id]" @avatar-change="reloadAvatar" />
        <KolCallDetails v-else-if="tab === 'detail'" :key="profile.id" :kol-id="profile.id"
          @recorded="records?.reload($event)" />
        <KolStats v-else :key="profile.id" :kol-id="profile.id" :alias="profile.alias || $t(kolText + 'unnamed')" />
      </div>
    </section>
    <div v-if="profile && tab === 'stats'" id="kol-stats-list"></div>
    <KolCallRecords v-if="profile && tab === 'detail'" :key="profile.id" ref="records"
      :path="`${kolPath}/${profile.id}/calls`" :alias="profile.alias || $t(kolText + 'unnamed')" />
  </section>
</template>

<style scoped src="../telegramMonitor/telegramMonitorWorkspace.css"></style>
<style scoped src="../telegramMonitor/telegramMonitorAccountSelector.css"></style>
<style src="./kolCallColors.css"></style>
<style scoped>
.kol-history { --telegram-monitor-accent: var(--accent-gold); display: grid; gap: 12px; min-width: 0; }
.kol-history > :is(.kol-records, #kol-stats-list) { order: 2; }
.kol-history .telegram-monitor-account-selector { column-gap: 6px; }
.kol-history .telegram-monitor-tabs-bar { margin-block-start: 9px; }
.kol-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 28px;
  max-width: 100%;
  padding: 4px 12px;
  font-size: 13px;
}
.kol-pill__label { overflow: hidden; text-overflow: ellipsis; }
.kol-pill:not(:disabled):is(:hover, :focus-visible) { border-color: var(--accent-gold); color: var(--accent-gold); }
.kol-pill.kol-pill--add {
  position: relative; border-color: transparent; background: var(--bg-input); color: var(--text-secondary);
}
.kol-pill__outline {
  position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible;
  color: var(--border-color); pointer-events: none;
}
.kol-pill--add:not(:disabled):is(:hover, :focus-visible),
.kol-pill--add:not(:disabled):is(:hover, :focus-visible) .kol-pill__outline { color: var(--accent-gold); }
.kol-pill:disabled { opacity: .55; cursor: not-allowed; }
.kol-thumb { width: 18px; height: 18px; border-radius: 50%; display: grid; place-items: center;
  flex: none; overflow: hidden; background: var(--bg-input); font-size: 10px; }
.kol-thumb img { width: 100%; height: 100%; object-fit: cover; }
.kol-retry { align-self: start; height: 26px; margin-inline: 6px; }
#kol-stats-list { min-width: 0; }
</style>
