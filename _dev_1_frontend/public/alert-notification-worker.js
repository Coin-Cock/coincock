/* 只负责桌面通知的生命周期，不缓存网页或接管网络请求。 */
self.addEventListener('install', (event) => event.waitUntil(self.skipWaiting()))

self.addEventListener('push', (event) => {
  if (!event.data) return
  const { title, body, sound, event: alertId } = event.data.json()
  if (typeof title !== 'string' || typeof body !== 'string' || typeof alertId !== 'string') return
  event.waitUntil((async () => {
    const windows = await self.clients.matchAll({ type: 'window', includeUncontrolled: true })
    const foreground = windows.some((client) => client.visibilityState === 'visible')
    await self.registration.showNotification(title, {
      body,
      tag: `alert-${alertId}`,
      silent: !sound || foreground,
      data: { url: new URL('../', self.registration.scope).href },
    })
  })())
})

self.addEventListener('notificationclick', (event) => {
  event.notification.close()
  event.waitUntil((async () => {
    const url = new URL(event.notification.data.url)
    if (url.origin !== self.location.origin) return
    const windows = await self.clients.matchAll({ type: 'window', includeUncontrolled: true })
    const existing = windows.find((client) => new URL(client.url).pathname.startsWith(url.pathname))
    if (existing) {
      await existing.focus()
    } else {
      await self.clients.openWindow(url.href)
    }
  })())
})
