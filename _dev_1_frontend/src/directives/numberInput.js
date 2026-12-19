const numberInputHandlers = new WeakMap()
const eventTypes = ['focus', 'keydown', 'beforeinput', 'input', 'paste', 'drop']

const disallowsNegative = (input) => input.min !== '' && Number(input.min) >= 0

function insertedText(event) {
  switch (event.type) {
    case 'keydown':
      if (event.ctrlKey || event.metaKey || event.altKey) return ''
      if (event.key === 'Subtract') return '-'
      return event.key?.length === 1 ? event.key : ''
    case 'paste':
      return event.clipboardData?.getData('text/plain')
    case 'drop':
      return event.dataTransfer?.getData('text/plain')
    default:
      return event.data ?? event.dataTransfer?.getData('text/plain')
  }
}

export const numberInput = {
  mounted(input) {
    let previousValue = input.value
    const hasForbiddenSyntax = (text) =>
      /[eE]/.test(text) || (disallowsNegative(input) && text.includes('-'))

    const handle = (event) => {
      if (input.type !== 'number') return

      if (event.type === 'input') {
        // 原生步进、撤销和程序回填可以用指数表示同一个数值。
        const inserted = event.inputType?.startsWith('insert')
        if (
          hasForbiddenSyntax(insertedText(event) ?? '') ||
          (inserted && hasForbiddenSyntax(input.value)) ||
          (disallowsNegative(input) && input.value.startsWith('-'))
        ) {
          input.value = previousValue
          event.stopImmediatePropagation()
          return
        }
        previousValue = input.value
        return
      }

      previousValue = input.value
      if (event.type === 'focus') return

      const text = insertedText(event)
      if (text && hasForbiddenSyntax(text)) event.preventDefault()
    }

    for (const type of eventTypes) input.addEventListener(type, handle, true)
    numberInputHandlers.set(input, { handle, sync: () => { previousValue = input.value } })
  },
  updated(input) {
    numberInputHandlers.get(input).sync()
  },
  beforeUnmount(input) {
    const { handle } = numberInputHandlers.get(input)
    for (const type of eventTypes) input.removeEventListener(type, handle, true)
    numberInputHandlers.delete(input)
  },
}
