import { computed, shallowRef, watch } from 'vue'
import defaultAvatarUrl from '@/assets/user/default-avatar.png'
import api from '@/services/api/client'
import { authorizationState, serverAddress } from '@/services/api/connection'
import { avatarDataPrefix, prepareUserCenterAvatar } from './userCenterAvatar'

const PROFILE_PATH = '/authorization/profile'
const PROFILE_REFRESH_MS = 5000
const emptyProfile = { nickname: '', avatarId: null, avatarUrl: '' }
const profile = shallowRef(emptyProfile)
const uploadedAvatarUrl = computed(() => profile.value.avatarUrl)
const avatarUrl = computed(() => uploadedAvatarUrl.value || defaultAvatarUrl)
const nickname = computed(() => profile.value.nickname)
let connection

async function refreshProfile(scope) {
  if (scope !== connection || scope.refresh) return
  const request = new AbortController()
  scope.refresh = request
  try {
    const { data } = await api.get(PROFILE_PATH, {
      params: { avatar_id: profile.value.avatarId },
      signal: request.signal,
    })
    if (request.signal.aborted) return

    const { nickname, avatar_id: avatarId, avatar_png: png } = data
    const avatarUrl = png ? `${avatarDataPrefix}${png}` : avatarId ? profile.value.avatarUrl : ''
    profile.value = { nickname, avatarId, avatarUrl }
  } catch {
    // 当前资料继续显示，下一次同步会重试。
  } finally {
    if (scope.refresh === request) scope.refresh = null
  }
}

function refreshAfterSave(scope) {
  scope.refresh?.abort()
  scope.refresh = null
  return refreshProfile(scope)
}

export function startUserCenterProfileSync() {
  watch([authorizationState, serverAddress], ([state], _, onCleanup) => {
    if (state !== 'authorized') return

    const scope = { controller: new AbortController(), refresh: null }
    connection = scope
    const refresh = () => void refreshProfile(scope)
    const timer = window.setInterval(refresh, PROFILE_REFRESH_MS)
    window.addEventListener('focus', refresh)
    refresh()
    onCleanup(() => {
      scope.refresh?.abort()
      scope.controller.abort()
      window.clearInterval(timer)
      window.removeEventListener('focus', refresh)
      connection = undefined
      profile.value = emptyProfile
    })
  }, { immediate: true })
}

async function updateAvatarFromFile(file) {
  const scope = connection
  if (!scope) return false
  const png = await prepareUserCenterAvatar(file)
  if (scope !== connection) return false
  await api.put(`${PROFILE_PATH}/avatar`, png, {
    headers: { 'Content-Type': 'image/png' },
    signal: scope.controller.signal,
  })
  if (scope !== connection) return false
  await refreshAfterSave(scope)
  return scope === connection
}

async function removeAvatar() {
  const scope = connection
  if (!scope) return false
  await api.delete(`${PROFILE_PATH}/avatar`, { signal: scope.controller.signal })
  if (scope !== connection) return false

  profile.value = { ...profile.value, avatarId: null, avatarUrl: '' }
  void refreshAfterSave(scope)
  return true
}

async function updateNickname(value) {
  const scope = connection
  const nickname = value.trim()
  if (!scope || !nickname) return false
  const { data } = await api.patch(PROFILE_PATH, { nickname }, { signal: scope.controller.signal })
  if (scope !== connection) return false
  profile.value = { ...profile.value, nickname: data.nickname }
  void refreshAfterSave(scope)
  return true
}

export function useUserCenterProfile() {
  return { avatarUrl, uploadedAvatarUrl, updateAvatarFromFile, removeAvatar, nickname, updateNickname }
}
