import { invoke } from '@tauri-apps/api/core'
import { getVersion } from '@tauri-apps/api/app'
import { ref } from 'vue'
import api from '@/services/api/client'
import { authorizationState, serverAddress } from '@/services/api/connection'
import { isAndroidNative, isAppleWebBuild, isDesktop } from '@/services/api/clientPlatform'
import { runWithTwoStep } from '@/services/api/twoStepVerification'
import { useVersionInfo } from '@/composables/app/useVersionInfo'
import { serverUpdateProgress, systemPowerState } from '@/composables/app/systemPowerState'

const endpoint = '/system/update'
const job = ref(null)
const plan = ref(null)
const desktop = ref(null)
const checking = ref(false)
const busy = ref(false)
let pollRequest
let checkRequest

export const softwareUpdateJob = job
export const isDesktopFrontendUpdate = (current) => Boolean(current?.frontend && !current.apple_web)
export const isServerUpdateActive = (current) => current?.backend &&
  ['installing', 'restarting', 'awaiting_frontend', 'rolling_back'].includes(current.status)

async function desktopInfo(tag) {
  const result = isDesktop ? await invoke('desktop_update_info', { tag: tag ?? null }) : null
  desktop.value = result
  return result
}

export async function hasPendingSoftwareUpdate(server) {
  if (!server || !isDesktop) return false
  try {
    const local = await invoke('desktop_update_info', { tag: null })
    return local?.pending?.server === server
  } catch {
    return false
  }
}

async function readJob({ ifUnchanged = false } = {}) {
  const previous = job.value
  const address = serverAddress.value
  const { data } = await api.get(`${endpoint}/status`)
  if (address !== serverAddress.value || (ifUnchanged && previous !== job.value)) return
  job.value = data.id ? data : null
  return job.value
}

export async function pollSoftwareUpdate(loadVersionInfo, { discover = false } = {}) {
  if (authorizationState.value !== 'authorized' || pollRequest) return
  if (!discover && !desktop.value?.pending && !['installing', 'restarting', 'awaiting_frontend', 'rolling_back'].includes(job.value?.status)) return
  const address = serverAddress.value
  pollRequest = (async () => {
    const previous = job.value
    const current = await readJob({ ifUnchanged: true })
    if (current === undefined) return
    const local = await desktopInfo(current?.tag)
    if (address !== serverAddress.value) return
    if (local?.pending?.server === address && local.outcome) {
      const id = local.pending.id
      if (current?.id === id && current.status === 'awaiting_frontend') {
        await api.post(`${endpoint}/frontend-result`, {
          id, version: local.version, installed: local.outcome === 'installed',
        })
        await readJob()
      }
      if (job.value?.id === id && job.value.status === 'failed' && local.outcome === 'installed') {
        await invoke('desktop_update_rollback', { id })
      } else if (local.outcome !== 'rollback_failed' && job.value?.id === id && ['finished', 'failed'].includes(job.value.status)) {
        await invoke('desktop_update_clear_result', { id })
        await desktopInfo(job.value.tag)
      }
    }
    if (job.value?.status === 'finished' && previous?.status !== 'finished') {
      if (isAppleWebBuild && job.value.apple_web && previous?.id === job.value.id) {
        window.location.reload()
        return
      }
      await loadVersionInfo({ force: true })
      if (plan.value) plan.value = { ...plan.value, current: job.value.version, available: false }
    }
  })()
  try {
    await pollRequest
  } catch {
    // The server can be briefly unreachable during systemd activation.
  } finally {
    pollRequest = null
  }
}

export function resetSoftwareUpdate() {
  job.value = null
  plan.value = null
  desktop.value = null
}

