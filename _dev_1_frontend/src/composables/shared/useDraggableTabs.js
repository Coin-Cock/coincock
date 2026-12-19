import { computed, onMounted, onUnmounted, ref, unref } from 'vue'
import { SETTINGS_SAVE_ITEMS_UPDATED_EVENT } from '@/constants/user/settingsSaveTemplates'

export const normalizeDraggableTabOrder = (value, defaults) => [
  ...new Set([
    ...(Array.isArray(value) ? value.filter((key) => defaults.includes(key)) : []),
    ...defaults,
  ]),
]

export const readDraggableTabOrder = (storageKey, defaults) => {
  try {
    return normalizeDraggableTabOrder(JSON.parse(localStorage.getItem(storageKey)), defaults)
  } catch {
    return [...defaults]
  }
}

export const saveDraggableTabOrder = (storageKey, value, defaults) =>
  localStorage.setItem(storageKey, JSON.stringify(normalizeDraggableTabOrder(value, defaults)))

const readPanelTabOrder = (storageKey, defaults) => {
  try {
    const storedOrder = JSON.parse(localStorage.getItem(storageKey))
    if (Array.isArray(storedOrder) && defaults.every((key) => storedOrder.includes(key))) {
      return storedOrder
    }
  } catch {
    // 无法读取顺序时使用该面板的默认顺序。
  }
  return [...defaults]
}

const pickDynamicTabName = (overflowPool, currentTabValue, preferredDynamicTabValue) => {
  if (!Array.isArray(overflowPool) || overflowPool.length <= 0) return ''

  if (overflowPool.includes(currentTabValue)) {
    return currentTabValue
  }

  if (preferredDynamicTabValue && overflowPool.includes(preferredDynamicTabValue)) {
    return preferredDynamicTabValue
  }

  return overflowPool[0]
}

const resolveCountBasedLayout = (tabsOrder, visibleLimit, currentTabValue, preferredDynamicTabValue) => {
  const normalizedVisibleLimit = Number.isFinite(visibleLimit) ? Math.max(1, visibleLimit) : tabsOrder.length + 1
  const fixedTabs = tabsOrder.slice(0, Math.max(0, normalizedVisibleLimit - 1))
  const overflowPool = tabsOrder.slice(Math.max(0, normalizedVisibleLimit - 1))

  return {
    fixedTabs,
    overflowPool,
    dynamicTabName: pickDynamicTabName(overflowPool, currentTabValue, preferredDynamicTabValue),
  }
}

const sumTabWidths = (tabs, tabWidthMap) => {
  let totalWidth = 0

  for (const tab of tabs) {
    const currentWidth = Number(tabWidthMap?.[tab] || 0)
    if (!Number.isFinite(currentWidth) || currentWidth <= 0) return NaN
    totalWidth += currentWidth
  }

  return totalWidth
}

