const halfWidth = { '\uFF08': '(', '\uFF09': ')', '\uFF0C': ',', '\uFF01': '!' }
const precedence = { '||': 1, '&&': 2, '!': 3 }
const operators = new Set(['(', ')', '!', '&&', '||', '+', ','])

// 预览和提交使用同一组词元。保留关键词两侧的空格，避免改变备注中的原文。
export function parseProfitLossSearch(draft, convertWidth) {
  const source = draft.replace(/\r\n?/g, '\n')
  const normalized = convertWidth
    ? source.replace(/[\uFF08\uFF09\uFF0C\uFF01]/g, (char) => halfWidth[char])
    : source
  // 输入框保留全部换行，预览和检索只在两个条件之间插入一次“或”。
  const inputTokens = normalized.split(/(\|\||&&|[!()+,]|\n+)/).filter(Boolean).map((input) => {
    const newline = input.startsWith('\n')
    const operator = newline || operators.has(input)
    let text = input
    if (newline || input === ',') text = '||'
    if (input === '+') text = '&&'
    return { input, text, operator }
  })
  const tokens = inputTokens.filter(({ input }, index) => {
    if (!input.startsWith('\n')) return true
    const before = inputTokens[index - 1]
    const after = inputTokens[index + 1]
    return before && after && (!before.operator || before.text === ')')
      && (!after.operator || after.text === '(' || after.text === '!')
  })
  const program = []
  const stack = []
  let expectsTerm = true
  let valid = true
  for (const { text, operator } of tokens) {
    if (!operator) {
      if (!expectsTerm) valid = false
      program.push(text)
      expectsTerm = false
    } else if (text === '(' || text === '!') {
      if (!expectsTerm) valid = false
      stack.push(text)
    } else if (text === ')') {
      if (expectsTerm) valid = false
      while (stack.length && stack.at(-1) !== '(') program.push(stack.pop())
      if (stack.pop() !== '(') valid = false
    } else {
      if (expectsTerm) valid = false
      while (stack.length && precedence[stack.at(-1)] >= precedence[text]) {
        program.push(stack.pop())
      }
      stack.push(text)
      expectsTerm = true
    }
  }
  if (expectsTerm || stack.includes('(')) valid = false
  return { normalized, inputTokens, tokens, valid, program: valid ? program.concat(stack.reverse()) : [] }
}