export function useSoftwareUpdate() {
  const { loadVersionInfo } = useVersionInfo()

  function check() {
    if (checkRequest) return checkRequest
    checking.value = true
    const address = serverAddress.value
    checkRequest = (async () => {
      const local = await desktopInfo()
      const mobile = isAndroidNative
        ? { mobile_platform: 'android', mobile_version: await getVersion() }
        : {}
      const { data } = await api.get(`${endpoint}/check`, {
        params: {
          frontend_version: local?.supported ? local.version : undefined,
          apple_web: isAppleWebBuild,
          ...mobile,
        },
        timeout: 55000,
      })
      if (address !== serverAddress.value) return
      plan.value = data
      await pollSoftwareUpdate(loadVersionInfo, { discover: true })
    })().finally(() => {
      checking.value = false
      checkRequest = null
    })
    return checkRequest
  }

  async function withBusy(action) {
    if (busy.value) return
    busy.value = true
    try {
      return await action()
    } finally {
      busy.value = false
    }
  }

  async function readDownload() {
    const deadline = Date.now() + 10 * 60 * 1000
    while (Date.now() < deadline) {
      const current = await readJob()
      if (current?.status === 'downloaded') return
      if (current?.status !== 'downloading') throw new Error('UPDATE_DOWNLOAD_FAILED')
      await new Promise((resolve) => setTimeout(resolve, 750))
    }
    throw new Error('UPDATE_DOWNLOAD_TIMEOUT')
  }

  function download() {
    return withBusy(async () => {
      const target = plan.value
      const payload = {
        tag: target.tag, frontend_version: desktop.value?.supported ? desktop.value.version : null,
        apple_web: isAppleWebBuild,
      }
      const response = await runWithTwoStep('system_upgrade_download', () =>
        api.post(`${endpoint}/download`, payload, { timeout: 55000 }),
      )
      if (!response) return
      const { data } = response
      job.value = data
      const result = await Promise.allSettled([
        readDownload(),
        isDesktopFrontendUpdate(data) ? invoke('desktop_update_download', { tag: data.tag }) : Promise.resolve(),
      ])
      if (result.some((item) => item.status === 'rejected')) {
        if (isDesktopFrontendUpdate(data)) await invoke('desktop_update_discard', { tag: data.tag })
        if (['downloaded', 'failed'].includes(job.value?.status)) {
          await api.post(`${endpoint}/discard`, { id: data.id })
          job.value = null
        }
        throw new Error('UPDATE_DOWNLOAD_FAILED')
      }
      await desktopInfo(data.tag)
    })
  }

  function discard() {
    return withBusy(async () => {
      const { id, tag } = job.value
      if (isDesktopFrontendUpdate(job.value)) await invoke('desktop_update_discard', { tag })
      await api.post(`${endpoint}/discard`, { id })
      job.value = null
      await check()
    })
  }

  function openMobileDownload() {
    return withBusy(async () => {
      if (isAndroidNative && plan.value?.mobile_update) {
        const { tag, platform } = plan.value.mobile_update
        const version = await getVersion()
        const response = await runWithTwoStep('system_upgrade_download', () =>
          api.post(`${endpoint}/mobile-download`, { tag, platform, version }, { timeout: 55000 }),
        )
        if (!response) return
        await invoke('open_mobile_update', { tag: response.data.tag })
      }
    })
  }

  async function loadPreview(id) {
    const { data } = await api.get(`${endpoint}/preview`, { params: { id } })
    return data
  }

  function install(id) {
    return withBusy(async () => {
      const current = job.value
      if (current?.id !== id || current.status !== 'downloaded') return
      const desktopFrontend = isDesktopFrontendUpdate(current)
      if (desktopFrontend) await invoke('desktop_update_preflight')
      const response = await runWithTwoStep('system_upgrade', () =>
        api.post(`${endpoint}/install`, { id: current.id }),
      )
      if (!response) return
      job.value = response.data
      if (current.backend) {
        serverUpdateProgress.value = response.data.progress
        systemPowerState.value = 'updating'
      }
      if (!desktopFrontend) {
        if (response.data.status === 'finished') {
          if (isAppleWebBuild && current.apple_web) {
            window.location.reload()
            return
          }
          await loadVersionInfo({ force: true })
          await check()
        }
        return
      }
      try {
        await invoke('desktop_update_install', {
          id: current.id, tag: current.tag, server: serverAddress.value,
        })
      } catch (error) {
        await api.post(`${endpoint}/frontend-result`, {
          id: current.id, version: desktop.value.version, installed: false,
        })
        throw error
      }
    })
  }

  return { job, plan, desktop, checking, busy, check, download, discard, loadPreview, install, openMobileDownload }
}
