const operatorPattern = /\\[+!()&|,，\\]|&&|\|\||[+!()]/g

export const splitKeywordRows = (value) =>
  String(value ?? '').replace(/\r\n?/g, '\n').split('\n').map((row) => {
    const fields = []
    let field = ''
    for (let index = 0; index < row.length; index += 1) {
      const char = row[index]
      const next = row[index + 1]
      if (char === '\\' && (next === '\\' || next === ',' || next === '，')) {
        field += char + next
        index += 1
      } else if (char === ',' || char === '，') {
        if (field.trim()) fields.push(field.trim())
        field = ''
      } else {
        field += char
      }
    }
    if (field.trim()) fields.push(field.trim())
    return fields
  })

export const keywordRuleFields = (text) => splitKeywordRows(text).flat()

const keywordInputSegments = (value) => {
  const text = String(value ?? '')
  const segments = []
  let start = 0
  for (const match of text.matchAll(operatorPattern)) {
    if (match.index > start) segments.push({ type: 'text', text: text.slice(start, match.index) })
    const escaped = match[0].startsWith('\\')
    segments.push({ type: escaped ? 'escaped' : 'operator', text: match[0] })
    start = match.index + match[0].length
  }
  if (start < text.length) segments.push({ type: 'text', text: text.slice(start) })
  return segments
}

const parseField = (field, plusIsAnd = true) => {
  const tokens = []
  let literal = ''
  const flush = () => {
    if (literal.trim()) tokens.push({ type: 'text', text: literal.trim() })
    literal = ''
  }
  for (const segment of keywordInputSegments(field)) {
    if (segment.type === 'operator' && (plusIsAnd || segment.text !== '+')) {
      flush()
      tokens.push({ type: segment.text === '+' ? '&&' : segment.text })
    } else {
      literal += segment.type === 'escaped' ? segment.text.slice(1) : segment.text
    }
  }
  flush()

  let index = 0
  const read = (type) => {
    if (tokens[index]?.type !== type) return false
    index += 1
    return true
  }
  const operand = (depth) => {
    if (depth > 48) throw new SyntaxError()
    let negate = false
    while (read('!')) negate = !negate
    let node
    if (read('(')) {
      node = group('||', depth + 1)
      if (!read(')')) throw new SyntaxError()
    } else {
      node = tokens[index]
      if (!read('text')) throw new SyntaxError()
    }
    if (!negate) return node
    return node.type === '!' ? node.child : { type: '!', child: node }
  }
  const group = (type, depth) => {
    const next = type === '||' ? () => group('&&', depth) : () => operand(depth)
    const children = [next()]
    while (read(type)) children.push(next())
    return children.length === 1 ? children[0] : { type, children }
  }

  try {
    const root = group('||', 0)
    return index === tokens.length ? root : null
  } catch (error) {
    if (!(error instanceof SyntaxError)) throw error
    return null
  }
}

export const keywordTextIsValid = (blacklist, whitelist = '', plusIsAnd = true) =>
  [blacklist, whitelist].every((text) =>
    keywordRuleFields(text).every((field) => parseField(field, plusIsAnd) !== null),
  )

export const positiveKeywordTerms = (field) => {
  const visit = (node, positive) => {
    if (node.type === 'text') return positive ? [node.text] : []
    if (node.type === '!') return visit(node.child, !positive)
    return node.children.flatMap((child) => visit(child, positive))
  }
  const root = parseField(field)
  return root ? visit(root, root.type !== '!') : []
}

const precedence = { '||': 1, '&&': 2, '!': 3, text: 4 }
const operator = (text) => ({ text, operator: true })
const wrap = (tokens) => [operator('('), ...tokens, operator(')')]

const render = (node, minimum = 0) => {
  if (node.type === 'text') return [{ text: node.text }]
  const rank = precedence[node.type]
  const tokens = node.type === '!'
    ? [operator('!'), ...wrap(render(node.child))]
    : node.children.flatMap((child, index) => [
      ...(index ? [operator(node.type)] : []),
      ...render(child, rank),
    ])
  return rank < minimum ? wrap(tokens) : tokens
}

export const buildKeywordRule = (blacklist, whitelist, plusIsAnd = true) => {
  const allow = []
  const block = []
  for (const [fields, positive] of [[whitelist, true], [blacklist, false]]) {
    for (const field of fields) {
      const root = parseField(field, plusIsAnd)
      if (!root) return { invalid: true, tokens: [] }
      const negated = root.type === '!'
      const destination = positive !== negated ? allow : block
      destination.push(negated ? root.child : root)
    }
  }
  const either = (children) => children.length === 1 ? children[0] : { type: '||', children }
  const clauses = []
  if (allow.length) clauses.push(either(allow))
  if (block.length) clauses.push({ type: '!', child: either(block) })
  return {
    invalid: false,
    tokens: clauses.length ? render(clauses.length === 1 ? clauses[0] : { type: '&&', children: clauses }) : [],
  }
}
