const STORAGE_PREFIX = 'alert_browser_delivery:'

export const alertTriggerCount = (task) => Number(task?.realtime_stats?.trigger_count || 0)

const snapshotTask = (task) => ({
  task_id: task.task_id,
  params: task.params,
  notifications: task.notifications,
  error: task.error,
  realtime_stats: {
    trigger_count: alertTriggerCount(task),
    last_trigger_ts: task.realtime_stats?.last_trigger_ts,
  },
})

// 每个任务独立加锁；声音、通知分别落盘，刷新和其他标签页均读取同一处理结果。
export function createAlertNotificationQueue({ storage, lock, prefs, audio, notify, ack }) {
  const key = (id) => `${STORAGE_PREFIX}${id}`
  const read = (id) => {
    const raw = storage.getItem(key(id))
    return raw ? JSON.parse(raw) : null
  }
  const write = (id, state) => storage.setItem(key(id), JSON.stringify(state))

  const taskIds = () => {
    const ids = []
    for (let i = 0; i < storage.length; i++) {
      const name = storage.key(i)
      if (name?.startsWith(STORAGE_PREFIX)) {
        const id = name.slice(STORAGE_PREFIX.length)
        if (read(id).pending.length) ids.push(id)
      }
    }
    return ids
  }

  const processTask = async (id, getTask) => lock(`alert-browser-delivery:${id}`, async () => {
    const task = getTask()
    let state = read(id)
    if (task?.strategy_name === 'alert' && !task._is_frontend_optimistic_task) {
      const count = alertTriggerCount(task)
      if (!state) {
        state = { count: task.trigger_signal ? Math.max(0, count - 1) : count, pending: [] }
        write(id, state)
      }
      if (count > state.count) {
        state.pending.push({
          id: `${id}:${count}`,
          count,
          added: count - state.count,
          task: snapshotTask(task),
          audio: false,
          notify: false,
        })
        state.count = count
        write(id, state)
      }
    }
    if (!state) return

    for (const entry of [...state.pending]) {
      const current = getTask()
      const settings = prefs(current || entry.task)
      // 两个渠道独立尝试，任一渠道失败均不会阻止另一个渠道。
      await Promise.all(['notify', 'audio'].map(async (channel) => {
        if (entry[channel]) return
        const enabled = channel === 'audio' ? settings.enableAudio : settings.enableNotify
        if (!enabled) {
          entry[channel] = true
        } else {
          try {
            await (channel === 'audio' ? audio : notify)(entry)
            entry[channel] = true
          } catch {
            // 保留未成功渠道，下轮检查或用户交互后再次尝试。
          }
        }
        write(id, state)
      }))
      if (!entry.audio || !entry.notify) continue
      const latest = getTask()
      if (latest?.trigger_signal && alertTriggerCount(latest) === entry.count) {
        try {
          await ack(id)
        } catch {
          // 确认失败只重试确认，不重复播放或重复创建通知。
          continue
        }
      }
      state.pending = state.pending.filter((item) => item.id !== entry.id)
      write(id, state)
    }
    return { count: state.count, pending: state.pending.length > 0 }
  })

  return { taskIds, processTask }
}
