import { computed, inject, nextTick, onScopeDispose, provide, reactive, ref, watch } from 'vue'
import api from '@/services/api/client'
import { tGlobal } from '@/i18n'

const key = Symbol('kolHistory')
export const kolPath = '/kol-history'
export const kolText = 'ui.app.text.kol_history_'
export const kolTabs = ['profile', 'detail', 'stats']
const activeTabStorageKey = 'trade_kol_history_active_tab'

function readStoredTab() {
  try {
    const tab = localStorage.getItem(activeTabStorageKey)
    if (kolTabs.includes(tab)) return tab
  } catch {
    // The page can still open when local storage is unavailable.
  }
  return 'profile'
}

export function provideKolHistory(openKol, openTarget) {
  const profiles = ref([])
  const bindings = ref([])
  const selected = ref('')
  const tab = ref(readStoredTab())
  watch(tab, (value) => {
    try {
      localStorage.setItem(activeTabStorageKey, value)
    } catch {
      // Ignore local storage persistence failures.
    }
  })
  const source = ref(null)
  const target = ref(null)
  const loading = ref(false)
  const failed = ref(false)
  const bindingBusy = reactive(new Set())
  let revision = 0
  const lifetime = new AbortController()
  onScopeDispose(() => {
    revision++
    lifetime.abort()
  })
  let bindingRevision = 0
  const recentBindingChanges = new Map()
  const bindingKey = item => item.platform + '/' + item.card_id

  function apply(data, knownBindingRevision) {
    profiles.value = data.profiles
    const changed = key => (recentBindingChanges.get(key) || 0) > knownBindingRevision
    bindings.value = [
      ...data.bindings.filter(item => !changed(bindingKey(item))),
      ...bindings.value.filter(item => changed(bindingKey(item))),
    ]
    for (const [key, change] of recentBindingChanges) {
      if (change <= knownBindingRevision) recentBindingChanges.delete(key)
    }
    if (!profiles.value.some(profile => profile.id === selected.value)) {
      selectProfile(profiles.value[0]?.id || '')
    }
  }

  async function refresh() {
    const request = ++revision
    const knownBindingRevision = bindingRevision
    loading.value = true
    failed.value = false
    try {
      const { data } = await api.get(kolPath, { signal: lifetime.signal })
      if (request === revision) apply(data, knownBindingRevision)
    } catch {
      if (request === revision) failed.value = true
    } finally {
      if (request === revision) loading.value = false
    }
  }

  const byCard = computed(() => new Map(bindings.value.map(binding => [
    binding.platform + '/' + binding.card_id, binding.kol_id,
  ])))
  const owner = (platform, id) => byCard.value.get(platform + '/' + id)
  function applyBinding(platform, cardId, data) {
    recentBindingChanges.set(platform + '/' + cardId, ++bindingRevision)
    bindings.value = [
      ...bindings.value.filter(item => item.platform !== platform || item.card_id !== cardId),
      ...data.bindings.filter(item => item.platform === platform && item.card_id === cardId),
    ]
  }

  function selectProfile(id) {
    if (selected.value !== id) source.value = null
    selected.value = id
  }

  function mark(record) {
    const id = owner(record.platform, record.card_id)
    if (!id) return
    target.value = null
    selectProfile(id)
    tab.value = 'detail'
    source.value = record
    openKol()
  }

  function navigate(destination) {
    target.value = { ...destination }
    openTarget(target.value)
  }

  function missingTarget(destination) {
    if (target.value !== destination) return
    target.value = null
    window.alert(tGlobal(kolText + 'source_missing'))
  }

  const state = {
    profiles, bindings, selected, tab, source, target, loading, failed, refresh, owner, bindingBusy, applyBinding,
    selectProfile, mark, navigate, missingTarget,
  }
  provide(key, state)
  return state
}

export function useKolHistory() {
  return inject(key, null)
}

export function useKolTarget(platform, tab, locate, ready = () => true, kol = useKolHistory()) {
  const highlighted = ref('')
  let disposed = false
  onScopeDispose(() => { disposed = true })
  const targetRef = () => kol?.target.value
  watch([targetRef, () => ready(targetRef())], async ([target, canLocate]) => {
    if (!canLocate || target?.platform !== platform || target?.tab !== tab) return
    highlighted.value = ''
    let found = false
    try {
      found = await locate(target)
    } catch {
      found = false
    }
    if (disposed || kol.target.value !== target) return
    if (!found) {
      kol.missingTarget(target)
      return
    }
    kol.target.value = null
    highlighted.value = target.record_id || target.card_id
    await nextTick()
    if (!disposed) document.querySelector('.kol-jump-highlight')?.scrollIntoView({ block: 'center', inline: 'nearest' })
  }, { immediate: true, flush: 'post' })
  return highlighted
}
