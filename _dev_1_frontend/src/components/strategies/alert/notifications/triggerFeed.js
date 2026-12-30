import api from '@/services/api/client'
import { authorizationState, serverAddress } from '@/services/api/connection'
import { systemPowerLocked } from '@/composables/app/systemPowerState'

export const triggerQueueId = () => `trigger_delivery:${serverAddress.value}`

export function createTriggerFeed(queue, onPending, storageFailed) {
  let controller
  let timer

  const stop = () => {
    controller?.abort()
    controller = undefined
    clearTimeout(timer)
    timer = undefined
  }

  const start = () => {
    if (timer !== undefined) stop()
    if (controller || systemPowerLocked.value || authorizationState.value !== 'authorized') return
    const id = triggerQueueId()
    const session = new AbortController()
    controller = session
    const read = async () => {
      try {
        const after = queue.cursor(id)
        const { data } = await api.get('/alert/trigger-events', {
          params: { after },
          timeout: 26000,
          signal: session.signal,
        })
        if (session.signal.aborted) return
        if (after === undefined || data.events.length) {
          if (await queue.enqueue(id, data) && !session.signal.aborted) onPending(id)
        }
      } catch (error) {
        if (!session.signal.aborted && (error instanceof DOMException || error instanceof SyntaxError)) storageFailed()
        if (!session.signal.aborted) timer = setTimeout(() => {
          timer = undefined
          void read()
        }, 2000)
        return
      }
      if (!session.signal.aborted) void read()
    }
    void read()
  }

  return { start, stop }
}
