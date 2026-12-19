const getTwitterMonitorLogTime = (item) => {
  const timeIso = String(item?.time_iso || '').trim()
  if (!timeIso) return null
  const timestamp = Date.parse(timeIso)
  return Number.isFinite(timestamp) ? timestamp : null
}

const getTwitterMonitorLogSeq = (item) => {
  const seq = Number(item?.seq)
  return Number.isFinite(seq) ? seq : 0
}

export const sortTwitterMonitorLogs = (items) =>
  [...items].sort((left, right) => {
    const leftTime = getTwitterMonitorLogTime(left)
    const rightTime = getTwitterMonitorLogTime(right)
    if (leftTime !== null && rightTime !== null && leftTime !== rightTime) {
      return leftTime - rightTime
    }
    return getTwitterMonitorLogSeq(left) - getTwitterMonitorLogSeq(right)
  })
