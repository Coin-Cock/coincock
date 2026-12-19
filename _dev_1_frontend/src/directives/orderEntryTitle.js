export const fieldSelector = [
  'input:is(:not([type]), [type="text"], [type="number"], [type="search"], [type="url"], [type="email"], [type="tel"], [type="date"], [type="time"], [type="datetime-local"], [type="month"], [type="week"]):not(.ghost-input)',
  'textarea',
  'select',
].join(', ')
export const unitSelector = [
  '.suffix:not([data-order-entry-label])',
  '.suffix-percent',
  '.pm-price-suffix-inline',
  '.pm-cents-suffix-inline',
  '.inline-suffix-btn',
  '.quote-toggle',
  '[data-order-entry-unit]',
].join(', ')
const disabledFloatingButtonSelector = '[data-floating-tooltip-disabled]:has(> button:disabled)'
const controlSelector = [
  fieldSelector,
  'button',
  'a[href]',
  'label',
  'output',
  '[role="button"], [role="checkbox"], [role="radio"], [role="switch"], [role="tab"], [role="option"], [role="combobox"]',
  '[aria-disabled="true"]',
  '.read-only-wrapper',
  '.readonly-wrapper',
  '.input-wrapper:is(.disabled, .disabled-mode, .locked-text, :has(:disabled, [readonly]))',
  `.input-wrapper:has(> :is(${fieldSelector}) ~ :is(${unitSelector}))`,
  '.hour-stepper',
  '.input-hint-text',
].join(', ')
const dedicatedTitleSelector = '[title]:not([title=""])'
const cleanups = new WeakMap()

export function findUnitField(unit) {
  for (let field = unit.previousElementSibling; field; field = field.previousElementSibling) {
    if (field.matches(fieldSelector)) return field
  }
  return null
}

function readInputUnit(field) {
  for (let suffix = field.nextElementSibling; suffix; suffix = suffix.nextElementSibling) {
    if (suffix.matches(fieldSelector)) break
    if (
      suffix.matches(unitSelector) &&
      suffix.getClientRects().length &&
      getComputedStyle(suffix).visibility === 'visible'
    ) {
      return (suffix.innerText ?? suffix.textContent).trim().replace(/\s+/g, ' ')
    }
  }
  return ''
}

function readText(field) {
  if (field.tagName === 'SELECT') {
    return Array.from(field.selectedOptions, (option) => option.label).join('\n')
  }
  if (field.matches(fieldSelector)) {
    const value = field.value.trim()
    const unit = readInputUnit(field)
    return [value ? field.value : field.placeholder, unit].filter(Boolean).join(' ')
  }
  return field.innerText ?? field.textContent
}

function findTextField(control) {
  if (control.matches(disabledFloatingButtonSelector)) {
    return control.querySelector(':scope > button:disabled')
  }
  if (control.matches('.input-wrapper')) return control.querySelector(fieldSelector) || control
  return control
}

export const orderEntryTitle = {
  mounted(root) {
    const listeners = new AbortController()
    let hoveredTarget
    let control
    let field
    let generatedTitle
    let originalTitle

    function clearTitle() {
      if (generatedTitle && control.getAttribute('title') === generatedTitle) {
        if (originalTitle === null) control.removeAttribute('title')
        else control.setAttribute('title', originalTitle)
      }
      generatedTitle = undefined
    }

    function hasDedicatedTooltip(element) {
      if (element.closest('.floating-tooltip-trigger:not([data-floating-tooltip-disabled])')) return true
      const titled = element.closest(dedicatedTitleSelector)
      if (titled === control && generatedTitle && titled.getAttribute('title') === generatedTitle) {
        return Boolean(titled.parentElement?.closest(dedicatedTitleSelector))
      }
      return Boolean(titled)
    }

    function refresh() {
      if (
        !control ||
        !root.contains(hoveredTarget) ||
        !control.contains(field) ||
        hasDedicatedTooltip(hoveredTarget) ||
        hasDedicatedTooltip(field)
      ) {
        clearTitle()
        return
      }
      const text = readText(field).trim()
      const currentTitle = control.getAttribute('title')
      if (!text) {
        clearTitle()
      } else if (currentTitle !== text) {
        if (currentTitle !== generatedTitle) originalTitle = currentTitle
        control.setAttribute('title', text)
        generatedTitle = text
      }
    }

    const observer = new MutationObserver(refresh)

    function leave() {
      observer.disconnect()
      clearTitle()
      hoveredTarget = control = field = undefined
    }

    function track(event) {
      const target = event.target
      if (event.pointerType === 'touch' || !(target instanceof Element)) return
      const hoveredUnit = target.closest(unitSelector)
      const nextControl =
        target.closest(disabledFloatingButtonSelector) ||
        target.closest(controlSelector) ||
        (hoveredUnit && findUnitField(hoveredUnit) ? hoveredUnit : null)
      if (!root.contains(nextControl)) {
        leave()
        return
      }
      if (nextControl !== control) {
        leave()
        control = nextControl
        field = findTextField(control)
        // 单位文字和自定义浮窗的启停状态可能在悬停期间变化。
        observer.observe(control.parentElement || control, {
          subtree: true,
          characterData: true,
          childList: true,
          attributes: true,
          attributeFilter: ['class', 'data-floating-tooltip-disabled', 'disabled', 'hidden', 'placeholder', 'style', 'title', 'value'],
        })
      }
      hoveredTarget = target
      refresh()
    }

    function refreshField(event) {
      if (event.target === field) queueMicrotask(refresh)
    }

    const options = { capture: true, signal: listeners.signal }
    root.addEventListener('pointerover', track, options)
    root.addEventListener('pointerleave', leave, { signal: listeners.signal })
    root.addEventListener('input', refreshField, options)
    root.addEventListener('change', refreshField, options)
    cleanups.set(root, () => {
      listeners.abort()
      leave()
    })
  },
  beforeUnmount(root) {
    cleanups.get(root)?.()
    cleanups.delete(root)
  },
}
