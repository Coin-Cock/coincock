const excludedComponents = [
  '/components/account/apiKeys/ApiAccountModeGuideDialog.vue',
  '/components/account/apiKeys/ApiAccountSetupPanel.vue',
  '/components/account/socialAccounts/DiscordAccountSetupPanel.vue',
  '/components/account/socialAccounts/SocialAccountSetupPanel.vue',
  '/components/account/socialAccounts/TelegramAccountAuthModal.vue',
  '/components/account/socialAccounts/TwitterAccountSetupPanel.vue',
  '/components/user/authorization/AuthorizationLogin.vue',
]

const omittedComponent = '\0website-demo-unavailable-component'

export const websiteDemoAliases = excludedComponents.map((path) => ({
  find: `@${path}`,
  replacement: omittedComponent,
}))

export function websiteDemoPlugin() {
  return {
    name: 'coincock-website-demo',
    enforce: 'pre',
    load(id) {
      if (id === omittedComponent) return 'export default undefined'
    },
    transform(source, id) {
      if (!/\/src\/i18n\/messages\/[^/]+\/ui\.json$/.test(id)) return
      const messages = JSON.parse(source)
      // 钱包示例仅用于正式客户端的账号配置说明。
      delete messages.app.text.api_accounts_hl_api_wallet_private_key_image_note
      return { code: JSON.stringify(messages), map: null }
    },
    generateBundle(_, bundle) {
      for (const file of Object.values(bundle)) {
        if (/hyperliquid-(main-wallet|api-wallet)|twitter-bearer-token|coincock-login/.test(file.fileName)) {
          this.error(`Account setup asset included in website demo: ${file.fileName}`)
        }
      }
    },
  }
}
