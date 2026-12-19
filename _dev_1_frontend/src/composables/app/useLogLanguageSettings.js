import { ref } from 'vue'
import api from '@/services/api/client'

export const DEFAULT_LOG_LANGUAGE = 'en'
const logLanguage = ref(DEFAULT_LOG_LANGUAGE)
const savingLogLanguage = ref(false)
let pendingUpdate
let updateRevision = 0

async function loadLogLanguage() {
  if (pendingUpdate) await pendingUpdate
  const revision = updateRevision
  const { data } = await api.get('/settings/log-language')
  if (revision === updateRevision && !pendingUpdate) logLanguage.value = data.language
}

async function updateLogLanguage(language) {
  savingLogLanguage.value = true
  updateRevision += 1
  const save = async () => {
    const { data } = await api.post('/settings/log-language', { language })
    logLanguage.value = data.language
  }
  const request = pendingUpdate ? pendingUpdate.then(save, save) : save()
  pendingUpdate = request
  try {
    await request
  } finally {
    if (pendingUpdate === request) {
      pendingUpdate = undefined
      savingLogLanguage.value = false
    }
  }
}

export function useLogLanguageSettings() {
  return { logLanguage, savingLogLanguage, loadLogLanguage, updateLogLanguage }
}
