import { computed, ref } from 'vue'
import api from '@/services/api/client'
import { tGlobal } from '@/i18n'
import { SETTINGS_SAVE_ITEMS_UPDATED_EVENT } from '@/constants/user/settingsSaveTemplates'
import { HOTKEY_SETTINGS_DEFAULTS, normalizeHotkeySettings } from './hotkeyRules'
import { buildHotkeyExecutionConfirmation } from './hotkeyConfirmation'

const SETTINGS_KEY = 'trade_hotkey_settings'
const savedSettings = localStorage.getItem(SETTINGS_KEY)
const settings = ref(
  normalizeHotkeySettings(savedSettings ? JSON.parse(savedSettings) : HOTKEY_SETTINGS_DEFAULTS),
)
const items = ref([])
const ready = ref(false)
const busy = ref(false)
const deletingId = ref(null)
const togglingIds = ref([])
const error = ref('')
const draft = ref(null)
const configuringTask = ref(false)
const recording = ref(false)
const cooldowns = ref({})
const executing = new Set()
let loading = null
let pendingOrder = null
const applyOrder = (rows, ids) => {
  const rank = new Map(ids.map((id, index) => [id, index]))
  return [...rows].sort((a, b) => (rank.get(a.id) ?? ids.length) - (rank.get(b.id) ?? ids.length))
}

