import { tGlobal } from '@/i18n'
// src/utils/api.js
import axios from 'axios'
import { resolveBackendI18nPayloadDeep } from '@/i18n/backendI18nPayload'
import { addQuoteSymbolToHistory, addSymbolToHistory } from '@/utils/symbolHistory'
import { isPowerRequestAllowed, systemPowerState } from '@/composables/app/systemPowerState'
import { authorizationState, clearConnectionCredential, credentialVersion, getBrowserToken, serverAddress } from './connection'
import { isNative } from './clientPlatform'
import { desktopAdapter } from './desktopAdapter'
import { readTwoStepWindow, TWO_STEP_WINDOW_HEADER } from './twoStepWindow'
import { isWebsiteDemo } from '@/websiteDemo/mode'
import { getDemoResponse } from '@/websiteDemo/responses'

// Global live price polling interval (ms)
export const LIVE_PRICE_POLL_INTERVAL_MS = 2000

const isPredictionMarketHistoryPayload = (marketType) =>
  String(marketType || '').trim().toUpperCase() === 'PM'

const readQuoteCurrencyFromSymbolText = (symbol) => {
  const parts = String(symbol || '').split('/')
  if (parts.length < 2) return ''
  return String(parts[1] || '').trim().toUpperCase()
}

const readTradeHistoryFields = (data) => {
  if (data instanceof URLSearchParams) {
    const symbol = data.get('symbol') || ''
    return {
      symbol,
      quoteCurrency:
        data.get('quoteCurrency') ||
        data.get('quote_currency') ||
        readQuoteCurrencyFromSymbolText(symbol),
      marketType: data.get('marketType') || data.get('market_type') || '',
    }
  }
  if (typeof FormData !== 'undefined' && data instanceof FormData) {
    const symbol = data.get('symbol') || ''
    return {
      symbol,
      quoteCurrency:
        data.get('quoteCurrency') ||
        data.get('quote_currency') ||
        readQuoteCurrencyFromSymbolText(symbol),
      marketType: data.get('marketType') || data.get('market_type') || '',
    }
  }
  if (data && typeof data === 'object') {
    const strategyConfig =
      data.strategy_config && typeof data.strategy_config === 'object' ? data.strategy_config : {}
    const symbol = data.symbol || strategyConfig.symbol || ''
    return {
      symbol,
      quoteCurrency:
        data.quoteCurrency ||
        data.quote_currency ||
        strategyConfig.quoteCurrency ||
        strategyConfig.quote_currency ||
        readQuoteCurrencyFromSymbolText(symbol),
      marketType:
        data.marketType ||
        data.market_type ||
        strategyConfig.marketType ||
        strategyConfig.market_type ||
        '',
    }
  }
  if (typeof data === 'string' && data.trim()) {
    try {
      const parsed = JSON.parse(data)
      return readTradeHistoryFields(parsed)
    } catch {
      const parsed = new URLSearchParams(data)
      const symbol = parsed.get('symbol') || ''
      return {
        symbol,
        quoteCurrency:
          parsed.get('quoteCurrency') ||
          parsed.get('quote_currency') ||
          readQuoteCurrencyFromSymbolText(symbol),
        marketType: parsed.get('marketType') || parsed.get('market_type') || '',
      }
    }
  }
  return { symbol: '', quoteCurrency: '', marketType: '' }
}

// 创建一个 axios 实例
const api = axios.create({
  adapter: isNative ? desktopAdapter : undefined,
  timeout: 10000, // 10秒超时
})

// [新增] 请求拦截器：自动注入鉴权 Token
api.interceptors.request.use(
  (config) => {
    if (isWebsiteDemo) {
      config.adapter = getDemoResponse
      return config
    }
    const url = String(config.url || '')
    if (!url.startsWith('/') || url.startsWith('//') || url.includes('\\')) {
      throw new axios.CanceledError('INVALID_BACKEND_PATH')
    }
    const path = new URL(url, 'http://power.local').pathname
    if (['unauthenticated', 'disconnected', 'revoked'].includes(authorizationState.value)) {
      throw new axios.CanceledError('BACKEND_AUTHORIZATION_REQUIRED')
    }
    if (!isPowerRequestAllowed(String(config.method || 'get').toUpperCase(), path)) {
      throw new axios.CanceledError(tGlobal('ui.app.text.power_commands_locked'))
    }
    if (!serverAddress.value) throw new axios.CanceledError('BACKEND_ADDRESS_MISSING')
    config.baseURL = serverAddress.value
    config.credentialVersion = credentialVersion
    const twoStepWindow = readTwoStepWindow(config.baseURL)
    if (twoStepWindow) config.headers[TWO_STEP_WINDOW_HEADER] = twoStepWindow
    if (isNative) return config
    const token = getBrowserToken()
    if (token) {
      config.headers['x-trade-token'] = token
    }
    return config
  },
  (error) => {
    return Promise.reject(error)
  },
)

// [新增] 响应拦截器：统一处理 403 错误
api.interceptors.response.use(
  (response) => {
    try {
      const config = response?.config || {}
      const method = String(config.method || '').toUpperCase()
      const url = String(config.url || '')
      const shouldCapture =
        method === 'POST' &&
        (url.includes('/execute_strategy') || /\/plans\/[^/]+\/dispatch$/.test(url))

      if (shouldCapture) {
        const { symbol, quoteCurrency, marketType } = readTradeHistoryFields(config.data)

        if (symbol && !isPredictionMarketHistoryPayload(marketType)) {
          addSymbolToHistory(symbol)
          addQuoteSymbolToHistory(quoteCurrency)
        }
      }
    } catch {
      // ignore symbol history side effects
    }
    response.data = resolveBackendI18nPayloadDeep(response.data)
    return response
  },
  (error) => {
    const powerDetail = error.response?.data?.detail
    const authCode = powerDetail?.code
    if (error.config?.credentialVersion === credentialVersion &&
        ['TRADE_AUTH_REVOKED', 'TRADE_AUTH_INVALID', 'TRADE_IP_BLOCKED'].includes(authCode)) {
      if (authCode === 'TRADE_IP_BLOCKED') authorizationState.value = 'disconnected'
      else void clearConnectionCredential(authCode === 'TRADE_AUTH_REVOKED' ? 'revoked' : 'unauthenticated').catch(() => {})
      console.warn('[AUTH]', tGlobal('ui.api.status.trade_auth_failed'))
    }
    if (powerDetail?.code === 'SYSTEM_POWER_OFF') systemPowerState.value = powerDetail.power_state
    if (error.response?.data) {
      error.response.data = resolveBackendI18nPayloadDeep(error.response.data)
    }
    return Promise.reject(error)
  },
)

export function releaseWebhookReservation(key, keepalive) {
  if (isWebsiteDemo || authorizationState.value !== 'authorized') return Promise.resolve()
  if (!keepalive || isNative || !serverAddress.value) {
    return api.post('/alerts/webhook/release', { key })
  }
  return fetch(`${serverAddress.value}/alerts/webhook/release`, {
    method: 'POST',
    keepalive: true,
    headers: {
      'Content-Type': 'application/json',
      'x-trade-token': getBrowserToken(),
    },
    body: JSON.stringify({ key }),
  })
}

export default api
