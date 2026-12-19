import { ref } from 'vue'
import { usePageRefreshStatus } from '@/composables/app/usePageRefresh'
import api from '@/services/api/client'

const versionInfo = ref({
  versionText: '',
  currentVersionText: '',
  releaseBlocks: [],
})
const versionInfoLoaded = ref(false)
let pendingVersionInfoRequest = null
const pendingVersionReleaseBlockRequests = new Map()

const normalizeReleaseBlockPayload = (payload) => ({
  versionText: String(payload?.version ?? ''),
  versionLogs: payload?.version_logs ?? {},
  contentLoaded: payload?.content_loaded === true,
})

const normalizeVersionInfoPayload = (payload) => ({
  versionText: String(payload?.version_text ?? ''),
  currentVersionText: String(payload?.current_version_text ?? ''),
  releaseBlocks: Array.isArray(payload?.release_blocks)
    ? payload.release_blocks.map((block) => normalizeReleaseBlockPayload(block))
    : [],
})

const mergeLoadedReleaseBlock = (loadedBlock) => {
  versionInfo.value = {
    ...versionInfo.value,
    releaseBlocks: versionInfo.value.releaseBlocks.map((block) =>
      block.versionText === loadedBlock.versionText ? loadedBlock : block,
    ),
  }
}

const latestReleaseVersionText = () => versionInfo.value.releaseBlocks[0]?.versionText || ''

export function useVersionInfo() {
  const isPageRefreshing = usePageRefreshStatus()
  const loadVersionInfo = async ({ force = false } = {}) => {
    if (!force && versionInfoLoaded.value && !isPageRefreshing()) return versionInfo.value
    if (pendingVersionInfoRequest) return pendingVersionInfoRequest

    pendingVersionInfoRequest = api
      .get('/system/version-info', { timeout: 5000 })
      .then(({ data }) => {
        versionInfo.value = normalizeVersionInfoPayload(data)
        versionInfoLoaded.value = true
        return versionInfo.value
      })
      .finally(() => {
        pendingVersionInfoRequest = null
      })

    return pendingVersionInfoRequest
  }

  const loadVersionReleaseBlock = async (versionText) => {
    const normalizedVersionText = String(versionText || '').trim()
    if (!normalizedVersionText) return null

    const existingBlock = versionInfo.value.releaseBlocks.find(
      (block) => block.versionText === normalizedVersionText,
    )
    if (existingBlock?.contentLoaded) return existingBlock
    if (pendingVersionReleaseBlockRequests.has(normalizedVersionText)) {
      return pendingVersionReleaseBlockRequests.get(normalizedVersionText)
    }

    const pendingRequest = api
      .get('/system/version-release-block', {
        params: { version: normalizedVersionText },
        timeout: 5000,
      })
      .then(({ data }) => {
        const loadedBlock = normalizeReleaseBlockPayload(data)
        if (loadedBlock.versionText === latestReleaseVersionText()) {
          mergeLoadedReleaseBlock(loadedBlock)
        }
        return loadedBlock
      })
      .finally(() => {
        pendingVersionReleaseBlockRequests.delete(normalizedVersionText)
      })

    pendingVersionReleaseBlockRequests.set(normalizedVersionText, pendingRequest)
    return pendingRequest
  }

  return {
    versionInfo,
    versionInfoLoaded,
    loadVersionInfo,
    loadVersionReleaseBlock,
  }
}
