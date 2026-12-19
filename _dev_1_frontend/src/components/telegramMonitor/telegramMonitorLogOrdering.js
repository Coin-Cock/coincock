const getTelegramMonitorLogTime = (item) => {
  const timeIso = String(item?.time_iso || '').trim()
  if (!timeIso) return null
  const timestamp = Date.parse(timeIso)
  return Number.isFinite(timestamp) ? timestamp : null
}

const getTelegramMonitorLogSeq = (item) => {
  const seq = Number(item?.seq)
  return Number.isFinite(seq) ? seq : 0
}

export const sortTelegramMonitorLogs = (items) =>
  [...items].sort((left, right) => {
    const leftTime = getTelegramMonitorLogTime(left)
    const rightTime = getTelegramMonitorLogTime(right)
    if (leftTime !== null && rightTime !== null && leftTime !== rightTime) {
      return leftTime - rightTime
    }
    return getTelegramMonitorLogSeq(left) - getTelegramMonitorLogSeq(right)
  })
