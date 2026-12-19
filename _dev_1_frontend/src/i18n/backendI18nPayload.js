import { tGlobal } from '@/i18n'

const BACKEND_I18N_PREFIX = '__frontend_i18n__:'
const BACKEND_I18N_META_KEY = '__backendI18nPayloadMeta'
const BACKEND_I18N_TOKEN_RE = /__frontend_i18n__:[0-9a-f]+:/g

export function resolveBackendI18nPayloadDeep(value) {
  return resolveBackendI18nPayloadNode(value).value
}

export function getBackendI18nPayloadMeta(container, field) {
  if (!container || typeof container !== 'object') return null
  let metaMap = null
  try {
    metaMap = container[BACKEND_I18N_META_KEY]
  } catch {
    return null
  }
  if (!metaMap || typeof metaMap !== 'object') return null
  if (!Object.prototype.hasOwnProperty.call(metaMap, field)) return null
  return metaMap[field] || null
}

export function getBackendI18nPayloadKey(container, field) {
  return String(getBackendI18nPayloadMeta(container, field)?.key || '').trim()
}

export function getBackendI18nPayloadRawValue(container, field) {
  const meta = getBackendI18nPayloadMeta(container, field)
  return meta ? meta.raw : container?.[field]
}

const resolveBackendI18nPayloadNode = (value) => {
  if (typeof value === 'string') return decodeBackendI18nPayload(value)
  if (Array.isArray(value)) {
    return { value: value.map((item) => resolveBackendI18nPayloadNode(item).value) }
  }
  if (!value || typeof value !== 'object') return { value }
  if (Object.getPrototypeOf(value) !== Object.prototype) return { value }

  const resolved = {}
  const metaMap = {}

  Object.entries(value).forEach(([key, item]) => {
    const resolvedNode = resolveBackendI18nPayloadNode(item)
    resolved[key] = resolvedNode.value
    if (resolvedNode.meta) metaMap[key] = resolvedNode.meta
  })

  if (Object.keys(metaMap).length > 0) {
    Object.defineProperty(resolved, BACKEND_I18N_META_KEY, {
      value: metaMap,
      enumerable: false,
      configurable: true,
    })
  }

  return { value: resolved }
}

const decodeBackendI18nPayload = (value) => {
  if (typeof value !== 'string' || !value.includes(BACKEND_I18N_PREFIX)) return { value }

  const exactNode = decodeBackendI18nPayloadToken(value)
  if (exactNode) return exactNode

  return {
    value: value.replace(BACKEND_I18N_TOKEN_RE, (token) => {
      const tokenNode = decodeBackendI18nPayloadToken(token)
      return tokenNode ? tokenNode.value : token
    }),
  }
}

const decodeBackendI18nPayloadToken = (value) => {
  if (typeof value !== 'string' || !value.startsWith(BACKEND_I18N_PREFIX)) return null

  if (!value.endsWith(':')) return null
  const encoded = value.slice(BACKEND_I18N_PREFIX.length, -1)
  if (!/^(?:[0-9a-f]{2})+$/.test(encoded)) return null
  try {
    const payload = JSON.parse(
      decodeURIComponent(
        encoded.match(/../g)
          .map((byte) => `%${byte}`)
          .join(''),
      ),
    )
    const key = String(payload?.key || '').trim()
    if (!key) return null
    const params =
      payload?.params && typeof payload.params === 'object'
        ? resolveBackendI18nPayloadDeep(payload.params)
        : undefined
    return {
      value: tGlobal(key, params),
      meta: { key, params, raw: value },
    }
  } catch {
    return null
  }
}
