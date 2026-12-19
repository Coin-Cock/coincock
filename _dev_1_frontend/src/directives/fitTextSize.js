export function readInlineProperty(element, property) {
  const value = element.style.getPropertyValue(property)
  const priority = element.style.getPropertyPriority(property)
  return () => element.style.setProperty(property, value, priority)
}

export function fitTextSize(elements, fits) {
  const precision = 10
  const original = Math.max(...elements.map(({ fontSize }) => fontSize))
  let lower = 1
  let upper = Math.ceil(original * precision) - 1

  function apply(step) {
    const scale = step / precision / original
    for (const { element, fontSize } of elements) {
      element.style.setProperty('font-size', `${fontSize * scale}px`, 'important')
    }
  }

  while (lower <= upper) {
    const step = Math.floor((lower + upper) / 2)
    apply(step)
    if (fits()) lower = step + 1
    else upper = step - 1
  }
  apply(Math.max(1, upper))
}
