import { inject, isRef, nextTick, onMounted, onActivated, onDeactivated, onBeforeUnmount, watch } from 'vue'
import { useConfigValueSavePreference } from './useConfigValueSavePreference'
import { usePageConfigRestoreContext } from './usePageConfigRestoreContext'
import { scheduleDeferredStorageWrite, flushAllDeferredStorageWrites } from '@/utils/deferredStorage'

const STORAGE_KEY = 'trade_page_config_values'
export const PAGE_CONFIG_MEMORY_ENABLED_KEY = Symbol('page-config-memory-enabled')
const readMemory = () => {
  try {
    const value = JSON.parse(localStorage.getItem(STORAGE_KEY))
    return value && typeof value === 'object' && !Array.isArray(value) ? value : {}
  } catch {
    return {}
  }
}
const pages = readMemory()
let activePage = ''
let previousValues = {}

// 字段的语义、取值范围和方向换算均由具体页面声明。
export function usePageConfigMemory(page, fields, { enabled = () => true } = {}) {
  const contextEnabled = inject(PAGE_CONFIG_MEMORY_ENABLED_KEY, () => true)
  const canRemember = () => contextEnabled() && enabled()
  const { configValueSavePreference } = useConfigValueSavePreference()
  const restoreContext = usePageConfigRestoreContext()
  const entries = Object.entries(fields).map(([key, field]) => [
    key,
    isRef(field) ? { source: field } : field,
  ])
  let ready = false
  let activation = 0
  let restoring = false

  const save = () => {
    if (!ready || !canRemember()) return
    const snapshot = { ...pages[page] }
    entries.forEach(([key, { source, available }]) => {
      if (available && !available()) {
        delete snapshot[key]
        return
      }
      snapshot[key] = JSON.parse(JSON.stringify(source.value))
    })
    pages[page] = snapshot
    scheduleDeferredStorageWrite(STORAGE_KEY, JSON.stringify(pages))
  }

  const restore = async () => {
    if (ready || restoring || !canRemember()) return
    restoring = true
    const token = ++activation
    if (activePage !== page) {
      previousValues = { ...pages[activePage] }
      activePage = page
    }
    const remembered = configValueSavePreference.value === 'independent'
      ? pages[page] || {}
      : { ...pages[page], ...previousValues }
    const finishInheritRestore = configValueSavePreference.value === 'inherit'
      ? restoreContext.begin()
      : () => {}
    try {
      for (const [key, { source, allowed, defaultValue, available }] of entries) {
        if (token !== activation || !canRemember()) return
        if (available && !available()) continue
        const allowedValues = typeof allowed === 'function' ? allowed() : allowed
        const value = remembered[key]
        if (value !== undefined && (!allowedValues || allowedValues.includes(value))) {
          source.value = JSON.parse(JSON.stringify(value))
        } else if (defaultValue !== undefined) {
          source.value = defaultValue
        }
        // 等待星标默认值及方向、模式联动完成，再恢复依赖它们的输入。
        await nextTick()
      }
    } finally {
      finishInheritRestore()
    }
    if (token !== activation) return
    restoring = false
    ready = true
    save()
  }

  watch(entries.map(([, { source }]) => source), save, { deep: true })
  onMounted(restore)
  onActivated(restore)
  const suspend = () => {
    save()
    ready = false
    restoring = false
    activation += 1
    flushAllDeferredStorageWrites()
  }
  onDeactivated(suspend)
  onBeforeUnmount(suspend)
}
