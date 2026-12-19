const getDiscordMonitorLogTime = (item) => {
  const timeIso = String(item?.created_at || item?.time_iso || '').trim()
  if (!timeIso) return null
  const timestamp = Date.parse(timeIso)
  return Number.isFinite(timestamp) ? timestamp : null
}

const getDiscordMonitorLogSeq = (item) => {
  const seq = Number(item?.seq)
  return Number.isFinite(seq) ? seq : 0
}

export const sortDiscordMonitorLogs = (items) =>
  [...items].sort((left, right) => {
    const leftTime = getDiscordMonitorLogTime(left)
    const rightTime = getDiscordMonitorLogTime(right)
    if (leftTime !== null && rightTime !== null && leftTime !== rightTime) {
      return leftTime - rightTime
    }
    return getDiscordMonitorLogSeq(left) - getDiscordMonitorLogSeq(right)
  })
