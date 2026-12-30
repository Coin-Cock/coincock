import api from '@/services/api/client'

const normalizeList = (items) => (Array.isArray(items) ? items.filter(Boolean) : [])
const avatarObjectUrlCache = new Map()
const avatarObjectUrlPending = new Map()
const avatarCacheKeyByCardId = new Map()
let avatarCacheGeneration = 0

const getTelegramMonitorCardId = (card) => String(card?.telegram_card_id || '').trim()
const getTelegramMonitorAvatarVersion = (card) => String(card?.telegram_avatar_updated_at || '').trim()
const getTelegramMonitorAvatarCacheKey = (card) => {
  const cardId = getTelegramMonitorCardId(card)
  const avatarVersion = getTelegramMonitorAvatarVersion(card)
  return cardId && avatarVersion ? `${cardId}:${avatarVersion}` : ''
}

const revokeAvatarObjectUrl = (cacheKey) => {
  const objectUrl = avatarObjectUrlCache.get(cacheKey)
  if (objectUrl && typeof URL !== 'undefined') URL.revokeObjectURL(objectUrl)
  avatarObjectUrlCache.delete(cacheKey)
}

const replaceAvatarCacheKey = (cardId, nextCacheKey) => {
  const previousCacheKey = avatarCacheKeyByCardId.get(cardId)
  if (previousCacheKey && previousCacheKey !== nextCacheKey) revokeAvatarObjectUrl(previousCacheKey)
  if (nextCacheKey) {
    avatarCacheKeyByCardId.set(cardId, nextCacheKey)
  } else {
    avatarCacheKeyByCardId.delete(cardId)
  }
}

export const fetchTelegramMonitorCaptureDialogs = async (telegramAccountId) => {
  const { data } = await api.get('/telegram-monitor/capture/dialogs', {
    params: { telegramAccountId },
  })
  const privateChats = normalizeList(data?.private_chats || data?.privateChats)
  const bots = normalizeList(data?.bots)
  return {
    groups: normalizeList(data?.groups),
    channels: normalizeList(data?.channels),
    privateChats: [...privateChats, ...bots],
    bots: [],
  }
}

export const fetchTelegramMonitorCaptureParticipants = async ({ telegramAccountId, peerId }) => {
  const { data } = await api.get('/telegram-monitor/capture/participants', {
    params: { telegramAccountId, peerId },
  })
  return {
    items: normalizeList(data?.items),
    unavailable: Boolean(data?.unavailable),
    reason: String(data?.reason || ''),
  }
}

export const fetchTelegramMonitorCards = async (signal) => {
  const { data } = await api.get('/telegram-monitor/cards', { signal })
  const cards = data?.cards || {}
  return {
    groups: normalizeList(cards.groups),
    channels: normalizeList(cards.channels),
    privateChats: [
      ...normalizeList(cards.private_chats || cards.privateChats),
      ...normalizeList(cards.bots),
    ],
    bots: [],
  }
}

export const createTelegramMonitorCard = async ({ cardType, telegramAccountId, source }) => {
  const { data } = await api.post('/telegram-monitor/cards', {
    cardType,
    telegramAccountId,
    source,
  })
  return data?.card || {}
}

export const downloadTelegramMonitorCardAvatar = async (telegramCardId) => {
  const { data } = await api.post(
    `/telegram-monitor/cards/${encodeURIComponent(telegramCardId)}/avatar/download`,
    {},
  )
  return data?.card || {}
}

export const uploadTelegramMonitorCardAvatar = async ({ telegramCardId, file }) => {
  const formData = new FormData()
  formData.append('avatar', file)
  const { data } = await api.put(`/telegram-monitor/cards/${encodeURIComponent(telegramCardId)}/avatar`, formData)
  return data?.card || {}
}

export const deleteTelegramMonitorCardAvatar = async (telegramCardId) => {
  const { data } = await api.delete(`/telegram-monitor/cards/${encodeURIComponent(telegramCardId)}/avatar`)
  return data?.card || {}
}

export const getTelegramMonitorCardAvatarObjectUrl = async (card) => {
  const cardId = getTelegramMonitorCardId(card)
  const cacheKey = getTelegramMonitorAvatarCacheKey(card)
  if (!cardId || !cacheKey || !card?.telegram_avatar_available) {
    replaceAvatarCacheKey(cardId, '')
    return ''
  }
  const cachedUrl = avatarObjectUrlCache.get(cacheKey)
  if (cachedUrl) {
    replaceAvatarCacheKey(cardId, cacheKey)
    return cachedUrl
  }
  const pendingRequest = avatarObjectUrlPending.get(cacheKey)
  if (pendingRequest) return pendingRequest
  replaceAvatarCacheKey(cardId, cacheKey)
  const requestGeneration = avatarCacheGeneration
  const request = api
    .get(`/telegram-monitor/cards/${encodeURIComponent(cardId)}/avatar`, { responseType: 'blob' })
    .then(({ data }) => {
      if (!data || !data.size || typeof URL === 'undefined') return ''
      if (requestGeneration !== avatarCacheGeneration || avatarCacheKeyByCardId.get(cardId) !== cacheKey) return ''
      const objectUrl = URL.createObjectURL(data)
      avatarObjectUrlCache.set(cacheKey, objectUrl)
      return objectUrl
    })
    .catch(() => '')
    .finally(() => {
      avatarObjectUrlPending.delete(cacheKey)
    })
  avatarObjectUrlPending.set(cacheKey, request)
  return request
}

export const pruneTelegramMonitorAvatarObjectUrlCache = (cards) => {
  const validCacheKeys = new Set(
    normalizeList(cards)
      .filter((card) => card?.telegram_avatar_available)
      .map(getTelegramMonitorAvatarCacheKey)
      .filter(Boolean),
  )
  Array.from(avatarObjectUrlCache.keys()).forEach((cacheKey) => {
    if (!validCacheKeys.has(cacheKey)) revokeAvatarObjectUrl(cacheKey)
  })
  Array.from(avatarCacheKeyByCardId.entries()).forEach(([cardId, cacheKey]) => {
    if (!validCacheKeys.has(cacheKey)) avatarCacheKeyByCardId.delete(cardId)
  })
}

export const revokeAllTelegramMonitorAvatarObjectUrls = () => {
  avatarCacheGeneration += 1
  Array.from(avatarObjectUrlCache.keys()).forEach(revokeAvatarObjectUrl)
  avatarObjectUrlPending.clear()
  avatarCacheKeyByCardId.clear()
}

export const updateTelegramMonitorCard = async ({ telegramCardId, nickname }) => {
  const { data } = await api.patch(`/telegram-monitor/cards/${encodeURIComponent(telegramCardId)}`, {
    nickname,
  })
  return data?.card || {}
}

export const hasTelegramPastMessages = async (telegramCardId) => {
  const { data } = await api.get(`/telegram-monitor/past/${encodeURIComponent(telegramCardId)}`, {
    params: { page_size: 1 },
  })
  return data.total > 0
}

export const deleteTelegramMonitorCard = async (telegramCardId, confirmPast) => {
  const { data } = await api.delete(`/telegram-monitor/cards/${encodeURIComponent(telegramCardId)}`, {
    params: { confirm_past: confirmPast },
  })
  return data?.card || {}
}
