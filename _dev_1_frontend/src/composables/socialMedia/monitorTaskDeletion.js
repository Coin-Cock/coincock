export const createMonitorTaskDeletionGuard = (getTaskId, normalizeSnapshot) => {
  const pendingIds = new Set()
  const activeSnapshots = new Set()

  const readSnapshot = async (request) => {
    const deletedIds = new Set()
    activeSnapshots.add(deletedIds)
    try {
      const { data } = await request
      const snapshot = normalizeSnapshot(data || {})
      if (!pendingIds.size && !deletedIds.size) return snapshot

      const visible = (id) => !pendingIds.has(id) && !deletedIds.has(id)
      if (snapshot.tasks) snapshot.tasks = snapshot.tasks.filter((task) => visible(getTaskId(task)))
      if (snapshot.groups) {
        snapshot.groups = snapshot.groups.map((group) => ({
          ...group,
          taskIds: group.taskIds.filter(visible),
        }))
      }
      return snapshot
    } finally {
      activeSnapshots.delete(deletedIds)
    }
  }

  const deleteTask = async (taskId, request) => {
    pendingIds.add(taskId)
    try {
      const response = await request
      // 删除成功后，仍在途的列表和分组请求可能带回删除前的数据。
      for (const deletedIds of activeSnapshots) deletedIds.add(taskId)
      return response
    } finally {
      pendingIds.delete(taskId)
    }
  }

  return { readSnapshot, deleteTask }
}
