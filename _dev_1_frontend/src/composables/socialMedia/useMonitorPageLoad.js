import { onBeforeUnmount, ref } from 'vue'

// 挂载和服务状态变化可能同时触发加载，刷新按钮也要等到同一轮读取结束。
export function useMonitorPageLoad(read) {
  const loading = ref(false)
  let controller
  let pending
  let disposed = false

  function cancel() {
    controller?.abort()
    controller = null
    pending = null
    loading.value = false
  }

  function load() {
    if (disposed) return
    if (pending) return pending
    controller?.abort()
    controller = new AbortController()
    const { signal } = controller
    loading.value = true
    pending = read(signal).finally(() => {
      if (signal.aborted) return
      pending = null
      loading.value = false
    })
    return pending
  }

  onBeforeUnmount(() => {
    disposed = true
    cancel()
  })
  return { load, cancel, loading }
}
