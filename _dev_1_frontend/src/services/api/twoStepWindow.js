export const TWO_STEP_WINDOW_HEADER = 'x-two-step-window'
const LIFETIME_MS = 180000
let verifiedWindow

export function readTwoStepWindow(address) {
  if (verifiedWindow && Date.now() >= verifiedWindow.expiresAt) clearTwoStepWindow()
  return verifiedWindow?.address === address ? verifiedWindow.token : undefined
}

export function saveTwoStepWindow(address, token) {
  if (typeof token !== 'string' || !/^[A-Za-z0-9_-]{43}$/.test(token)) throw new Error('TWO_STEP_WINDOW_INVALID')
  verifiedWindow = { address, token, expiresAt: Date.now() + LIFETIME_MS }
}

export function clearTwoStepWindow() {
  verifiedWindow = undefined
}
