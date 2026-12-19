import { usePageRefreshStatus } from '@/composables/app/usePageRefresh'
import { ref } from 'vue'
import api from '@/services/api/client'
import { createMutationSequence } from '@/composables/shared/useMutationSequence'
import {
  COLOR_STYLE_DIRECTION_DEFAULT,
  COLOR_STYLE_DIRECTION_GREEN_UP_RED_DOWN,
  COLOR_STYLE_DIRECTION_OPTIONS,
  COLOR_STYLE_PALETTE_COLORBLIND,
  COLOR_STYLE_PALETTE_DEFAULT,
  COLOR_STYLE_PALETTE_OPTIONS,
} from '@/constants/app/colorStyle'

const COLOR_STYLE_DIRECTION_STORAGE_KEY = 'trade_color_style_direction_mode'
const COLOR_STYLE_PALETTE_STORAGE_KEY = 'trade_color_style_palette_mode'

const readStoredMode = (storageKey, fallbackValue, options) => {
  try {
    const rawValue = String(localStorage.getItem(storageKey) || '')
      .trim()
      .toUpperCase()
    return options.includes(rawValue) ? rawValue : fallbackValue
  } catch {
    return fallbackValue
  }
}

const normalizeDirectionMode = (value, fallback = COLOR_STYLE_DIRECTION_DEFAULT) => {
  const normalized = String(value || fallback || COLOR_STYLE_DIRECTION_DEFAULT)
    .trim()
    .toUpperCase()
  return COLOR_STYLE_DIRECTION_OPTIONS.includes(normalized) ? normalized : fallback
}

const normalizePaletteMode = (value, fallback = COLOR_STYLE_PALETTE_DEFAULT) => {
  const normalized = String(value || fallback || COLOR_STYLE_PALETTE_DEFAULT)
    .trim()
    .toUpperCase()
  return COLOR_STYLE_PALETTE_OPTIONS.includes(normalized) ? normalized : fallback
}

const resolveAccentCssRefs = (directionMode, paletteMode) => {
  const normalizedDirectionMode = normalizeDirectionMode(directionMode)
  const normalizedPaletteMode = normalizePaletteMode(paletteMode)

  if (normalizedPaletteMode === COLOR_STYLE_PALETTE_COLORBLIND) {
    if (normalizedDirectionMode === COLOR_STYLE_DIRECTION_GREEN_UP_RED_DOWN) {
      return {
        accentGreen: 'var(--accent-blue-base)',
        accentRed: 'var(--accent-orange-base)',
      }
    }
    return {
      accentGreen: 'var(--accent-orange-base)',
      accentRed: 'var(--accent-blue-base)',
    }
  }

  if (normalizedDirectionMode === COLOR_STYLE_DIRECTION_GREEN_UP_RED_DOWN) {
    return {
      accentGreen: 'var(--accent-green-base)',
      accentRed: 'var(--accent-red-base)',
    }
  }

  return {
    accentGreen: 'var(--accent-red-base)',
    accentRed: 'var(--accent-green-base)',
  }
}

const persistColorStyleSettings = (directionMode, paletteMode) => {
  localStorage.setItem(COLOR_STYLE_DIRECTION_STORAGE_KEY, normalizeDirectionMode(directionMode))
  localStorage.setItem(COLOR_STYLE_PALETTE_STORAGE_KEY, normalizePaletteMode(paletteMode))
}

const applyColorStyleCssVariables = (directionMode, paletteMode) => {
  if (typeof document === 'undefined') return
  const { accentGreen, accentRed } = resolveAccentCssRefs(directionMode, paletteMode)
  document.documentElement.style.setProperty('--accent-green', accentGreen)
  document.documentElement.style.setProperty('--accent-red', accentRed)
}

const directionMode = ref(
  readStoredMode(
    COLOR_STYLE_DIRECTION_STORAGE_KEY,
    COLOR_STYLE_DIRECTION_DEFAULT,
    COLOR_STYLE_DIRECTION_OPTIONS,
  ),
)
const paletteMode = ref(
  readStoredMode(COLOR_STYLE_PALETTE_STORAGE_KEY, COLOR_STYLE_PALETTE_DEFAULT, COLOR_STYLE_PALETTE_OPTIONS),
)
const colorStyleSettingsReady = ref(false)
const colorStyleSettingsLoading = ref(false)
const colorStyleSaveSeq = createMutationSequence()

