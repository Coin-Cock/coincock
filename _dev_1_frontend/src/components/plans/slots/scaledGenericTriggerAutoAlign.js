import { onUnmounted, watch } from 'vue'
import api from '@/services/api/client'
import {
  FRONTEND_POLLING_KEYS,
  getFrontendPollingIntervalMs,
} from '@/composables/app/useFrontendPollingSettings'
import { SCALED_SEGMENT_PARAM_MODE } from '@/composables/plan/scaledSmartRuleProfile'

const SCALED_TRIGGER_ALIGN_SCENE = 'PLAN_SCALED_SLOT_TRIGGER_ALIGN'
const scaledTriggerAlignState = new Map()

const normalizeText = (value) => String(value ?? '').trim()
const normalizeUpper = (value) => normalizeText(value).toUpperCase()
const parsePositiveNumber = (value) => {
  const numeric = Number.parseFloat(value)
  return Number.isFinite(numeric) && numeric > 0 ? numeric : null
}

const splitAccountId = (value) => {
  const [exchange = '', account = ''] = normalizeText(value).split('/')
  return {
    exchange: normalizeText(exchange).toLowerCase(),
    account: normalizeText(account),
  }
}

const resolveTriggerValue = (props, runtime) =>
  parsePositiveNumber(runtime?.triggerPrice?.value ?? props.slotConfig?.triggerPrice)

const hasExplicitTriggerCondition = (slotConfig) => {
  const source = slotConfig && typeof slotConfig === 'object' ? slotConfig : {}
  const nested = source.params && typeof source.params === 'object' ? source.params : {}
  const rawValue = source.triggerCondition ?? source.trigger_condition ?? nested.triggerCondition
  return rawValue !== undefined && rawValue !== null && normalizeText(rawValue) !== ''
}

const resolvePriceParams = (props, runtime) => {
  const selected = splitAccountId(props.selectedAccount)
  const planParams = props.planParams && typeof props.planParams === 'object' ? props.planParams : {}
  const slotConfig = props.slotConfig && typeof props.slotConfig === 'object' ? props.slotConfig : {}
  const symbolRaw = normalizeUpper(
    runtime?.symbol?.value ||
      slotConfig.symbol ||
      planParams.symbol ||
      '',
  )
  const [baseSymbol, symbolQuote] = symbolRaw.split('/')
  const symbol = normalizeText(baseSymbol).toUpperCase()
  const quoteCurrency = normalizeUpper(
    runtime?.quoteCurrency?.value ||
      slotConfig.quote_currency ||
      slotConfig.quoteCurrency ||
      planParams.quote_currency ||
      planParams.quoteCurrency ||
      symbolQuote ||
      '',
  )
  const marketType = normalizeUpper(
    runtime?.marketType?.value ||
      slotConfig.marketType ||
      slotConfig.market_type ||
      planParams.marketType ||
      planParams.market_type ||
      '',
  )
  const exchange = selected.exchange || normalizeText(slotConfig.exchange || planParams.exchange).toLowerCase()
  const account = selected.account || normalizeText(slotConfig.account || planParams.account)
  const hyperliquidDexType =
    runtime?.hyperliquidTradePair?.selectedDexType?.value ||
    slotConfig.hyperliquidDexType ||
    slotConfig.hyperliquid_dex_type ||
    planParams.hyperliquidDexType ||
    planParams.hyperliquid_dex_type ||
    ''

  if (!exchange || !symbol || !quoteCurrency || !marketType || marketType === 'PM') return null

  return {
    exchange,
    account,
    symbol,
    quote_currency: quoteCurrency,
    market_type: marketType,
    hyperliquid_dex_type: hyperliquidDexType || undefined,
  }
}

const resolveContext = (props, runtime, strategyKey) => {
  if (props.mode !== 'EMBEDDED') return null
  const slotConfig = props.slotConfig && typeof props.slotConfig === 'object' ? props.slotConfig : {}
  const lockContext = normalizeUpper(slotConfig._scaledEmbeddedLockContext)
  const segmentMode = normalizeUpper(slotConfig._scaledSegmentParamMode)
  if (lockContext !== 'GENERIC_TRIGGER') return null
  if (segmentMode && segmentMode !== SCALED_SEGMENT_PARAM_MODE.GENERIC_TRIGGER) return null
  if (hasExplicitTriggerCondition(slotConfig)) return null

  const trigger = resolveTriggerValue(props, runtime)
  if (!trigger) return null

  const priceParams = resolvePriceParams(props, runtime)
  if (!priceParams) return null

  const planId = normalizeText(slotConfig._scaledPlanId || props.planId)
  const sessionKey = normalizeText(slotConfig._scaledConfigSessionKey)
  const slotIndex = normalizeText(slotConfig._si ?? slotConfig._trayMeta?._si ?? slotConfig.index)
  const taskIndex = normalizeText(slotConfig._ti ?? slotConfig._trayMeta?._ti ?? slotConfig.taskIndex)
  const contextLabel = `Scaled-${planId || '--'}-${slotIndex || '--'}`
  const key = [
    'scaled-generic-trigger',
    sessionKey,
    planId,
    slotIndex,
    taskIndex,
    priceParams.exchange,
    priceParams.account,
    priceParams.market_type,
    priceParams.symbol,
    priceParams.quote_currency,
    trigger,
  ].join('|')

  return {
    key,
    trigger,
    strategyKey: normalizeText(strategyKey),
    priceParams: {
      ...priceParams,
      scene: SCALED_TRIGGER_ALIGN_SCENE,
      context_label: contextLabel,
    },
  }
}

