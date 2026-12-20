import { computed, onScopeDispose, ref, watch } from 'vue'
import api from '@/services/api/client'
import { authorizationState, credentialVersion, serverAddress } from '@/services/api/connection'
import { isWebsiteDemo } from '@/websiteDemo/mode'

const endpoint = '/notification-center/read-receipts'
const demoReadLimit = 1000
const demoReadIds = new Set()
const pendingWrites = new Map()

export function useNoticeReadReceipts(active) {
  const readIds = ref(new Set())
  const ready = ref(false)
  const busy = ref(false)
  const error = ref('')
  const connected = computed(() => isWebsiteDemo || authorizationState.value === 'authorized')
  const scope = computed(() => isWebsiteDemo ? 'demo' : serverAddress.value)
  let request = null
  let generation = 0

  function cancel() {
    generation += 1
    request?.abort()
    request = null
  }

  async function sync() {
    cancel()
    readIds.value = new Set()
    ready.value = false
    busy.value = false
    error.value = ''
    if (!active.value || !connected.value) return

    const controller = new AbortController()
    request = controller
    try {
      const pending = pendingWrites.get(scope.value)
      if (pending) await pending.catch(() => {})
      if (request !== controller) return
      if (isWebsiteDemo) {
        readIds.value = new Set(demoReadIds)
      } else {
        const { data } = await api.get(endpoint, { signal: controller.signal })
        if (request !== controller) return
        if (!Array.isArray(data.ids)) throw new Error('Invalid read receipts')
        readIds.value = new Set(data.ids)
      }
      ready.value = true
    } catch {
      if (request === controller) error.value = 'read_load_failed'
    } finally {
      if (request === controller) request = null
    }
  }

  async function update(getIds, read) {
    if (!ready.value || busy.value) return
    const currentScope = scope.value
    if (pendingWrites.has(currentScope)) return sync()

    const currentGeneration = generation
    const currentCredential = credentialVersion
    const controller = new AbortController()
    busy.value = true
    error.value = ''
    const timeout = setTimeout(() => controller.abort(), 15000)
    const pending = (async () => {
      const ids = await getIds(controller.signal)
      if (!ids.length) return readIds.value
      if (isWebsiteDemo) {
        const retainedIds = read ? ids.slice(0, demoReadLimit) : ids
        for (const id of [...retainedIds].reverse()) {
          if (read) demoReadIds.add(id)
          else demoReadIds.delete(id)
        }
        while (demoReadIds.size > demoReadLimit) demoReadIds.delete(demoReadIds.values().next().value)
        return new Set(demoReadIds)
      }
      if (!connected.value || scope.value !== currentScope || credentialVersion !== currentCredential) {
        throw new Error('Notification connection changed')
      }
      const { data } = await api.put(endpoint, { ids, read }, { signal: controller.signal })
      if (!Array.isArray(data.ids)) throw new Error('Invalid read receipts')
      return new Set(data.ids)
    })()
    pendingWrites.set(currentScope, pending)
    try {
      const remaining = await pending
      if (generation !== currentGeneration) return
      readIds.value = remaining
    } catch {
      if (generation === currentGeneration) error.value = 'read_update_failed'
    } finally {
      clearTimeout(timeout)
      pendingWrites.delete(currentScope)
      if (generation === currentGeneration) busy.value = false
    }
  }

  watch([active, connected, scope], sync, { flush: 'sync' })
  onScopeDispose(cancel)

  return { readIds, ready, busy, error, connected, sync, update }
}
