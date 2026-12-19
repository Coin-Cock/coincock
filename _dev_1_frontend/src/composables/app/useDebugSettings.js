import { ref } from 'vue'
import api from '@/services/api/client'

export const DEBUG_MODE_ENABLED_DEFAULT = false
const debugModeEnabled = ref(DEBUG_MODE_ENABLED_DEFAULT)

export function useDebugSettings() {
  const loadDebugSettings = async () => {
    const { data } = await api.get('/settings/debug-mode')
    debugModeEnabled.value = data.enabled
  }
  const updateDebugSettings = async (enabled) => {
    const { data } = await api.post('/settings/debug-mode', { enabled })
    debugModeEnabled.value = data.enabled
  }
  return { debugModeEnabled, loadDebugSettings, updateDebugSettings }
}
