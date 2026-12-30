// 同一根 K 线的来源逐条保留，只有连续且无来源的编号才合并。
export function markerLayout(markers, width, cardSizes = {}) {
  const groups = []
  for (const marker of markers) {
    const previous = groups.at(-1)
    if (!marker.source && previous && !previous.source && previous.cx === marker.cx) {
      previous.last = marker.index
    } else {
      groups.push({ ...marker, last: marker.index })
    }
  }

  const lanes = []
  const columns = Math.max(1, Math.floor((width - 8) / 196))
  const cardWidth = Math.min(226, Math.floor((width - 8) / columns) - 8)
  for (const group of groups) {
    group.label = group.index === group.last ? String(group.index) : [group.index, group.last].join('-')
    if (group.source) {
      const size = cardSizes[group.index]
      group.maxWidth = cardWidth
      group.width = Math.min(cardWidth, size?.width ?? cardWidth)
      group.height = size?.height ?? 55
    } else {
      group.width = Math.max(18, group.label.length * 7 + 8)
      group.height = 18
    }
    const maxLeft = width - group.width - 8
    const left = Math.max(8, Math.min(maxLeft, group.cx - group.width / 2))
    let lane = lanes.at(-1)
    if (!lane || lane.used + group.width + 8 > width - 8 || (!group.source && lane.right > left + group.width)) {
      lane = { right: 0, height: 0, used: 0, items: [] }
      lanes.push(lane)
    }
    lane.items.push(group)
    lane.used += group.width + 8
    group.left = Math.max(left, lane.right + 8)
    lane.right = group.left + group.width
    lane.height = Math.max(lane.height, group.height)
  }
  let height = 0
  // 右侧密集的标记可共同向左挪动，避免在同一列堆叠。
  for (const lane of lanes) {
    let right = width - 8
    for (const group of lane.items.slice().reverse()) {
      group.left = Math.min(group.left, right - group.width)
      right = group.left - 8
    }
  }
  for (const lane of lanes) {
    for (const group of lane.items) group.top = height + lane.height - group.height
    height += lane.height
    height += 10
  }
  // 连线穿过下层时沿卡片间隙走，避免覆盖正文和头像。
  for (const group of groups) {
    let cx = group.left + group.width / 2
    const bottom = group.top + group.height
    let path = 'M' + cx + ' ' + bottom
    for (const lane of lanes) {
      if (lane.items[0].top + lane.items[0].height <= bottom) continue
      const top = lane.items[0].top + lane.items[0].height - lane.height
      const obstacle = lane.items.find(item => cx > item.left - 4 && cx < item.left + item.width + 4)
      if (obstacle) {
        cx = cx < obstacle.left + obstacle.width / 2 ? obstacle.left - 4 : obstacle.left + obstacle.width + 4
        path += ' V' + (top - 5) + ' H' + cx
      }
    }
    group.link = path + ' V' + (height - 5) + ' L' + group.cx + ' ' + (height + 8)
  }
  return { groups, height }
}

export function decimalText(value) {
  const [digits, exponent] = String(value).split('e')
  if (!exponent) return digits
  const point = digits.split('.')[0].length + Number(exponent)
  const raw = digits.replace('.', '')
  if (point <= 0) return '0.' + '0'.repeat(-point) + raw
  if (point >= raw.length) return raw.padEnd(point, '0')
  return raw.slice(0, point) + '.' + raw.slice(point)
}

// 从峰顶向两边寻找更高的峰，用两侧较小的回落幅度衡量转折。谷底反向处理。
function prominence(bars, index, column, sign, direction) {
  const peak = bars[index][column]
  let distance = 0
  for (let i = index + direction; i >= 0 && i < bars.length; i += direction) {
    const delta = sign * (peak - bars[i][column])
    if (delta < 0) break
    distance = Math.max(distance, delta)
  }
  return distance
}

export function extremeLayout(bars, center, y, width, formatPrice) {
  const labels = []
  const candidates = []
  const high = Math.max(...bars.map(bar => bar[2]))
  const low = Math.min(...bars.map(bar => bar[3]))
  const limit = Math.max(2, Math.min(6, Math.floor(width / 100)))
  let above = 0, below = 0
  for (const [column, sign] of [[2, 1], [3, -1]]) {
    for (let i = 0; i < bars.length; i++) {
      const first = i
      const price = bars[i][column]
      while (i + 1 < bars.length && bars[i + 1][column] === price) i++
      if ((first && sign * (bars[first - 1][column] - price) > 0)
        || (i + 1 < bars.length && sign * (bars[i + 1][column] - price) > 0)) continue
      if (column === 3 && high === low) continue
      const primary = price === (sign === 1 ? high : low)
      const score = Math.min(prominence(bars, first, column, sign, -1), prominence(bars, i, column, sign, 1))
      if (!primary && score < (high - low) * .2) continue
      candidates.push({ primary, sign, score, price, cx: center(bars[Math.floor((first + i) / 2)][0]) })
    }
  }
  candidates.sort((a, b) => Number(b.primary) - Number(a.primary) || b.score - a.score)
  for (const { primary, sign, price, cx } of candidates) {
    if (labels.length >= limit) break
    if (labels.some(label => label.price === price || (!primary && Math.abs(label.cx - cx) < 58))) continue
    const cy = y(price)
    const text = formatPrice(decimalText(price))
    const size = Math.min(width - 10, text.length * 6.5 + 6)
    const x = Math.max(5 + size / 2, Math.min(width - 5 - size / 2, cx))
    let ty = cy - sign * 12
    const near = labels.filter(label => Math.abs(label.x - x) < (label.size + size) / 2 + 2)
    while (near.some(label => Math.abs(label.ty - ty) < 14)) ty -= sign * 14
    above = Math.max(above, 8 - ty)
    below = Math.max(below, ty + 8 - 210)
    labels.push({ cx, cy, x, ty, text, size, price })
  }
  return { labels, above, below }
}
