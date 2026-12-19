import { fitTextSize, readInlineProperty } from './fitTextSize.js'
import { findUnitField, unitSelector } from './orderEntryTitle.js'

const fittedPanels = new WeakMap()
const roundingAllowance = 0.25

function fitUnit(unit, field) {
  const wrapper = unit.parentElement
  if (!wrapper.clientWidth || !unit.getClientRects().length || !unit.textContent.trim()) return

  const wrapperStyle = getComputedStyle(wrapper)
  const unitStyle = getComputedStyle(unit)
  const fieldStyle = getComputedStyle(field)
  const wrapperRect = wrapper.getBoundingClientRect()
  const right = wrapperRect.right - parseFloat(wrapperStyle.borderRightWidth)
  const left = wrapperRect.left + parseFloat(wrapperStyle.borderLeftWidth)
  const absolute = unitStyle.position === 'absolute'
  const rightPadding = parseFloat(fieldStyle.paddingRight)
  const inputLeft = field.getBoundingClientRect().left
  // 给输入值留出约两个字符的空间，极窄时也给单位留出一部分空间。
  const inputSpace = Math.min(parseFloat(fieldStyle.fontSize), (right - inputLeft) / 3)
  const textLeft = Math.max(left, inputLeft + Math.max(0, inputSpace))
  const range = document.createRange()
  range.selectNodeContents(unit)

  function fits() {
    const unitRect = unit.getBoundingClientRect()
    const fieldRect = field.getBoundingClientRect()
    const textRight = Math.min(right, unitRect.right)
    const reservedLeft = absolute && rightPadding && unitRect.right <= fieldRect.right
      ? Math.max(textLeft, fieldRect.right - rightPadding)
      : textLeft
    return Array.from(range.getClientRects()).every(
      (rect) =>
        rect.left >= Math.max(reservedLeft, unitRect.left) - roundingAllowance &&
        rect.right <= textRight + roundingAllowance,
    )
  }

  if (fits()) return
  const restore = readInlineProperty(unit, 'font-size')
  fitTextSize([{ element: unit, fontSize: parseFloat(unitStyle.fontSize) }], fits)
  return restore
}

function observeUnits(root) {
  const units = new Map()
  let frame = 0

  function refresh() {
    frame = 0
    if (!root.isConnected) return

    const current = new Set()
    const wrappers = new Set()
    for (const unit of root.querySelectorAll(unitSelector)) {
      const field = findUnitField(unit)
      if (!field) continue
      current.add(unit)
      wrappers.add(unit.parentElement)
      if (!units.has(unit)) {
        resize.observe(unit)
        const restoreWhiteSpace = readInlineProperty(unit, 'white-space')
        unit.style.setProperty('white-space', 'nowrap')
        units.set(unit, { restoreWhiteSpace })
      }
      const state = units.get(unit)
      state.restoreFontSize?.()
      state.restoreFontSize = fitUnit(unit, field)
    }

    for (const [unit, state] of units) {
      if (current.has(unit)) continue
      resize.unobserve(unit)
      state.restoreFontSize?.()
      state.restoreWhiteSpace()
      units.delete(unit)
    }
    for (const wrapper of observedWrappers) {
      if (!wrappers.has(wrapper)) resize.unobserve(wrapper)
    }
    for (const wrapper of wrappers) {
      if (!observedWrappers.has(wrapper)) resize.observe(wrapper)
    }
    observedWrappers = wrappers
  }

  function schedule() {
    if (!frame) frame = requestAnimationFrame(refresh)
  }

  let observedWrappers = new Set()
  const resize = new ResizeObserver(schedule)
  const mutations = new MutationObserver((records) => {
    const affectsUnits = ({ type, target, addedNodes, removedNodes }) => {
      const element = target.nodeType === Node.ELEMENT_NODE ? target : target.parentElement
      if (element?.closest(unitSelector) || observedWrappers.has(element)) return true
      if (type === 'attributes') {
        return element === document.documentElement ||
          observedWrappers.has(element?.parentElement) ||
          Boolean(element?.querySelector(unitSelector))
      }
      return [...addedNodes, ...removedNodes].some(
        (node) =>
          node.nodeType === Node.ELEMENT_NODE &&
          (node.matches(unitSelector) || node.querySelector(unitSelector)),
      )
    }
    if (records.some(affectsUnits)) schedule()
  })
  mutations.observe(document.documentElement, { attributes: true, attributeFilter: ['lang'] })
  resize.observe(root)
  mutations.observe(root, {
    subtree: true,
    childList: true,
    characterData: true,
    attributes: true,
    attributeFilter: ['class', 'hidden'],
  })
  document.fonts.addEventListener('loadingdone', schedule)
  schedule()

  return () => {
    cancelAnimationFrame(frame)
    resize.disconnect()
    mutations.disconnect()
    document.fonts.removeEventListener('loadingdone', schedule)
    for (const { restoreFontSize, restoreWhiteSpace } of units.values()) {
      restoreFontSize?.()
      restoreWhiteSpace()
    }
  }
}

export const fitInputUnitText = {
  mounted(root) {
    fittedPanels.set(root, observeUnits(root))
  },
  beforeUnmount(root) {
    fittedPanels.get(root)?.()
    fittedPanels.delete(root)
  },
}
