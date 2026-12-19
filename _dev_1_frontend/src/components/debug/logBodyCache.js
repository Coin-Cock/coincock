const DATABASE = 'coincock.log-viewer'
const STORE = 'sources'

export const TRADE_LOG_SOURCE = 'trade'

let connection

function openDatabase() {
  if (!connection) {
    connection = new Promise((resolve, reject) => {
      const request = indexedDB.open(DATABASE, 1)
      request.onupgradeneeded = () => request.result.createObjectStore(STORE)
      request.onerror = () => reject(request.error)
      request.onsuccess = () => {
        const database = request.result
        database.onclose = () => { connection = undefined }
        database.onversionchange = () => {
          database.close()
          connection = undefined
        }
        resolve(database)
      }
    }).catch((error) => {
      connection = undefined
      throw error
    })
  }
  return connection
}

async function transact(mode, operation) {
  const database = await openDatabase()
  return new Promise((resolve, reject) => {
    const transaction = database.transaction(STORE, mode)
    const request = operation(transaction.objectStore(STORE))
    transaction.oncomplete = () => resolve(request.result)
    transaction.onabort = () => reject(transaction.error)
  })
}

export const readLogBodyCache = (source) =>
  transact('readonly', (store) => store.get(source))

export const writeLogBodyCache = (source, snapshot) =>
  transact('readwrite', (store) => store.put(snapshot, source))

export const deleteLogBodyCache = (source) =>
  transact('readwrite', (store) => store.delete(source))