const resolveWidthBasedLayout = ({
  tabsOrder,
  currentTabValue,
  preferredDynamicTabValue,
  maxVisibleWidthPx,
  tabWidthMap,
  overflowTriggerWidthPx,
  leadingWidthPx,
  fallbackVisibleLimit,
}) => {
  const allTabsMeasured = tabsOrder.every((tab) => {
    const currentWidth = Number(tabWidthMap?.[tab] || 0)
    return Number.isFinite(currentWidth) && currentWidth > 0
  })

  if (
    !Number.isFinite(maxVisibleWidthPx) ||
    maxVisibleWidthPx <= 0 ||
    !allTabsMeasured ||
    !Number.isFinite(overflowTriggerWidthPx) ||
    overflowTriggerWidthPx <= 0
  ) {
    return resolveCountBasedLayout(
      tabsOrder,
      fallbackVisibleLimit,
      currentTabValue,
      preferredDynamicTabValue,
    )
  }

  const allTabsWidth = Number(leadingWidthPx || 0) + sumTabWidths(tabsOrder, tabWidthMap)
  if (Number.isFinite(allTabsWidth) && allTabsWidth <= maxVisibleWidthPx) {
    return {
      fixedTabs: [...tabsOrder],
      overflowPool: [],
      dynamicTabName: '',
    }
  }

  for (let fixedCount = tabsOrder.length - 1; fixedCount >= 0; fixedCount -= 1) {
    const fixedTabs = tabsOrder.slice(0, fixedCount)
    const overflowPool = tabsOrder.slice(fixedCount)
    const dynamicTabName = pickDynamicTabName(
      overflowPool,
      currentTabValue,
      preferredDynamicTabValue,
    )
    const fixedWidth = sumTabWidths(fixedTabs, tabWidthMap)
    const dynamicWidth = Number(tabWidthMap?.[dynamicTabName] || 0)

    if (
      !Number.isFinite(fixedWidth) ||
      !Number.isFinite(dynamicWidth) ||
      dynamicWidth <= 0
    ) {
      continue
    }

    const visibleWidth =
      Number(leadingWidthPx || 0) + fixedWidth + dynamicWidth + overflowTriggerWidthPx

    if (visibleWidth <= maxVisibleWidthPx) {
      return {
        fixedTabs,
        overflowPool,
        dynamicTabName,
      }
    }
  }

  const overflowPool = [...tabsOrder]
  return {
    fixedTabs: [],
    overflowPool,
    dynamicTabName: pickDynamicTabName(overflowPool, currentTabValue, preferredDynamicTabValue),
  }
}

/**
 * 通用的拖拽 + 动态 Tab 溢出逻辑
 * @param {Array<string>} defaultOrderVars - 默认的 Tabs 顺序（ID列表）
 * @param {string} storageKeyOrder - 保存顺序的 LocalStorage Key
 * @param {string} storageKeyDynamicPref - 保存动态 Tab 偏好的 LocalStorage Key
 * @param {Ref<string>} currentTabRef - 当前选中的 Tab Ref
 * @param {object} options - 布局配置
 */
