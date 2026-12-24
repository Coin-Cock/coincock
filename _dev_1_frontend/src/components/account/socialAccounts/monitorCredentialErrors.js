import { tGlobal } from '@/i18n'

const credentialErrorCodes = new Set([
  'monitor_credentials_key_corrupt',
  'monitor_credentials_key_missing',
  'monitor_credentials_decryption_failed',
  'monitor_credentials_storage_unavailable',
  'monitor_credentials_storage_changed',
  'monitor_credentials_save_uncertain',
])

export const getMonitorCredentialErrorMessage = (error) => {
  const code = error?.response?.data?.detail?.code
  return credentialErrorCodes.has(code) ? tGlobal(`ui.app.text.${code}`) : ''
}
