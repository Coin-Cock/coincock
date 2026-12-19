const radius = 4
// 凸块宽高相等、垂直居中；所有新增转角均沿用闪电按钮的 4px 圆角。
export const buildInstantButtonShapes = (submitWidth, height, submitHeight, submitOffset, buttonGap) => {
  const depth = height / 3
  const halfTab = depth / 2
  const top = height / 2 - halfTab
  const bottom = height / 2 + halfTab
  const base = 39
  const tip = base + depth
  // 凹槽上下和凸块尖端均留出 4px；只改变凹槽，保留凸块及按钮原有占位。
  const clearance = radius
  const notchDepth = depth - buttonGap + clearance
  const notchTop = top - submitOffset - clearance
  const notchBottom = bottom - submitOffset + clearance
  const arc = (sweep, x, y) => `A${radius} ${radius} 0 0 ${sweep} ${x} ${y}`
  const flash = [
    `M${radius} 0 H${base - radius}`, arc(1, base, radius),
    `V${top - radius}`, arc(0, base + radius, top),
    `H${tip - radius}`, arc(1, tip, top + radius),
    `V${bottom - radius}`, arc(1, tip - radius, bottom),
    `H${base + radius}`, arc(0, base, bottom + radius),
    `V${height - radius}`, arc(1, base - radius, height),
    `H${radius}`, arc(1, 0, height - radius),
    `V${radius}`, arc(1, radius, 0), 'Z',
  ].join(' ')
  const submit = [
    `M0 0 H${submitWidth} V${submitHeight} H0`,
    `V${notchBottom + radius}`, arc(1, radius, notchBottom),
    `H${notchDepth - radius}`, arc(0, notchDepth, notchBottom - radius),
    `V${notchTop + radius}`, arc(0, notchDepth - radius, notchTop),
    `H${radius}`, arc(1, 0, notchTop - radius),
    'V0 Z',
  ].join(' ')
  return { flash, submit, width: tip, height }
}
