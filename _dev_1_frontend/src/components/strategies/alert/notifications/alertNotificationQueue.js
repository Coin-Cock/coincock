// 游标和待投递记录一次写入。播放期间只锁对应事件，不阻塞后续事件入队。
export function createAlertNotificationQueue({ storage, lock, audio, notify }) {
  const read = (id) => JSON.parse(storage.getItem(id) || '{"pending":[]}')
  const cursor = (id) => read(id).cursor
  const update = (id, change) => lock(id, () => {
    const state = read(id)
    if (change(state)) storage.setItem(id, JSON.stringify(state))
    return state.pending.length > 0
  }, true)

  const enqueue = (id, page) => update(id, (state) => {
    if (state.cursor >= page.cursor) return false
    for (const event of page.events) {
      if (event.id <= state.cursor) continue
      state.pending.push({
        id: event.event,
        sequence: event.id,
        task: {
          task_id: event.task_id,
          socialMonitor: event.platform === 'alert' ? null : { platform: event.platform, taskId: event.task_id },
          params: { audioFile: event.audio_file, symbol: event.symbol },
          error: event.detail,
        },
        audio: !event.audio_file,
        notify: !event.notify,
      })
    }
    state.cursor = page.cursor
    return true
  })

  const process = async (id, active) => {
    await Promise.all(read(id).pending.map(({ id: eventId }) => lock(`${id}:${eventId}`, async () => {
      const find = (state) => state.pending.find((item) => item.id === eventId)
      const entry = find(read(id))
      if (!entry || !active()) return
      await Promise.all(['notify', 'audio'].map(async (channel) => {
        if (entry[channel]) return
        try {
          await (channel === 'audio' ? audio : notify)(entry)
        } catch {
          return
        }
        entry[channel] = true
        await update(id, (state) => {
          const item = find(state)
          if (!item) return false
          item[channel] = true
          return true
        })
      }))
      if (!entry.audio || !entry.notify || !active()) return
      await update(id, (state) => {
        state.pending = state.pending.filter((item) => item.id !== eventId)
        return true
      })
    })))
    return read(id).pending.length > 0
  }
  return { cursor, enqueue, process }
}
