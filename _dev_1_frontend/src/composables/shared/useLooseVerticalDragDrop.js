export function resolveLooseVerticalDropTarget({
  containerEl,
  itemSelector,
  sourceId = '',
  clientY,
  getItemId,
  allowItem,
}) {
  if (!(containerEl instanceof HTMLElement) || !itemSelector) return null

  const normalizedSourceId = String(sourceId || '').trim()
  const itemElements = Array.from(containerEl.querySelectorAll(itemSelector)).filter(
    (element) => element instanceof HTMLElement,
  )
  const candidates = []

  itemElements.forEach((element) => {
    const targetId = String(
      typeof getItemId === 'function' ? getItemId(element) : element.dataset?.dragId || '',
    ).trim()
    if (!targetId || targetId === normalizedSourceId) return
    if (typeof allowItem === 'function' && !allowItem({ element, targetId })) return

    const rect = element.getBoundingClientRect()
    if (!Number.isFinite(rect.top) || !Number.isFinite(rect.height)) return
    candidates.push({ targetId, rect })
  })

  if (!candidates.length) return null
  candidates.sort((left, right) => {
    const topDelta = left.rect.top - right.rect.top
    if (Math.abs(topDelta) > 0.5) return topDelta
    return left.rect.left - right.rect.left
  })

  const containerRect = containerEl.getBoundingClientRect()
  let pointerY = Number(clientY)
  if (!Number.isFinite(pointerY)) pointerY = containerRect.bottom
  if (Number.isFinite(containerRect.top) && Number.isFinite(containerRect.bottom)) {
    pointerY = Math.min(Math.max(pointerY, containerRect.top), containerRect.bottom)
  }

  const beforeCandidate = candidates.find(({ rect }) => pointerY < rect.top + rect.height / 2)
  if (beforeCandidate) {
    return {
      targetId: beforeCandidate.targetId,
      placement: 'before',
    }
  }

  const lastCandidate = candidates[candidates.length - 1]
  return {
    targetId: lastCandidate.targetId,
    placement: 'after',
  }
}

export function createLooseVerticalDragWindowController({
  isActive,
  onDragOver,
  onDrop,
  onDragEnd,
} = {}) {
  let listenersAttached = false

  const sessionActive = () => (typeof isActive === 'function' ? Boolean(isActive()) : true)

  const allowMove = (event) => {
    event?.preventDefault?.()
    if (event?.dataTransfer) event.dataTransfer.dropEffect = 'move'
  }

  const handleWindowDragOver = (event) => {
    if (!sessionActive()) return
    const handled = typeof onDragOver === 'function' ? onDragOver(event) : false
    if (handled) allowMove(event)
  }

  const handleWindowDrop = (event) => {
    if (!sessionActive()) return
    const handled = typeof onDrop === 'function' ? onDrop(event) : false
    if (handled) {
      event?.preventDefault?.()
      event?.stopPropagation?.()
    }
    stop()
  }

  const handleWindowDragEnd = (event) => {
    if (sessionActive() && typeof onDragEnd === 'function') onDragEnd(event)
    stop()
  }

  function start() {
    if (listenersAttached || typeof window === 'undefined') return
    window.addEventListener('dragover', handleWindowDragOver, true)
    window.addEventListener('drop', handleWindowDrop, true)
    window.addEventListener('dragend', handleWindowDragEnd, true)
    listenersAttached = true
  }

  function stop() {
    if (!listenersAttached || typeof window === 'undefined') return
    window.removeEventListener('dragover', handleWindowDragOver, true)
    window.removeEventListener('drop', handleWindowDrop, true)
    window.removeEventListener('dragend', handleWindowDragEnd, true)
    listenersAttached = false
  }

  return {
    start,
    stop,
  }
}

export function createDocumentPointerDragController({
  isActive,
  onMove,
  onEnd,
  onCancel,
  documentDraggingClass = '',
} = {}) {
  let listenersAttached = false
  let activePointerId = null
  let captureTarget = null

  const sessionActive = () => (typeof isActive === 'function' ? Boolean(isActive()) : true)

  const setDocumentDraggingClass = (enabled) => {
    const className = String(documentDraggingClass || '').trim()
    if (!className || typeof document === 'undefined') return
    document.body?.classList?.toggle(className, enabled)
    document.documentElement?.classList?.toggle(className, enabled)
  }

  const isSamePointer = (event) => activePointerId === null || event?.pointerId === activePointerId

  const leftButtonHeld = (event) => {
    if (event?.pointerType && event.pointerType !== 'mouse') return true
    return typeof event?.buttons !== 'number' || (event.buttons & 1) === 1
  }

  const addListeners = () => {
    if (listenersAttached || typeof window === 'undefined') return
    window.addEventListener('pointermove', handlePointerMove, true)
    window.addEventListener('pointerup', handlePointerEnd, true)
    window.addEventListener('pointercancel', handlePointerCancel, true)
    window.addEventListener('blur', handleWindowBlur, true)
    listenersAttached = true
  }

  const removeListeners = () => {
    if (!listenersAttached || typeof window === 'undefined') return
    window.removeEventListener('pointermove', handlePointerMove, true)
    window.removeEventListener('pointerup', handlePointerEnd, true)
    window.removeEventListener('pointercancel', handlePointerCancel, true)
    window.removeEventListener('blur', handleWindowBlur, true)
    listenersAttached = false
  }

  const releasePointerCapture = () => {
    if (activePointerId === null) return
    try {
      captureTarget?.releasePointerCapture?.(activePointerId)
    } catch {
      // ignore stale pointer capture
    }
  }

  const stop = () => {
    setDocumentDraggingClass(false)
    releasePointerCapture()
    removeListeners()
    activePointerId = null
    captureTarget = null
  }

  function handlePointerMove(event) {
    if (!isSamePointer(event)) return
    if (!sessionActive()) {
      stop()
      return
    }
    if (!leftButtonHeld(event)) {
      handlePointerEnd(event)
      return
    }
    event?.preventDefault?.()
    if (typeof onMove === 'function') onMove(event)
  }

  function handlePointerEnd(event) {
    if (!isSamePointer(event)) return
    event?.preventDefault?.()
    if (sessionActive() && typeof onEnd === 'function') onEnd(event)
    stop()
  }

  function handlePointerCancel(event) {
    if (!isSamePointer(event)) return
    if (sessionActive() && typeof onCancel === 'function') onCancel(event)
    stop()
  }

  function handleWindowBlur(event) {
    if (sessionActive() && typeof onCancel === 'function') onCancel(event)
    stop()
  }

  function start(event) {
    if (typeof window === 'undefined') return false
    if (event?.button !== undefined && event.button !== 0) return false
    activePointerId = event?.pointerId ?? null
    captureTarget = event?.currentTarget instanceof Element ? event.currentTarget : null
    try {
      if (activePointerId !== null) captureTarget?.setPointerCapture?.(activePointerId)
    } catch {
      // ignore unavailable pointer capture
    }
    addListeners()
    setDocumentDraggingClass(true)
    event?.preventDefault?.()
    return true
  }

  return {
    start,
    stop,
  }
}