const resolveCondition = (price, trigger) => {
  if (price > trigger) return '<='
  if (price < trigger) return '>='
  return ''
}

const ensureState = (key) => {
  if (!scaledTriggerAlignState.has(key)) {
    scaledTriggerAlignState.set(key, {
      resolved: false,
      condition: '',
      price: 0,
      promise: null,
    })
  }
  return scaledTriggerAlignState.get(key)
}

export function useScaledGenericTriggerAutoAlign(props, runtime, { strategyKey = '' } = {}) {
  let timer = null
  let runToken = 0

  const clearTimer = () => {
    if (!timer) return
    clearTimeout(timer)
    timer = null
  }

  const stop = () => {
    runToken += 1
    clearTimer()
  }

  const hasManualOverride = () => Boolean(runtime?.hasManualTriggerConditionOverride?.value)

  const applyResolvedCondition = (state) => {
    if (!state?.condition) return
    if (hasManualOverride()) return
    if (runtime?.currentPriceRef) runtime.currentPriceRef.value = state.price
    if (runtime?.triggerCondition) runtime.triggerCondition.value = state.condition
  }

  const fetchAndResolve = async (context, token) => {
    const state = ensureState(context.key)
    if (state.resolved) {
      applyResolvedCondition(state)
      return true
    }
    if (state.promise) {
      await state.promise
      if (token === runToken) applyResolvedCondition(state)
      return state.resolved
    }

    state.promise = api
      .get('/price', {
        params: context.priceParams,
        timeout: 1200,
      })
      .then((res) => {
        const price = parsePositiveNumber(res?.data?.price)
        if (!price) return false
        state.price = price
        state.condition = resolveCondition(price, context.trigger)
        state.resolved = true
        return true
      })
      .catch(() => false)
      .finally(() => {
        state.promise = null
      })

    const resolved = await state.promise
    if (resolved && token === runToken) applyResolvedCondition(state)
    return Boolean(resolved)
  }

  const schedule = (context, token) => {
    clearTimer()
    timer = setTimeout(async () => {
      if (token !== runToken || hasManualOverride()) return
      const done = await fetchAndResolve(context, token)
      if (!done && token === runToken && !hasManualOverride()) schedule(context, token)
    }, Math.max(1000, getFrontendPollingIntervalMs(FRONTEND_POLLING_KEYS.LIVE_PRICE)))
  }

  watch(
    () => [
      props.mode,
      props.selectedAccount,
      props.slotConfig?._scaledEmbeddedLockContext,
      props.slotConfig?._scaledSegmentParamMode,
      props.slotConfig?._scaledPlanId,
      props.slotConfig?._scaledConfigSessionKey,
      props.slotConfig?._si,
      props.slotConfig?._ti,
      props.slotConfig?.index,
      props.slotConfig?.taskIndex,
      props.slotConfig?.triggerPrice,
      props.slotConfig?.triggerCondition,
      props.planParams?.symbol,
      props.planParams?.quote_currency,
      props.planParams?.marketType,
      runtime?.symbol?.value,
      runtime?.quoteCurrency?.value,
      runtime?.marketType?.value,
      runtime?.triggerPrice?.value,
      runtime?.hasManualTriggerConditionOverride?.value,
    ],
    async () => {
      stop()
      if (hasManualOverride()) return
      const context = resolveContext(props, runtime, strategyKey)
      if (!context) return

      const token = runToken
      const state = ensureState(context.key)
      if (state.resolved) {
        applyResolvedCondition(state)
        return
      }

      const done = await fetchAndResolve(context, token)
      if (!done && token === runToken && !hasManualOverride()) schedule(context, token)
    },
    { immediate: true },
  )

  onUnmounted(stop)
}
