import { computed, inject, onBeforeUnmount, onMounted, provide, ref, watchEffect } from 'vue'
import { isAppleStandalone, isIPad, isMobile } from '@/services/api/clientPlatform'

const previewDevice = import.meta.env.DEV ? document.documentElement.dataset.previewDevice : ''
const mobile = Boolean(previewDevice || isMobile || isAppleStandalone)
const phone = mobile && (previewDevice ? previewDevice !== 'ipad' : !isIPad)
const orientation = window.matchMedia('(orientation: landscape)')

export function provideMobileLayout() {
  const landscape = ref(orientation.matches)
  const tabletDesktop = computed(() => mobile && !phone && landscape.value)
  const compact = computed(() => mobile && !tabletDesktop.value)
  const updateOrientation = (event) => { landscape.value = event.matches }
  if (mobile) {
    onMounted(() => orientation.addEventListener('change', updateOrientation))
    onBeforeUnmount(() => orientation.removeEventListener('change', updateOrientation))
    watchEffect(() => {
      document.documentElement.classList.toggle('is-app-mobile', mobile)
      document.documentElement.classList.toggle('is-app-mobile-compact', compact.value)
      document.documentElement.classList.toggle('is-tablet-desktop-layout', tabletDesktop.value)
    })
  }
  provide('mobileLayout', { mobile, phone, compact, tabletDesktop })
}

export function useMobileLayout() {
  return inject('mobileLayout')
}