const clone = (value) => JSON.parse(JSON.stringify(value))
const showError = (cause) => {
  const code = cause?.response?.data?.detail?.code
  error.value = tGlobal(
    `ui.hotkeys.${['disabled', 'cooldown', 'not_found', 'invalid_order'].includes(code) ? code : 'failed'}`,
  )
  return error.value
}
const persistSettings = (value) => {
  settings.value = normalizeHotkeySettings(value)
  localStorage.setItem(SETTINGS_KEY, JSON.stringify(settings.value))
  window.dispatchEvent(new Event(SETTINGS_SAVE_ITEMS_UPDATED_EVENT))
}
const load = async () => {
  if (loading) return loading
  loading = api
    .get('/hotkeys')
    .then(({ data }) => {
      items.value = pendingOrder ? applyOrder(data.items, pendingOrder) : data.items
      ready.value = true
      error.value = ''
    })
    .catch((cause) => {
      showError(cause)
      throw cause
    })
    .finally(() => {
      loading = null
    })
  return loading
}
const resetDraft = () => {
  draft.value = null
  configuringTask.value = false
  recording.value = false
}
const replaceSettings = async (value, { confirm = true } = {}) => {
  if (busy.value) return false
  const next = normalizeHotkeySettings(value)
  if (settings.value.enabled && !next.enabled) {
    busy.value = true
    try {
      await load()
      if (items.value.length && confirm && !window.confirm(tGlobal('ui.hotkeys.disable_confirm')))
        return false
      const { data } = await api.delete('/hotkeys')
      if (data.destroyed !== true) throw new Error('destruction_unconfirmed')
      items.value = []
      cooldowns.value = {}
      resetDraft()
    } catch (cause) {
      showError(cause)
      throw cause
    } finally {
      busy.value = false
    }
  }
  persistSettings(next)
  return true
}
const updateSetting = async (key, value) => replaceSettings({ ...settings.value, [key]: value })
const open = (item) => {
  if (busy.value || draft.value) return
  const preferred = localStorage.getItem('trade_hotkey_type')
  draft.value = item
    ? clone(item)
    : {
        name: '',
        enabled: settings.value.initialEnabled,
        image: '',
        hotkey: null,
        type: settings.value.functions.includes(preferred)
          ? preferred
          : settings.value.functions[0] || '',
        page: '',
        task: null,
      }
  error.value = ''
}
const save = async () => {
  if (busy.value || !draft.value) return false
  busy.value = true
  try {
    const { id, ...config } = clone(draft.value)
    const { data } = id
      ? await api.put(`/hotkeys/${id}`, config)
      : await api.post('/hotkeys', config)
    items.value = data.items
    resetDraft()
    error.value = ''
    return true
  } catch (cause) {
    showError(cause)
    return false
  } finally {
    busy.value = false
  }
}
const remove = async (item) => {
  if (busy.value || !item?.id) return false
  if (!window.confirm(tGlobal('ui.hotkeys.delete_confirm', { name: item.name }))) return false
  busy.value = true
  deletingId.value = item.id
  error.value = ''
  try {
    const { data } = await api.delete(`/hotkeys/${item.id}`)
    if (data.deleted_id !== item.id) throw new Error('deletion_unconfirmed')
    items.value = data.items
    delete cooldowns.value[item.id]
    if (draft.value?.id === item.id) resetDraft()
    return true
  } catch (cause) {
    showError(cause)
    return false
  } finally {
    busy.value = false
    deletingId.value = null
  }
}
const reorder = async (ids) => {
  if (busy.value) return
  const previousIds = items.value.map((item) => item.id)
  if (ids.every((id, index) => previousIds[index] === id)) return
  busy.value = true
  pendingOrder = ids
  items.value = applyOrder(items.value, ids)
  let timer
  try {
    const { data } = await Promise.race([
      api.put('/hotkeys/order', { ids }, { timeout: 11000 }),
      new Promise((_, reject) => {
        timer = setTimeout(() => reject(new Error('order_confirmation_timeout')), 11000)
      }),
    ])
    if (data.items.map((item) => item.id).join(',') !== ids.join(',')) {
      throw new Error('order_unconfirmed')
    }
    error.value = ''
  } catch (cause) {
    items.value = applyOrder(items.value, previousIds)
    showError(cause)
  } finally {
    clearTimeout(timer)
    pendingOrder = null
    busy.value = false
  }
}
const toggleEnabled = async (item) => {
  if (togglingIds.value.includes(item.id)) return false
  togglingIds.value = [...togglingIds.value, item.id]
  try {
    const { data } = await api.patch(`/hotkeys/${item.id}/enabled`, { enabled: !item.enabled })
    if (data.item.id !== item.id) throw new Error('state_unconfirmed')
    items.value = items.value.map((row) =>
      row.id === item.id ? { ...row, enabled: data.item.enabled } : row,
    )
    error.value = ''
    return true
  } catch (cause) {
    showError(cause)
    return false
  } finally {
    togglingIds.value = togglingIds.value.filter((id) => id !== item.id)
  }
}
const execute = async (item, { immediate = false, navigate } = {}) => {
  if (
    !settings.value.enabled ||
    busy.value ||
    draft.value ||
    configuringTask.value ||
    recording.value
  )
    return
  if (!item.enabled) {
    alert(tGlobal('ui.hotkeys.disabled'))
    return
  }
  if (!settings.value.functions.includes(item.type) || executing.has(item.id)) return
  if (cooldowns.value[item.id]?.until > Date.now()) return
  executing.add(item.id)
  try {
    if (
      !immediate &&
      settings.value.confirmation.includes(item.type) &&
      !window.confirm(buildHotkeyExecutionConfirmation(item))
    )
      return
    const cooldown = settings.value.cooldown ?? 5
    const duration = cooldown * 1000
    const { data } = await api.post(`/hotkeys/${item.id}/execute`, {
      cooldown,
    })
    cooldowns.value[item.id] = { until: Date.now() + duration, duration }
    if (item.type === 'page') await navigate(data.page)
    window.dispatchEvent(new Event('trade-hotkey-executed'))
  } catch (cause) {
    alert(showError(cause))
  } finally {
    executing.delete(item.id)
  }
}

export const useHotkeys = () => ({
  settings,
  items,
  ready,
  busy,
  deletingId,
  togglingIds,
  error,
  draft,
  configuringTask,
  recording,
  cooldowns,
  modalOpen: computed(() => !!draft.value && !configuringTask.value),
  load,
  updateSetting,
  replaceSettings,
  open,
  save,
  remove,
  reorder,
  toggleEnabled,
  execute,
  resetDraft,
})
