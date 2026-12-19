/* 只负责桌面通知的生命周期，不缓存网页或接管网络请求。 */
self.addEventListener('install', (event) => event.waitUntil(self.skipWaiting()))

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
