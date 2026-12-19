import { ref } from 'vue'
import api from '@/services/api/client'
import { tGlobal } from '@/i18n'

const RESULT_KEY = 'tools_futures_parameters_latest_result'
const storedResult = () => {
  try {
    return JSON.parse(localStorage.getItem(RESULT_KEY) || 'null')
  } catch {
    return null
  }
}
export const bulkRunning = ref(false)
export const bulkResult = ref(storedResult())
export const bulkStatusKnown = ref(false)
export const bulkTransportError = ref('')
let polling = null
let submitting = false

const acceptJob = (job) => {
  bulkStatusKnown.value = true
  bulkTransportError.value = ''
  bulkRunning.value = job.status === 'RUNNING'
  if (['COMPLETED', 'FAILED'].includes(job.status)) {
    bulkResult.value = job
    localStorage.setItem(RESULT_KEY, JSON.stringify(job))
  }
}

export const syncBulkJob = async () => {
  if (submitting) return
  try {
    const { data } = await api.get('/tools/futures-parameters/job')
    if (!submitting) acceptJob(data)
  } catch {
    bulkTransportError.value = 'status_failed'
  } finally {
    if (bulkRunning.value || !bulkStatusKnown.value || bulkTransportError.value) schedulePoll()
  }
}

function schedulePoll() {
  if (polling) return
  polling = setTimeout(() => {
    polling = null
    void syncBulkJob()
  }, 1500)
}

export const executeBulkJob = async (payload) => {
  if (submitting || bulkRunning.value) return
  submitting = true
  bulkRunning.value = true
  try {
    const { data } = await api.post('/tools/futures-parameters/job', payload)
    acceptJob(data)
  } catch (error) {
    // 请求可能已经被后端接受；先查询任务，禁止直接解除重复执行的保护。
    bulkStatusKnown.value = false
    bulkTransportError.value = error.response?.data?.detail?.code || 'status_failed'
    if (error.response && bulkTransportError.value !== 'already_running') {
      alert(tGlobal(`ui.app.text.utility_bulk_${error.response.data?.detail?.code || 'execution_failed'}`))
    }
  } finally {
    submitting = false
    schedulePoll()
  }
}
