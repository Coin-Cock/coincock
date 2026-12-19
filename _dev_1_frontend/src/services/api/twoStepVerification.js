import { ref, shallowRef } from 'vue'
import api from './client'
import { authorizationState, credentialVersion, serverAddress } from './connection'

const endpoint = '/authorization/two-step'
export const twoStepEnabled = ref(null)
export const twoStepPrompt = shallowRef(null)
let statusRevision = 0

export const twoStepErrorCode = (error) => error?.response?.data?.detail?.code

export function updateTwoStepStatus(enabled) {
  statusRevision++
  twoStepEnabled.value = enabled
}

export async function refreshTwoStepStatus() {
  if (authorizationState.value !== 'authorized') {
    updateTwoStepStatus(null)
    return null
  }
  const version = credentialVersion
  const revision = ++statusRevision
  try {
    const { data } = await api.get(endpoint)
    if (version !== credentialVersion || authorizationState.value !== 'authorized') return null
    if (revision === statusRevision) twoStepEnabled.value = data.enabled
    return data
  } catch (error) {
    if (revision === statusRevision) twoStepEnabled.value = null
    throw error
  }
}

export async function beginTwoStepSetup() {
  const { data } = await api.post(`${endpoint}/setup`)
  return data
}

export async function confirmTwoStepSetup(setupId, code) {
  await api.post(`${endpoint}/confirm`, { setup_id: setupId, code })
}

export async function disableTwoStep() {
  const result = await runWithTwoStep('disable', () => api.post(`${endpoint}/disable`))
  if (result) updateTwoStepStatus(false)
}

export async function verifyTwoStep(code) {
  await api.post(`${endpoint}/verify`, { code })
}

export function finishTwoStepPrompt(verified = false) {
  const prompt = twoStepPrompt.value
  twoStepPrompt.value = null
  prompt?.resolve(verified)
}

export async function runWithTwoStep(action, send, { checkFirst = true } = {}) {
  const version = credentialVersion
  const address = serverAddress.value
  const sameConnection = () => version === credentialVersion && address === serverAddress.value &&
    authorizationState.value === 'authorized'
  const status = checkFirst ? await refreshTwoStepStatus() : null
  if (!sameConnection() || (checkFirst && !status)) return

  if (!status?.requires_verification) {
    try {
      return await send()
    } catch (error) {
      if (twoStepErrorCode(error) !== 'TWO_STEP_REQUIRED') throw error
      if (!sameConnection()) return
      updateTwoStepStatus(true)
    }
  }
  if (twoStepPrompt.value) return
  const verified = await new Promise((resolve) => { twoStepPrompt.value = { action, resolve } })
  if (verified && sameConnection()) return send()
}
