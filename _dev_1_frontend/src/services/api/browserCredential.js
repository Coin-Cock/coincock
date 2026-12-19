function openStore() {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open('coincock.authorization', 1)
    request.onupgradeneeded = () => request.result.createObjectStore('connections')
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => reject(request.error)
  })
}

export async function browserCredential(operation, value) {
  const db = await openStore()
  try {
    return await new Promise((resolve, reject) => {
      const transaction = operation === 'get'
        ? db.transaction('connections', 'readonly')
        : db.transaction('connections', 'readwrite', { durability: 'strict' })
      const store = transaction.objectStore('connections')
      const request = operation === 'put' ? store.put(value, 'active') : store[operation]('active')
      transaction.oncomplete = () => resolve(request.result)
      transaction.onabort = () => reject(transaction.error)
      transaction.onerror = () => reject(transaction.error)
    })
  } finally {
    db.close()
  }
}

export function browserDevice() {
  const ua = navigator.userAgent
  const matches = [
    ['Edge', /Edg(?:A|iOS)?\/([\d.]+)/], ['Firefox', /(?:Firefox|FxiOS)\/([\d.]+)/],
    ['Opera', /OPR\/([\d.]+)/], ['Chrome', /(?:Chrome|CriOS)\/([\d.]+)/],
    ['Safari', /Version\/([\d.]+).*Safari/],
  ]
  const entry = matches.find(([, pattern]) => pattern.test(ua))
  const browser = entry ? `${entry[0]} ${ua.match(entry[1])[1]}` : 'Web'
  const os = navigator.userAgentData?.platform || navigator.platform
  return [browser, os].filter(Boolean).join(' · ').slice(0, 120)
}
