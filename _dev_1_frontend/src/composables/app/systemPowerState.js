import { computed, ref } from 'vue'
import { isWebsiteDemo } from '@/websiteDemo/mode'

export const systemPowerState = ref(isWebsiteDemo ? 'on' : 'unknown')
export const serverUpdateProgress = ref(0)
export const systemPowerLocked = computed(() => systemPowerState.value !== 'on')

export const isPowerRequestAllowed = (method, path) => {
  if (path === '/system/power' && method === 'GET') return true
  if (path === '/system/update/status' && method === 'GET') return true
  if (path === '/system/update/frontend-result' && method === 'POST') return true
  if (path === '/authorization/session' && ['GET', 'POST'].includes(method)) return true
  if (path === '/authorization/profile' && method === 'GET') return true
  if (path === '/notification-center/read-receipts' && ['GET', 'PUT'].includes(method)) return true
  if (path === '/authorization/presence' && method === 'PUT') return true
  if (path === '/authorization/grants' && method === 'GET') return true
  if (path === '/authorization/grants/revoke-shared' && method === 'POST') return true
  if (path === '/authorization/two-step' && method === 'GET') return true
  if (method === 'POST' && [
    '/authorization/two-step/verify', '/authorization/two-step/setup',
    '/authorization/two-step/confirm', '/authorization/two-step/disable',
  ].includes(path)) return true
  if (path === '/system/power/on' && method === 'POST') return true
  if (systemPowerState.value === 'off' && method === 'POST' && path === '/system/restart/standard') return true
  if (['shutting_down', 'updating'].includes(systemPowerState.value) && path === '/system/logs' && method === 'GET') return true
  return !systemPowerLocked.value
}
