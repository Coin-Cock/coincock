import { isTauri } from '@tauri-apps/api/core'
import { isWebsiteDemo } from '@/websiteDemo/mode'

export const isNative = !isWebsiteDemo && isTauri()
export const isIPad = /iPad/i.test(navigator.userAgent) ||
  (/Macintosh/i.test(navigator.userAgent) && navigator.maxTouchPoints > 1)
export const isAppleMobile = isIPad || /iPhone|iPod/i.test(navigator.userAgent)
export const isAndroidNative = isNative && /Android/i.test(navigator.userAgent)
export const isMobile = isAndroidNative
export const isDesktop = isNative && !isMobile
export const isAppleWebBuild = import.meta.env.MODE === 'apple-web'
export const isAppleStandalone = !isNative && isAppleMobile &&
  (navigator.standalone === true || window.matchMedia('(display-mode: standalone)').matches)
