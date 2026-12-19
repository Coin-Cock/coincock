import { computed, getCurrentInstance, inject, provide, ref } from 'vue'

export const PAGE_CONFIG_INHERIT_RESTORING_KEY = Symbol('page-config-inherit-restoring')
const contexts = new WeakMap()

export function usePageConfigRestoreContext() {
  const instance = getCurrentInstance()
  const existing = contexts.get(instance)
  if (existing) return existing

  const parentRestoring = inject(PAGE_CONFIG_INHERIT_RESTORING_KEY, ref(false))
  const pending = ref(0)
  const restoring = computed(() => parentRestoring.value || pending.value > 0)
  provide(PAGE_CONFIG_INHERIT_RESTORING_KEY, restoring)

  const context = {
    begin() {
      pending.value += 1
      let finished = false
      return () => {
        if (finished) return
        finished = true
        pending.value -= 1
      }
    },
  }
  contexts.set(instance, context)
  return context
}
