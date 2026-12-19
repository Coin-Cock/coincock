import { onBeforeUnmount } from 'vue'
import { getAppScrollViewport } from '@/utils/appScrollViewport'

const DEFAULT_EDGE_DISTANCE = 160
const DEFAULT_MAX_SCROLL_STEP = 32
const DEFAULT_BOTTOM_OBSTRUCTION_SELECTOR = '.app-shell__bottom-bar'

export function useViewportDragAutoScroll(options = {}) {
  const edgeDistance =
    Number.isFinite(Number(options.edgeDistance)) && Number(options.edgeDistance) > 0
      ? Number(options.edgeDistance)
      : DEFAULT_EDGE_DISTANCE
  const maxScrollStep =
    Number.isFinite(Number(options.maxScrollStep)) && Number(options.maxScrollStep) > 0
      ? Number(options.maxScrollStep)
      : DEFAULT_MAX_SCROLL_STEP
  const bottomObstructionSelector =
    typeof options.bottomObstructionSelector === 'string' &&
    options.bottomObstructionSelector.trim()
      ? options.bottomObstructionSelector.trim()
      : DEFAULT_BOTTOM_OBSTRUCTION_SELECTOR

  let active = false
  let listenersAttached = false
  let frameId = 0
  let lastClientY = null

  const cancelFrame = () => {
    if (!frameId || typeof window === 'undefined') return
    window.cancelAnimationFrame(frameId)
    frameId = 0
  }

  const resolveBottomObstructionHeight = () => {
    if (typeof window === 'undefined' || typeof document === 'undefined') return 0
    const obstructionEl = document.querySelector(bottomObstructionSelector)
    if (!(obstructionEl instanceof HTMLElement)) return 0

    const rect = obstructionEl.getBoundingClientRect()
    if (!Number.isFinite(rect.height) || rect.height <= 0) return 0
    if (!Number.isFinite(rect.top) || rect.top >= window.innerHeight) return 0

    return Math.max(0, Math.min(rect.height, window.innerHeight - rect.top))
  }

  const resolveScrollDelta = (viewport) => {
    if (!Number.isFinite(lastClientY)) return 0

    const isBrowserViewport = viewport === window
    const topEdge = isBrowserViewport ? 0 : viewport.getBoundingClientRect().top
    const viewportHeight = isBrowserViewport
      ? window.innerHeight || document.documentElement.clientHeight
      : viewport.clientHeight
    if (!viewportHeight) return 0
    const bottomObstructionHeight = isBrowserViewport ? resolveBottomObstructionHeight() : 0
    const effectiveBottomEdge = topEdge + Math.max(edgeDistance, viewportHeight - bottomObstructionHeight)

    const topDistance = lastClientY - topEdge
    if (topDistance <= edgeDistance) {
      const ratio = Math.min(1, (edgeDistance - topDistance) / edgeDistance)
      return -Math.max(1, Math.round(ratio * maxScrollStep))
    }

    const bottomDistance = effectiveBottomEdge - lastClientY
    if (bottomDistance <= edgeDistance) {
      const ratio = Math.min(1, (edgeDistance - bottomDistance) / edgeDistance)
      return Math.max(1, Math.round(ratio * maxScrollStep))
    }

    return 0
  }

  const tickScroll = () => {
    frameId = 0
    if (!active) return

    const viewport = getAppScrollViewport()
    const delta = resolveScrollDelta(viewport)
    if (delta) {
      viewport.scrollBy({
        top: delta,
        left: 0,
        behavior: 'auto',
      })
    }

    frameId = window.requestAnimationFrame(tickScroll)
  }

  const queueFrame = () => {
    if (!active || typeof window === 'undefined' || frameId) return
    frameId = window.requestAnimationFrame(tickScroll)
  }

  const updatePointer = (clientY) => {
    if (!Number.isFinite(clientY)) return
    lastClientY = clientY
    queueFrame()
  }

  const handleWindowDragOver = (event) => {
    updatePointer(Number(event?.clientY))
  }

  function stopViewportDragAutoScroll() {
    active = false
    lastClientY = null

    if (listenersAttached && typeof window !== 'undefined') {
      window.removeEventListener('dragover', handleWindowDragOver)
      window.removeEventListener('drop', stopViewportDragAutoScroll)
      window.removeEventListener('dragend', stopViewportDragAutoScroll)
      listenersAttached = false
    }

    cancelFrame()
  }

  const ensureListeners = () => {
    if (listenersAttached || typeof window === 'undefined') return
    window.addEventListener('dragover', handleWindowDragOver)
    window.addEventListener('drop', stopViewportDragAutoScroll)
    window.addEventListener('dragend', stopViewportDragAutoScroll)
    listenersAttached = true
  }

  const startViewportDragAutoScroll = (event) => {
    if (typeof window === 'undefined') return
    active = true
    ensureListeners()
    updatePointer(Number(event?.clientY))
  }

  const updateViewportDragAutoScroll = (event) => {
    if (!active) return
    updatePointer(Number(event?.clientY))
  }

  onBeforeUnmount(() => {
    stopViewportDragAutoScroll()
  })

  return {
    startViewportDragAutoScroll,
    updateViewportDragAutoScroll,
    stopViewportDragAutoScroll,
  }
}
