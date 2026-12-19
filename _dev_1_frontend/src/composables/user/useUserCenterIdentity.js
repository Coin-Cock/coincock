import { watch } from 'vue'
import { invoke, isTauri } from '@tauri-apps/api/core'
import { getCurrentWindow } from '@tauri-apps/api/window'
import { tGlobal } from '@/i18n'
import { startUserCenterProfileSync, useUserCenterProfile } from './useUserCenterProfile'
import { renderUserCenterAvatar } from './userCenterAvatar'

export function useUserCenterIdentity() {
  startUserCenterProfileSync()
  const { avatarUrl, nickname } = useUserCenterProfile()
  const favicon = document.querySelector('link[rel="icon"]')
  const desktopWindow = isTauri() ? getCurrentWindow() : null

  watch(
    () => nickname.value || tGlobal('ui.authorization.product'),
    (value) => {
      document.title = value
      desktopWindow?.setTitle(value).catch((error) => console.error(error))
    },
    { immediate: true },
  )

  let pendingIcon = Promise.resolve()
  watch(
    avatarUrl,
    (url, _previous, onCleanup) => {
      favicon.href = url
      if (!desktopWindow) return

      let stale = false
      onCleanup(() => { stale = true })
      pendingIcon = pendingIcon
        .then(async () => {
          if (stale) return
          const context = await renderUserCenterAvatar(url)
          if (stale) return
          const { width, height } = context.canvas
          const { data } = context.getImageData(0, 0, width, height)
          await invoke('set_profile_window_icon', { rgba: Array.from(data), width, height })
        })
        .catch((error) => console.error(error))
    },
    { immediate: true },
  )
}
