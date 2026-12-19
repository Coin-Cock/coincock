import { tGlobal } from '@/i18n'
import { DEFAULT_ALERT_AUDIO_FILE } from '@/constants/app/alertAudioFiles'

export function createAlertBrowserDelivery({ warn, recovered, retry }) {
  let context = null
  let registration = null
  let closed = false
  const buffers = new Map()
  const sources = new Map()
  const baseUrl = new URL(import.meta.env.BASE_URL, window.location.origin)

  const audioContext = () => {
    if (closed) throw new Error('Alert delivery stopped')
    if (!context) {
      context = new AudioContext({ latencyHint: 'interactive' })
      context.onstatechange = () => {
        if (context.state === 'running') {
          recovered('audio_blocked')
          retry()
        }
      }
    }
    return context
  }

  const fileName = (task) => String(task.params?.audioFile || DEFAULT_ALERT_AUDIO_FILE)

  const prepareAudio = (task) => {
    const name = fileName(task)
    if (!buffers.has(name)) {
      const loading = (async () => {
        const ctx = audioContext()
        const response = await fetch(new URL(encodeURIComponent(name), baseUrl), {
          signal: AbortSignal.timeout(10000),
        })
        if (!response.ok) throw new Error(`Alert audio HTTP ${response.status}`)
        return ctx.decodeAudioData(await response.arrayBuffer())
      })().catch((error) => {
        buffers.delete(name)
        throw error
      })
      buffers.set(name, loading)
    }
    return buffers.get(name)
  }

  // 必须在真实的指针或键盘事件调用栈内 resume，不能等异步加载完成后再请求解锁。
  const unlockAudio = () => {
    try {
      const ctx = audioContext()
      if (ctx.state !== 'running') void ctx.resume().catch(() => warn('audio_blocked'))
    } catch {
      warn('audio_failed')
    }
  }

  const audio = async (entry) => {
    try {
      const ctx = audioContext()
      if (ctx.state !== 'running') {
        warn('audio_blocked')
        throw new Error('Alert audio requires user activation')
      }
      const buffer = await prepareAudio(entry.task)
      if (closed || ctx.state !== 'running') throw new Error('Alert audio suspended')
      await new Promise((resolve, reject) => {
        const source = ctx.createBufferSource()
        const gain = ctx.createGain()
        gain.gain.value = 0.9
        source.buffer = buffer
        source.connect(gain).connect(ctx.destination)
        const finish = (error) => {
          clearTimeout(timer)
          sources.delete(source)
          source.onended = null
          source.disconnect()
          gain.disconnect()
          if (error) {
            try { source.stop() } catch { /* 尚未开始播放的音源也必须正确释放。 */ }
            reject(error)
          } else resolve()
        }
        const timer = setTimeout(() => finish(new Error('Alert audio playback stalled')), (buffer.duration + 5) * 1000)
        sources.set(source, () => finish(new Error('Alert delivery stopped')))
        source.onended = () => finish()
        try { source.start() } catch (error) { finish(error) }
      })
      recovered('audio_blocked')
      recovered('audio_failed')
    } catch (error) {
      if (context?.state === 'running' && !closed) warn('audio_failed')
      throw error
    }
  }

  const ensureRegistration = () => {
    if (!registration) {
      registration = (async () => {
        const reg = await navigator.serviceWorker.register(new URL('alert-notification-worker.js', baseUrl), {
          scope: new URL('alert-notifications/', baseUrl).href,
          updateViaCache: 'none',
        })
        if (reg.active) return reg
        await new Promise((resolve, reject) => {
          const worker = reg.installing || reg.waiting
          const finish = (error) => {
            clearTimeout(timer)
            worker?.removeEventListener('statechange', changed)
            if (error) reject(error)
            else resolve()
          }
          const changed = () => {
            if (worker.state === 'activated') finish()
            else if (worker.state === 'redundant') finish(new Error('Alert worker redundant'))
          }
          const timer = setTimeout(() => finish(new Error('Alert worker activation timeout')), 5000)
          worker?.addEventListener('statechange', changed)
          if (worker) changed()
        })
        return reg
      })().catch((error) => {
        registration = null
        throw error
      })
    }
    return registration
  }

  const notify = async (entry) => {
    if (typeof Notification === 'undefined' || Notification.permission !== 'granted') {
      warn('notification_blocked')
      throw new Error('Alert notification permission required')
    }
    try {
      const reg = await ensureRegistration()
      if (closed) throw new Error('Alert delivery stopped')
      const symbol = String(entry.task.params?.symbol || '').trim()
      const title = tGlobal('ui.alert_notifications.title', { symbol })
      const detail = entry.task.error || tGlobal('ui.task_list.text.alert_triggered')
      const body = entry.added > 1
        ? `${detail}\n${tGlobal('ui.alert_notifications.multiple_triggers', { count: entry.added })}`
        : detail
      await reg.showNotification(title, {
        body,
        tag: `alert-${entry.id}`,
        renotify: true,
        requireInteraction: true,
        silent: false,
        data: { url: baseUrl.href },
      })
      recovered('notification_blocked')
      recovered('notification_failed')
    } catch (error) {
      warn('notification_failed')
      throw error
    }
  }

  return {
    audio,
    notify,
    prepareAudio,
    unlockAudio,
    close() {
      closed = true
      for (const cancel of [...sources.values()]) cancel()
      if (context) {
        context.onstatechange = null
        void context.close()
      }
    },
  }
}