export function useDraggableTabs(
  defaultOrderVars,
  storageKeyOrder,
  storageKeyDynamicPref,
  currentTabRef,
  options = {},
) {
  const {
    overflowMode = 'count',
    visibleLimit = defaultOrderVars.length + 1,
    maxVisibleWidthPxRef = null,
    tabWidthMapRef = null,
    overflowTriggerWidthPxRef = null,
    leadingWidthPxRef = 0,
    fallbackVisibleLimit = visibleLimit,
    visibleTabKeysRef = null,
  } = options

  // 1. 顺序状态
  const readPersistedTabsOrder = () => readPanelTabOrder(storageKeyOrder, defaultOrderVars)

  const readPersistedPreferredDynamicTab = () => {
    if (typeof localStorage === 'undefined') return ''
    return localStorage.getItem(storageKeyDynamicPref) || ''
  }

  const tabsOrder = ref(readPersistedTabsOrder())

  // 2. 动态 Tab 偏好记忆
  const preferredDynamicTab = ref(readPersistedPreferredDynamicTab())

  const reloadPersistedTabState = () => {
    tabsOrder.value = readPersistedTabsOrder()
    preferredDynamicTab.value = readPersistedPreferredDynamicTab()
  }

  const orderedVisibleTabs = computed(() => {
    const visibleTabKeys = visibleTabKeysRef ? unref(visibleTabKeysRef) : null
    if (!Array.isArray(visibleTabKeys)) {
      return [...tabsOrder.value]
    }
    if (visibleTabKeys.length <= 0) return []

    const visibleSet = new Set(visibleTabKeys)
    const orderedTabs = tabsOrder.value.filter((tab) => visibleSet.has(tab))

    visibleTabKeys.forEach((tab) => {
      if (!orderedTabs.includes(tab)) {
        orderedTabs.push(tab)
      }
    })

    return orderedTabs
  })

  const layoutState = computed(() => {
    const currentTabValue = currentTabRef.value
    const preferredDynamicTabValue = preferredDynamicTab.value
    const visibleTabs = orderedVisibleTabs.value

    if (overflowMode === 'width') {
      return resolveWidthBasedLayout({
        tabsOrder: visibleTabs,
        currentTabValue,
        preferredDynamicTabValue,
        maxVisibleWidthPx: unref(maxVisibleWidthPxRef),
        tabWidthMap: unref(tabWidthMapRef),
        overflowTriggerWidthPx: unref(overflowTriggerWidthPxRef),
        leadingWidthPx: unref(leadingWidthPxRef),
        fallbackVisibleLimit,
      })
    }

    return resolveCountBasedLayout(
      visibleTabs,
      visibleLimit,
      currentTabValue,
      preferredDynamicTabValue,
    )
  })

  // 3. 计算 Fixed Tabs 和 Overflow Pool
  const fixedTabs = computed(() => layoutState.value.fixedTabs)

  const overflowPool = computed(() => layoutState.value.overflowPool)

  const dropdownList = computed(() => {
    return overflowPool.value
  })

  // 4. 计算当前动态位显示哪个 Tab
  const dynamicTabName = computed(() => layoutState.value.dynamicTabName)

  // 5. 交互动作
  const handleTabClickBase = (key) => {
    currentTabRef.value = key

    // 如果点击的是溢出项，记录偏好
    if (overflowPool.value.includes(key)) {
      preferredDynamicTab.value = key
      localStorage.setItem(storageKeyDynamicPref, key)
    }
  }

  // === 拖拽逻辑 ===
  const draggingTab = ref(null)
  const dragOverTab = ref(null)

  const handleDragStart = (tab, e) => {
    draggingTab.value = tab
    if (e.dataTransfer) {
      e.dataTransfer.effectAllowed = 'move'
      e.dataTransfer.dropEffect = 'move'
      // 可选：设置拖拽图像，避免默认样式问题
      // e.dataTransfer.setDragImage(e.target, 0, 0)
    }
    // 视觉效果：这里仅修改透明度，实际类名样式由外部控制
    // 使用 requestAnimationFrame 或 setTimeout 以确保样式在拖拽开始后应用，避免拖拽元素本身直接变透明影响视觉
    setTimeout(() => {
      if (e.target && e.target.style) {
        e.target.style.opacity = '0.5'
      }
    }, 0)
  }

  const handleDragEnd = (e) => {
    if (e.target && e.target.style) {
      e.target.style.opacity = '1'
    }
    draggingTab.value = null
    dragOverTab.value = null
  }

  const handleDragOver = (tab, e) => {
    e.preventDefault() // 必须允许 Drop
    if (e.dataTransfer) {
      e.dataTransfer.dropEffect = 'move'
    }
    if (tab !== dragOverTab.value) {
      dragOverTab.value = tab
    }
  }

  const handleDrop = (targetTab) => {
    const dragged = draggingTab.value
    if (!dragged || dragged === targetTab) return

    const fromIdx = tabsOrder.value.indexOf(dragged)
    const toIdx = tabsOrder.value.indexOf(targetTab)

    if (fromIdx !== -1 && toIdx !== -1) {
      const item = tabsOrder.value.splice(fromIdx, 1)[0]
      tabsOrder.value.splice(toIdx, 0, item)
      // 持久化
      localStorage.setItem(storageKeyOrder, JSON.stringify(tabsOrder.value))
    }

    // 无论成功与否，重置状态
    draggingTab.value = null
    dragOverTab.value = null
  }

  onMounted(() => {
    if (typeof window === 'undefined') return
    window.addEventListener(SETTINGS_SAVE_ITEMS_UPDATED_EVENT, reloadPersistedTabState)
  })

  onUnmounted(() => {
    if (typeof window === 'undefined') return
    window.removeEventListener(SETTINGS_SAVE_ITEMS_UPDATED_EVENT, reloadPersistedTabState)
  })

  return {
    tabsOrder,
    fixedTabs,
    overflowPool,
    dynamicTabName,
    dropdownList,
    draggingTab,
    dragOverTab,
    handleTabClickBase,
    handleDragStart,
    handleDragEnd,
    handleDragOver,
    handleDrop,
  }
}
