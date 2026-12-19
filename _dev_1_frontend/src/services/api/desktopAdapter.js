import axios, { AxiosError, AxiosHeaders, CanceledError } from 'axios'
import { Channel, invoke } from '@tauri-apps/api/core'

function encodeBytes(bytes) {
  const parts = []
  for (let offset = 0; offset < bytes.length; offset += 8192) {
    parts.push(String.fromCharCode(...bytes.subarray(offset, offset + 8192)))
  }
  return btoa(parts.join(''))
}

export async function desktopAdapter(config) {
  const uri = axios.getUri({ ...config, baseURL: '' })
  if (!uri.startsWith('/') || uri.startsWith('//') || uri.includes('\\')) {
    throw new AxiosError('INVALID_BACKEND_PATH', AxiosError.ERR_BAD_REQUEST, config)
  }

  const method = config.method.toUpperCase()
  const headers = AxiosHeaders.from(config.headers)
  let body
  if (config.data != null && method !== 'GET' && method !== 'HEAD') {
    if (config.data instanceof FormData) headers.delete('content-type')
    const request = new Request('https://localhost/', {
      method,
      headers: headers.toJSON(true),
      body: config.data,
    })
    if (request.headers.has('content-type')) {
      headers.set('content-type', request.headers.get('content-type'))
    }
    body = encodeBytes(new Uint8Array(await request.arrayBuffer()))
  }

  const chunks = []
  const stream = new Channel()
  let finishStream
  const streamFinished = new Promise((resolve) => { finishStream = resolve })
  stream.onmessage = ({ chunk, loaded, total }) => {
    if (chunk === null) {
      finishStream()
      return
    }
    chunks.push(Uint8Array.from(atob(chunk), (char) => char.charCodeAt(0)))
    config.onDownloadProgress?.({ loaded, total: total ?? undefined, lengthComputable: total != null })
  }

  const signal = config.signal
  if (signal?.aborted) throw new CanceledError(null, config)
  let responseMeta
  const requestId = crypto.randomUUID()
  let onAbort
  try {
    const pending = invoke('backend_request', {
      requestId,
      request: { method, uri, headers: headers.toJSON(true), body, timeout: config.timeout },
      stream,
    }).then(async (metadata) => {
      await streamFinished
      return metadata
    })
    responseMeta = await Promise.race([
      pending,
      new Promise((_, reject) => {
        onAbort = () => {
          void invoke('cancel_backend_request', { requestId }).catch(() => {})
          reject(new CanceledError(null, config))
        }
        signal?.addEventListener('abort', onAbort, { once: true })
      }),
    ])
  } catch (error) {
    if (axios.isCancel(error)) throw error
    throw new AxiosError(String(error), AxiosError.ERR_NETWORK, config)
  } finally {
    signal?.removeEventListener('abort', onAbort)
  }

  const { status, headers: responseHeaders } = responseMeta
  const blob = new Blob(chunks, { type: responseHeaders['content-type'] || '' })
  const ok = !config.validateStatus || config.validateStatus(status)
  const data = ok && config.responseType === 'blob'
    ? blob
    : ok && config.responseType === 'arraybuffer' ? await blob.arrayBuffer() : await blob.text()
  const response = { data, status, statusText: '', headers: responseHeaders, config }
  if (!ok) {
    throw new AxiosError(
      `HTTP ${status}`,
      status >= 500 ? AxiosError.ERR_BAD_RESPONSE : AxiosError.ERR_BAD_REQUEST,
      config,
      null,
      response,
    )
  }
  return response
}
