import { createI18n } from 'vue-i18n'
import { APP_LOCALE_STORAGE_KEY } from '@/constants/app/displayPreferences'
import { isWebsiteDemo } from '@/websiteDemo/mode'
import { readDemoLocale } from '@/websiteDemo/language'

export const DEFAULT_LOCALE = 'en'
export const SUPPORTED_LOCALES = Object.freeze([DEFAULT_LOCALE, 'zh-MY'])

const SUPPORTED_LOCALE_SET = new Set(SUPPORTED_LOCALES)

const REQUIRED_NAMESPACES = Object.freeze(['ui', 'strategy', 'plan'])

const messageLoaders = import.meta.glob('./messages/*/*.json')

const getLocaleNamespacePath = (locale, namespace) => `./messages/${locale}/${namespace}.json`

for (const locale of SUPPORTED_LOCALES) {
  for (const namespace of REQUIRED_NAMESPACES) {
    if (!messageLoaders[getLocaleNamespacePath(locale, namespace)]) {
      throw new Error(`[i18n] Missing namespace '${namespace}' in locale '${locale}'`)
    }
  }
}

const extractModuleMessages = (moduleValue) => moduleValue.default || moduleValue

export const resolveLocale = (rawLocale) =>
  SUPPORTED_LOCALE_SET.has(rawLocale) ? rawLocale : DEFAULT_LOCALE

const syncDocumentLangDir = (locale) => {
  if (typeof document === 'undefined') return
  document.documentElement.setAttribute('lang', locale)
  document.documentElement.setAttribute('dir', 'ltr')
}

const readInitialLocale = () => {
  if (isWebsiteDemo) return readDemoLocale()
  if (typeof localStorage === 'undefined') return DEFAULT_LOCALE

  try {
    return resolveLocale(localStorage.getItem(APP_LOCALE_STORAGE_KEY))
  } catch {
    return DEFAULT_LOCALE
  }
}

const initialLocale = readInitialLocale()

// 热更新时，组件中的 $t 和重新导入的 tGlobal 必须共用应用已安装的实例。
const i18n = import.meta.hot?.data.i18n ?? createI18n({
  legacy: false,
  locale: initialLocale,
  fallbackLocale: DEFAULT_LOCALE,
  messages: {},
})

const installLocaleMessages = async (locale) => {
  const namespaceMessages = {}
  for (const namespace of REQUIRED_NAMESPACES) {
    const modulePath = getLocaleNamespacePath(locale, namespace)
    const loader = messageLoaders[modulePath]
    if (!loader) {
      throw new Error(`[i18n] Missing namespace '${namespace}' in locale '${locale}'`)
    }

    const moduleValue = await loader()
    namespaceMessages[namespace] = extractModuleMessages(moduleValue)
  }

  i18n.global.setLocaleMessage(locale, namespaceMessages)
}

if (import.meta.hot) {
  import.meta.hot.data.i18n = i18n
  import.meta.hot.accept()
  for (const locale of i18n.global.availableLocales) {
    void installLocaleMessages(locale)
  }
}

export const loadLocaleMessages = async (rawLocale) => {
  const locale = resolveLocale(rawLocale)
  if (!i18n.global.availableLocales.includes(locale)) await installLocaleMessages(locale)
  return locale
}

export const initializeI18n = async () => {
  await loadLocaleMessages(DEFAULT_LOCALE)
  if (initialLocale !== DEFAULT_LOCALE) {
    await loadLocaleMessages(initialLocale)
  }

  i18n.global.locale.value = initialLocale
  syncDocumentLangDir(initialLocale)
  return initialLocale
}

export const setLocale = async (rawLocale) => {
  const locale = await loadLocaleMessages(rawLocale)
  i18n.global.locale.value = locale
  syncDocumentLangDir(locale)
  return locale
}

export const tGlobal = (key, params) => i18n.global.t(key, params)

export default i18n