let loadColorStyleSettingsPromise = null

const applyColorStyleSettingsPayload = (payload) => {
  const nextDirectionMode = normalizeDirectionMode(payload?.direction_mode, directionMode.value)
  const nextPaletteMode = normalizePaletteMode(payload?.palette_mode, paletteMode.value)

  directionMode.value = nextDirectionMode
  paletteMode.value = nextPaletteMode
  persistColorStyleSettings(nextDirectionMode, nextPaletteMode)
  applyColorStyleCssVariables(nextDirectionMode, nextPaletteMode)

  return {
    directionMode: nextDirectionMode,
    paletteMode: nextPaletteMode,
  }
}

applyColorStyleCssVariables(directionMode.value, paletteMode.value)

const requestColorStyleSettings = async () => {
  const { data } = await api.get('/settings/color-style')
  return data || {}
}

export function useColorStyleSettings() {
  const isPageRefreshing = usePageRefreshStatus()
  const loadColorStyleSettings = async () => {
    if (loadColorStyleSettingsPromise) return loadColorStyleSettingsPromise

    colorStyleSettingsLoading.value = true
    loadColorStyleSettingsPromise = requestColorStyleSettings()
      .then((payload) => {
        applyColorStyleSettingsPayload(payload)
        colorStyleSettingsReady.value = true
        return payload
      })
      .catch((error) => {
        colorStyleSettingsReady.value = true
        throw error
      })
      .finally(() => {
        colorStyleSettingsLoading.value = false
        loadColorStyleSettingsPromise = null
      })

    return loadColorStyleSettingsPromise
  }

  const ensureColorStyleSettingsLoaded = async () => {
    if (colorStyleSettingsReady.value && !isPageRefreshing()) return
    await loadColorStyleSettings()
  }

  const updateColorStyleSettings = async ({ directionMode: nextDirectionMode, paletteMode: nextPaletteMode } = {}) => {
    const payload = {}
    const previousDirectionMode = directionMode.value
    const previousPaletteMode = paletteMode.value

    if (nextDirectionMode !== undefined) {
      payload.direction_mode = normalizeDirectionMode(nextDirectionMode, directionMode.value)
    }
    if (nextPaletteMode !== undefined) {
      payload.palette_mode = normalizePaletteMode(nextPaletteMode, paletteMode.value)
    }
    if (!Object.keys(payload).length) {
      return {
        directionMode: directionMode.value,
        paletteMode: paletteMode.value,
      }
    }

    const seq = colorStyleSaveSeq.next()
    const optimisticDirectionMode = normalizeDirectionMode(
      payload.direction_mode,
      previousDirectionMode,
    )
    const optimisticPaletteMode = normalizePaletteMode(payload.palette_mode, previousPaletteMode)
    if (payload.direction_mode !== undefined || payload.palette_mode !== undefined) {
      directionMode.value = optimisticDirectionMode
      paletteMode.value = optimisticPaletteMode
      persistColorStyleSettings(optimisticDirectionMode, optimisticPaletteMode)
      applyColorStyleCssVariables(optimisticDirectionMode, optimisticPaletteMode)
    }

    try {
      const { data } = await api.post('/settings/color-style', payload)
      const nextPayload = data || {}
      if (colorStyleSaveSeq.isCurrent(seq)) {
        applyColorStyleSettingsPayload(nextPayload)
        colorStyleSettingsReady.value = true
      }
      return nextPayload
    } catch (error) {
      if (colorStyleSaveSeq.isCurrent(seq)) {
        directionMode.value = previousDirectionMode
        paletteMode.value = previousPaletteMode
        persistColorStyleSettings(previousDirectionMode, previousPaletteMode)
        applyColorStyleCssVariables(previousDirectionMode, previousPaletteMode)
      }
      throw error
    }
  }

  return {
    directionMode,
    paletteMode,
    colorStyleSettingsReady,
    colorStyleSettingsLoading,
    ensureColorStyleSettingsLoaded,
    loadColorStyleSettings,
    updateColorStyleSettings,
  }
}
