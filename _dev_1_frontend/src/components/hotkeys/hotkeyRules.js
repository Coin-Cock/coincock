export const HOTKEY_TYPES = ['page', 'task']
export const HOTKEY_SETTINGS_DEFAULTS = Object.freeze({
  enabled: true,
  display: 'manual',
  initialEnabled: false,
  functions: ['page', 'task'],
  confirmation: ['page', 'task'],
  cooldown: null,
})

export const normalizeHotkeySettings = (settings = HOTKEY_SETTINGS_DEFAULTS) => ({
  enabled: settings.enabled === true,
  display: ['always', 'hover', 'manual'].includes(settings.display) ? settings.display : 'always',
  initialEnabled: settings.initialEnabled === true,
  functions: HOTKEY_TYPES.filter((type) => settings.functions?.includes(type)),
  confirmation: HOTKEY_TYPES.filter((type) => settings.confirmation?.includes(type)),
  cooldown:
    settings.cooldown !== null &&
    settings.cooldown !== undefined &&
    settings.cooldown !== '' &&
    Number.isFinite(Number(settings.cooldown)) &&
    Number(settings.cooldown) >= 0
      ? Math.min(86400, Number(settings.cooldown))
      : null,
})

export const isHotkeyNameValid = (name) => name.trim().length > 0

export const formatHotkey = (hotkey) => hotkey?.replaceAll('+', ' + ') || ''

export const readHotkey = (event) => {
  if (event.metaKey || !/^(Digit|Numpad)[0-9]$/.test(event.code)) return ''
  const modifiers = [event.ctrlKey && 'Ctrl', event.altKey && 'Alt', event.shiftKey && 'Shift']
    .filter(Boolean)
    .join('+')
  if (!['Alt', 'Shift', 'Ctrl+Shift', 'Ctrl+Alt'].includes(modifiers)) return ''
  return `${modifiers}+${event.code.slice(-1)}`
}

export const hotkeyInitials = (name) =>
  name.match(/[\u3400-\u9fff]/u)?.[0] || Array.from(name).slice(0, 2).join('')
