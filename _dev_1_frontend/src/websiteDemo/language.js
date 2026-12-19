import { ref } from 'vue'
import { isWebsiteDemo } from './mode'

const normalizeLanguage = (value) => value === 'zh' || value === 'en' ? value : null

export function readDemoLocale() {
  const selected = normalizeLanguage(new URLSearchParams(window.location.search).get('lang'))
  const browserLanguage = navigator.languages?.[0] || navigator.language || ''
  return (selected ?? (/^zh(?:-|$)/i.test(browserLanguage) ? 'zh' : 'en')) === 'zh' ? 'zh-MY' : 'en'
}

const readDemoLogLanguage = () =>
  normalizeLanguage(new URLSearchParams(window.location.search).get('logs')) ??
  (readDemoLocale() === 'zh-MY' ? 'zh' : 'en')

const logLanguage = ref(isWebsiteDemo ? readDemoLogLanguage() : 'en')
const savingLogLanguage = ref(false)

function updateDemoUrl(params) {
  const url = new URL(window.location.href)
  for (const [name, value] of Object.entries(params)) url.searchParams.set(name, value)
  window.history.replaceState(window.history.state, '', url)
}

export function persistDemoLocale(locale) {
  updateDemoUrl({ lang: locale === 'zh-MY' ? 'zh' : 'en', logs: logLanguage.value })
}

async function loadLogLanguage() {
  logLanguage.value = readDemoLogLanguage()
}

async function updateLogLanguage(value) {
  const language = normalizeLanguage(value)
  if (!language) return
  updateDemoUrl({ logs: language })
  logLanguage.value = language
}

export function useDemoLogLanguage() {
  return { logLanguage, savingLogLanguage, loadLogLanguage, updateLogLanguage }
}
