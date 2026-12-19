import { fitTextSize, readInlineProperty } from './fitTextSize.js'
import { unitSelector } from './orderEntryTitle.js'

const buttonSelector = `button:not(:is(${unitSelector})), .segmented-control label[for]`
const scopeSelector = '[data-fit-button-text-scope]'
const fittedScopes = new WeakMap()
const roundingAllowance = 0.5

function readBounds(element, style) {
  const rect = element.getBoundingClientRect()
  // 文字可以使用内边距的空白，边框以内仍然完整可见。
  return {
    left: rect.left + parseFloat(style.borderLeftWidth),
    right: rect.right - parseFloat(style.borderRightWidth),
    top: rect.top + parseFloat(style.borderTopWidth),
    bottom: rect.bottom - parseFloat(style.borderBottomWidth),
  }
}

function readText(button) {
  const walker = document.createTreeWalker(button, NodeFilter.SHOW_TEXT)
  const fragments = []
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const parent = node.parentElement
    if (!node.data.trim() || parent.closest('svg, .sr-only, .visually-hidden')) continue
    const range = document.createRange()
    range.selectNodeContents(node)
    if (!range.getClientRects().length) continue
    const clippingParents = []
    for (let element = parent; element !== button; element = element.parentElement) {
      const style = getComputedStyle(element)
      if (style.display !== 'contents' && /^(hidden|clip|auto|scroll)$/.test(style.overflowX)) {
        clippingParents.push(element)
      }
    }
    fragments.push({ parent, range, clippingParents })
  }
  return fragments
}

function containsText(button, fragments) {
  const bounds = readBounds(button, getComputedStyle(button))
  return fragments.every(({ range, clippingParents }) => {
    const horizontal = clippingParents.reduce(({ left, right }, element) => {
      const inner = readBounds(element, getComputedStyle(element))
      return { left: Math.max(left, inner.left), right: Math.min(right, inner.right) }
    }, bounds)
    return Array.from(range.getClientRects()).every(
      (rect) =>
        rect.left >= horizontal.left - roundingAllowance &&
        rect.right <= horizontal.right + roundingAllowance &&
        rect.top >= bounds.top - roundingAllowance &&
        rect.bottom <= bounds.bottom + roundingAllowance,
    )
  })
}

function fitButton(button, restorePrevious) {
  const resumeTransition = readInlineProperty(button, 'transition-property')
  const suspendTransition = () => button.style.setProperty('transition-property', 'none', 'important')
  if (restorePrevious) {
    suspendTransition()
    restorePrevious()
  }

  const restore = measureButton(button, suspendTransition)
  if (restorePrevious || restore) {
    // 提交此次排版后再恢复按钮的颜色等过渡效果。
    void button.offsetHeight
    resumeTransition()
  }
  return restore
}

function measureButton(button, suspendTransition) {
  if (!button.getClientRects().length || !button.clientWidth || !button.clientHeight) return
  const fragments = readText(button)
  if (!fragments.length || containsText(button, fragments)) return

  suspendTransition()
  button.setAttribute('data-fit-button-text-overflow', '')
  const restoreLayout = () => button.removeAttribute('data-fit-button-text-overflow')
  if (containsText(button, fragments)) return restoreLayout

  const sizes = [...new Set([button, ...fragments.map(({ parent }) => parent)])].map((element) => ({
    element,
    fontSize: parseFloat(getComputedStyle(element).fontSize),
    restore: readInlineProperty(element, 'font-size'),
  }))
  fitTextSize(sizes, () => containsText(button, fragments))
  return () => {
    restoreLayout()
    sizes.forEach(({ restore }) => restore())
  }
}

function observeButtons(root) {
  const buttons = new Map()
  let frame = 0

  const refresh = () => {
    frame = 0
    if (!root.isConnected) return
    const current = new Set(
      Array.from(root.querySelectorAll(buttonSelector)).filter(
        (button) => button.closest(scopeSelector) === root,
      ),
    )
    for (const [button, restore] of buttons) {
      if (current.has(button)) continue
      resize.unobserve(button)
      restore?.()
      buttons.delete(button)
    }
    for (const button of current) {
      if (!buttons.has(button)) resize.observe(button)
      buttons.set(button, fitButton(button, buttons.get(button)))
    }
  }

  const schedule = () => {
    if (!frame) frame = requestAnimationFrame(refresh)
  }
  const resize = new ResizeObserver(schedule)
  const mutations = new MutationObserver((records) => {
    const affectsButtons = ({ type, target, addedNodes, removedNodes }) => {
      const element = target.nodeType === Node.ELEMENT_NODE ? target : target.parentElement
      if (element?.closest(buttonSelector)) return true
      if (type === 'attributes') {
        return element === document.documentElement || Boolean(element?.querySelector(buttonSelector))
      }
      return [...addedNodes, ...removedNodes].some(
        (node) =>
          node.nodeType === Node.ELEMENT_NODE &&
          (node.matches(buttonSelector) || node.querySelector(buttonSelector)),
      )
    }
    if (records.some(affectsButtons)) schedule()
  })
  resize.observe(root)
  mutations.observe(root, {
    subtree: true,
    childList: true,
    characterData: true,
    attributes: true,
    attributeFilter: ['class', 'hidden', 'disabled', 'lang'],
  })
  mutations.observe(document.documentElement, { attributes: true, attributeFilter: ['lang'] })
  document.fonts.addEventListener('loadingdone', schedule)
  schedule()

  return () => {
    cancelAnimationFrame(frame)
    resize.disconnect()
    mutations.disconnect()
    document.fonts.removeEventListener('loadingdone', schedule)
    for (const restore of buttons.values()) restore?.()
  }
}

export const fitButtonText = {
  mounted(root) {
    root.setAttribute('data-fit-button-text-scope', '')
    fittedScopes.set(root, observeButtons(root))
  },
  beforeUnmount(root) {
    fittedScopes.get(root)?.()
    fittedScopes.delete(root)
    root.removeAttribute('data-fit-button-text-scope')
  },
}
