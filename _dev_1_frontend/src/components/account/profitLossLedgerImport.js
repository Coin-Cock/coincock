const IMPORT_PATH = '/account/profit-loss-ledgers/import'
const BATCH_BYTES = 1024 * 1024
const BATCH_ROWS = 1000
const encoder = new TextEncoder()

function* splitRows(kind, rows) {
  if (!Array.isArray(rows)) throw new Error()
  const prefix = `{"kind":"${kind}","rows":[`
  const overhead = encoder.encode(`${prefix}]}`).length
  let parts = []
  let size = overhead

  for (const row of rows) {
    if (!row || typeof row !== 'object' || Array.isArray(row)) throw new Error()
    const part = JSON.stringify(row)
    const bytes = encoder.encode(part).length
    if (bytes + overhead > BATCH_BYTES) throw new Error()
    if (parts.length && (parts.length >= BATCH_ROWS || size + bytes + 1 > BATCH_BYTES)) {
      yield `${prefix}${parts.join(',')}]}`
      parts = []
      size = overhead
    }
    if (parts.length) size += 1
    parts.push(part)
    size += bytes
  }
  if (parts.length) yield `${prefix}${parts.join(',')}]}`
}

export function* buildLedgerImportBatches(items) {
  if (!Array.isArray(items) || !items.length) throw new Error()
  for (const item of items) {
    if (!item || typeof item !== 'object' || Array.isArray(item)) throw new Error()
    const { labels = [], records = [], ...ledger } = item
    yield* splitRows('ledger', [ledger])
    yield* splitRows('labels', labels)
    yield* splitRows('records', records)
  }
}

async function retryOnce(send) {
  try {
    return await send()
  } catch (error) {
    if (error.response || error.code === 'ERR_CANCELED') throw error
    return send()
  }
}

export async function importProfitLossLedgers(api, items) {
  const batches = buildLedgerImportBatches(items)
  const first = batches.next()
  const { data } = await api.post(IMPORT_PATH)
  const job = `${IMPORT_PATH}/${encodeURIComponent(data.import_id)}`
  const uploadOptions = { headers: { 'Content-Type': 'application/json' } }
  let index = 0
  try {
    for (let batch = first; !batch.done; batch = batches.next()) {
      await retryOnce(() => api.put(`${job}/batches/${index}`, batch.value, uploadOptions))
      index += 1
    }
    const result = await retryOnce(() => api.post(`${job}/commit`, { batches: index }, { timeout: 180000 }))
    return result.data
  } catch (error) {
    await api.delete(job).catch(() => {})
    throw error
  }
}
