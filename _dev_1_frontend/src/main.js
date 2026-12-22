import { createApp } from 'vue'
import './assets/styles/main.css'
import './assets/styles/mobileAppLayout.css'
import i18n, { initializeI18n } from './i18n'
import { numberInput } from './directives/numberInput'
import { optionTitle } from './directives/optionTitle'
import { isWebsiteDemo, websiteDemoLogo } from './websiteDemo/mode'

const bootstrapApp = async () => {
  await initializeI18n()
  if (isWebsiteDemo) {
    document.title = i18n.global.t('ui.website_demo.product')
    const icon = document.querySelector('link[rel="icon"]')
    icon.href = websiteDemoLogo
    icon.type = 'image/webp'
  }
  const { default: App } = await import('./App.vue')
  const app = createApp(App)
  app.use(i18n)
  app.directive('number-input', numberInput)
  app.directive('option-title', optionTitle)
  app.mount('#app')
  if (isWebsiteDemo) return
  const { verifyConnection } = await import('./services/api/authorization')
  await verifyConnection({ load: true })
}

bootstrapApp().catch((error) => {
  console.error('[App] bootstrap failed', error)
})
