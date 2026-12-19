import api from './client'
import { authorizationState, credentialVersion, loadSavedConnection, serverAddress } from './connection'
import { describeAuthorizationClient } from './authorizationClient'
import { serverUpdateProgress, systemPowerState } from '@/composables/app/systemPowerState'
import { tGlobal } from '@/i18n'
import { runWithTwoStep } from './twoStepVerification'

export async function verifyConnection({ load = false } = {}) {
  authorizationState.value = 'checking'
  if (load && !await loadSavedConnection()) {
    authorizationState.value = 'unauthenticated'
    return
  }
  try {
    await api.post('/authorization/session', undefined, { timeout: 6000 })
  } catch {
    if (authorizationState.value !== 'checking') return
    authorizationState.value = 'disconnected'
    console.warn('[AUTH]', tGlobal('ui.authorization.disconnected'))
    return
  }
  try {
    const { data } = await api.get('/system/power', { timeout: 5000 })
    serverUpdateProgress.value = data.power_state === 'updating' ? data.update_progress ?? 0 : 0
    systemPowerState.value = data.power_state
  } catch {
    serverUpdateProgress.value = 0
    systemPowerState.value = 'unknown'
  }
  if (authorizationState.value === 'checking') authorizationState.value = 'authorized'
}

export const listGrants = (target) => api.get('/authorization/grants', {
  params: target && { target_grant: target.grant_id, target_client: target.client_id },
}).then(({ data }) => data)
export async function reportAuthorizationPresence(after) {
  const client = await describeAuthorizationClient()
  const { data } = await api.put('/authorization/presence', { ...client, after }, { timeout: 6000 })
  return data
}

export async function issueCode() {
  const address = serverAddress.value
  const version = credentialVersion
  const current = () => address === serverAddress.value && version === credentialVersion &&
    authorizationState.value === 'authorized'
  const response = await runWithTwoStep('issue_code', () => api.post('/authorization/codes'))
  if (response && current()) {
    if (!response.data?.code?.startsWith('cc1.')) throw new Error('AUTH_ENDPOINT_UNAVAILABLE')
    return response.data
  }
}
export const renameGrant = (id, clientId, alias) => api.patch(`/authorization/grants/${id}`, { client_id: clientId, alias })
export const revokeSharedGrant = (id, allowLast) => runWithTwoStep(
  'revoke_shared_grant', () => api.post('/authorization/grants/revoke-shared', { grant_id: id }, {
    params: { allow_last: allowLast },
  }),
)
export const revokeGrant = (id, allowLast) => runWithTwoStep(
  'revoke_grant', () => api.delete(`/authorization/grants/${id}`, {
    params: { allow_last: allowLast },
  }),
)
