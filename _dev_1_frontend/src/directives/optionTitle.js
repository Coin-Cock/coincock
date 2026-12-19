// 从已翻译的完整文本生成原生提示，保留富文本标签中的可见文字。
const updateOptionTitle = (element, binding) => {
  if (element.tagName === 'SELECT') {
    // 等待同一轮的选中值同步完成，再读取当前选项。
    queueMicrotask(() => {
      for (const option of element.options) {
        option.title = option.textContent.replace(/\s+/g, ' ').trim()
      }
      element.title = element.selectedOptions[0]?.title ?? ''
    })
    return
  }
  element.title = String(binding.value ?? element.textContent ?? '').replace(/\s+/g, ' ').trim()
}

export const optionTitle = {
  mounted: updateOptionTitle,
  updated: updateOptionTitle,
}
