import { getCardProfile } from './alert/registry'
import { buildStandardAlertTaskDetailRows } from './alert/rows'

export const buildAlertTaskDetailRows = (task, allTasks = {}, nowTs = Date.now()) => {
  const profile = getCardProfile(task)
  return (profile.rows || buildStandardAlertTaskDetailRows)(task, allTasks, nowTs, profile)
}
