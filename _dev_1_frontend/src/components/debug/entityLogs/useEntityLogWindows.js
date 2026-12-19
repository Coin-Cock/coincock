import { shallowReactive } from 'vue'

const windows = shallowReactive([])

const keyFor = (kind, id) => `${kind}:${id}`
const bringToFront = (key) => {
  const target = windows.find((item) => item.key === key)
  if (!target) return
  const ordered = windows.filter((item) => item !== target).sort((a, b) => a.layer - b.layer)
  ordered.push(target)
  ordered.forEach((item, layer) => { item.layer = layer })
}

const openWindow = (kind, id, resolveDetails) => {
  if (!id) return
  const key = keyFor(kind, id)
  if (windows.some((item) => item.key === key)) {
    bringToFront(key)
    return
  }
  windows.push(shallowReactive({ key, kind, id, resolveDetails, layer: windows.length }))
  bringToFront(key)
}

export const useEntityLogWindows = () => ({
  windows,
  openWindow,
  bringToFront,
  isOpen: (kind, id) => windows.some((item) => item.key === keyFor(kind, id)),
  closeWindow: (key) => {
    const index = windows.findIndex((item) => item.key === key)
    if (index >= 0) windows.splice(index, 1)
  },
})
