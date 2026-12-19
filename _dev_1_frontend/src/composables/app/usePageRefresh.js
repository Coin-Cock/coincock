import { hasInjectionContext, inject, nextTick, onActivated, onMounted, reactive } from 'vue'

export const PAGE_REFRESH_SCOPE = Symbol('page-refresh-scope')

// 每次页面重建使用独立作用域，只等待初始化，不把后续常驻轮询算入刷新。
export function createPageRefreshScope(refreshing = false) {
  const pending = new Set()
  let accepting = true
  let failure = null

  const track = (task) => {
    let result
    try {
      result = Promise.resolve(task())
    } catch (error) {
      result = Promise.reject(error)
    }
    if (!accepting) return result
    const settled = result.catch((error) => { failure ||= error }).finally(() => pending.delete(settled))
    pending.add(settled)
    return result
  }

  const finish = async () => {
    // 初始化完成后可能才显示下一层组件，等待其挂载并登记加载任务。
    do {
      await nextTick()
      await Promise.all([...pending])
      await nextTick()
    } while (pending.size)
    accepting = false
    return failure
  }

  return { track, finish, isRefreshing: () => refreshing && accepting, fail: (error) => { failure ||= error } }
}

export function usePageRefreshStatus() {
  const scope = hasInjectionContext() ? inject(PAGE_REFRESH_SCOPE, null) : null
  return () => scope?.isRefreshing() === true
}

export function usePageRefreshTask() {
  const scope = inject(PAGE_REFRESH_SCOPE, null)
  return (task) => scope ? scope.track(task) : task()
}

function registerInitialization(hook, task) {
  const scope = inject(PAGE_REFRESH_SCOPE, null)
  hook(() => scope ? scope.track(task) : task())
}

export const onPageRefreshMounted = (task) => registerInitialization(onMounted, task)
export const onPageRefreshActivated = (task) => registerInitialization(onActivated, task)

export function usePageRefresh(pageIds) {
  const pages = reactive(Object.fromEntries(pageIds.map((id) => [id, { revision: 0, refreshing: false }])))
  const refresh = (id) => {
    const page = pages[id]
    if (!page || page.refreshing) return
    page.refreshing = true
    page.revision += 1
  }
  const complete = (id, revision) => {
    const page = pages[id]
    if (page.revision === revision) page.refreshing = false
  }
  return { pages, refresh, complete }
}
