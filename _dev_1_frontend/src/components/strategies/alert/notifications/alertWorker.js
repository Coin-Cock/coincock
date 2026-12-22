const baseUrl = new URL(import.meta.env.BASE_URL, window.location.origin)
let registration

export function ensureAlertWorker() {
  if (!registration) {
    registration = loadAlertWorker().catch((error) => {
      registration = null
      throw error
    })
  }
  return registration
}

async function loadAlertWorker() {
  const registration = await navigator.serviceWorker.register(new URL('alert-notification-worker.js', baseUrl), {
    scope: new URL('alert-notifications/', baseUrl).href,
    updateViaCache: 'none',
  })
  if (registration.active) return registration

  await new Promise((resolve, reject) => {
    const worker = registration.installing || registration.waiting
    if (!worker) return reject(new Error('ALERT_WORKER_UNAVAILABLE'))
    const finish = (error) => {
      clearTimeout(timer)
      worker.removeEventListener('statechange', onStateChange)
      if (error) reject(error)
      else resolve()
    }
    const onStateChange = () => {
      if (worker.state === 'activated') finish()
      if (worker.state === 'redundant') finish(new Error('ALERT_WORKER_UNAVAILABLE'))
    }
    const timer = setTimeout(() => finish(new Error('ALERT_WORKER_UNAVAILABLE')), 5000)
    worker.addEventListener('statechange', onStateChange)
    onStateChange()
  })
  return registration
}
