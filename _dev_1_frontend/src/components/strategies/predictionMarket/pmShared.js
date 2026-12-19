import { computed, ref } from 'vue'
import api, { LIVE_PRICE_POLL_INTERVAL_MS } from '@/services/api/client'
import { formatPlainNumberText } from '@/utils/plainNumberText'
import { tGlobal } from '@/i18n'
import { POSITION_SCENE_KEYS } from '@/composables/market/runtimeSceneLabels'
import { resolvePredictionMarketProviderIdFromAccount } from '@/composables/predictionMarkets/predictionMarketAccount'
import {
  formatPolymarketSpecificMarketText,
  getPolymarketIdentifierMode,
  isPolymarketMarketInput,
  normalizePolymarketMarketInput,
} from '@/components/predictionMarkets/polymarketLinkUtils'
import {
  isHyperliquidLink,
  normalizeHyperliquidLink,
  normalizeHyperliquidRawAssetId,
} from '@/components/predictionMarkets/hyperliquidOutcomeUtils'

export const PM_MARKET_TYPE = 'PM'
export const PM_PRICE_DISPLAY_FACTOR = 100
export const PM_ACTIVATION_PRICE_TYPE_LAST = 'LAST'
export const PM_ACTIVATION_PRICE_TYPE_MID = 'MID'
const PM_STRICT_CENTS_MIN_FALLBACK = 1
const PM_STRICT_CENTS_MAX_FALLBACK = 99
export const PM_TWAP_FIXED_MIN_NOTIONAL = 1
export const PM_TWAP_FIXED_STEP_SIZE = 0.1
export const getPmCentSymbol = () => tGlobal('ui.app.text.prediction_markets_cent_symbol')

export const isPredictionMarketMarketType = (marketType) =>
  String(marketType || '').trim().toUpperCase() === PM_MARKET_TYPE

export const normalizePmActivationPriceType = (value) =>
  String(value || '').trim().toUpperCase() === PM_ACTIVATION_PRICE_TYPE_MID
    ? PM_ACTIVATION_PRICE_TYPE_MID
    : PM_ACTIVATION_PRICE_TYPE_LAST

export const getPmActivationPriceTypeLabel = (value) =>
  normalizePmActivationPriceType(value) === PM_ACTIVATION_PRICE_TYPE_MID
    ? tGlobal('strategy.strategy_alert.text.price_type_mid_short')
    : tGlobal('strategy.strategy_alert.text.price_type_last_short')

export const buildPmActivationPriceTypePayload = (value) => {
  const priceType = normalizePmActivationPriceType(value)
  return {
    pmTriggerPriceType: priceType,
    pm_trigger_price_type: priceType,
    triggerPriceType: priceType,
    trigger_price_type: priceType,
  }
}

export const normalizePredictionMarketProviderId = (value) =>
  ['hyperliquid', 'hl'].includes(String(value || '').trim().toLowerCase())
    ? 'hyperliquid'
    : 'polymarket'

const resolveExplicitPredictionMarketProviderId = (value) => {
  const normalized = String(value || '').trim().toLowerCase()
  if (!normalized) return ''
  if (normalized === 'hyperliquid' || normalized === 'hl') return 'hyperliquid'
  if (normalized === 'polymarket' || normalized === 'poly') return 'polymarket'
  return ''
}

export const resolvePredictionMarketProviderIdFromSource = (source = {}, selectedAccount = '') => {
  const explicitProviderId = resolveExplicitPredictionMarketProviderId(
    source?.provider_id || source?.providerId || source?.exchange || '',
  )
  if (explicitProviderId) return explicitProviderId
  const accountExchange = String(selectedAccount || source?.account_id || source?.account || '')
    .trim()
    .split('/')[0]
    ?.toLowerCase()
  return accountExchange === 'hyperliquid' ? 'hyperliquid' : 'polymarket'
}

export const resolvePmSubmittedTokenId = ({
  providerId = '',
  selectedOption = null,
  form = {},
  tokenId = '',
} = {}) => {
  const option = selectedOption && typeof selectedOption === 'object' ? selectedOption : {}
  const formState = form && typeof form === 'object' ? form : {}
  const resolvedProviderId = providerId || resolvePredictionMarketProviderIdFromSource({ ...formState, ...option })
  const normalizedTokenId = String(
    tokenId ||
      option.token_id ||
      option.selected_token_id ||
      option.selectedTokenId ||
      option.tokenId ||
      formState.selectedTokenId ||
      formState.selected_token_id ||
      formState.token_id ||
      formState.tokenId ||
      '',
  ).trim()
  const rawAssetId = String(
    option.raw_asset_id ||
      option.rawAssetId ||
      formState.raw_asset_id ||
      formState.rawAssetId ||
      '',
  ).trim()
  return resolvedProviderId === 'hyperliquid' ? rawAssetId || normalizedTokenId : normalizedTokenId
}

export const resolvePmProviderAccountMismatchReason = ({
  form = {},
  selectedOption = null,
  selectedAccount = '',
} = {}) => {
  const option = selectedOption && typeof selectedOption === 'object' ? selectedOption : {}
  const formState = form && typeof form === 'object' ? form : {}
  const submittedTokenId = resolvePmSubmittedTokenId({ form: formState, selectedOption: option })
  if (!submittedTokenId) return ''

  const providerId = resolvePredictionMarketProviderIdFromSource({ ...formState, ...option })
  const accountProviderId = resolvePredictionMarketProviderIdFromAccount(selectedAccount)
  if (!providerId || !accountProviderId || providerId === accountProviderId) return ''
  return tGlobal('ui.app.text.prediction_markets_provider_account_mismatch')
}

export const normalizePredictionMarketMarketInput = (value) => {
  const rawText = String(value || '').trim()
  if (!rawText) return ''
  const polymarketInput = normalizePolymarketMarketInput(rawText)
  if (polymarketInput) return polymarketInput
  const hyperliquidLink = normalizeHyperliquidLink(rawText)
  if (hyperliquidLink) return hyperliquidLink
  return normalizeHyperliquidRawAssetId(rawText)
}

export const isPredictionMarketMarketInput = (value) =>
  isPolymarketMarketInput(value) || isHyperliquidLink(value) || Boolean(normalizeHyperliquidRawAssetId(value))

export const normalizePmSharesText = (value) => formatPlainNumberText(value)

export const usePredictionMarketPositionShares = ({
  selectedAccountRef,
  tokenIdRef,
  enabledRef = null,
  debugLabel = 'PM',
} = {}) => {
  const positionShares = ref(null)
  const positionLoading = ref(false)
  let requestSeq = 0

  const positionSharesValue = computed(() => {
    const shares = Number(positionShares.value)
    return Number.isFinite(shares) && shares > 0 ? shares : 0
  })

  const positionSharesText = computed(() => formatPlainNumberText(positionSharesValue.value))

  const loadPositionShares = async ({
    refresh = false,
    scene = POSITION_SCENE_KEYS.MANUAL_REFRESH,
  } = {}) => {
    const requestId = ++requestSeq
    const selectedAccount = String(selectedAccountRef?.value || '').trim()
    const tokenId = String(tokenIdRef?.value || '').trim()
    const enabled = enabledRef ? Boolean(enabledRef.value) : true

    if (!enabled || !selectedAccount || !tokenId) {
      positionShares.value = null
      positionLoading.value = false
      return
    }

    positionLoading.value = true
    try {
      let refreshedRow = null
      if (refresh) {
        const refreshPayload = await refreshPmTokenPositionShares({
          selectedAccount,
          tokenId,
          scene,
        })
        refreshedRow = refreshPayload?.row || null
      }
      if (requestId !== requestSeq) return
      const runtimePayload = await loadPmRuntimeSummary()
      if (requestId !== requestSeq) return
      const row = findPmPositionRow({
        runtimePayload,
        selectedAccount,
        tokenId,
      }) || refreshedRow
      positionShares.value = row?.shares ?? refreshPayloadShares(refreshedRow) ?? 0
    } catch (error) {
      if (requestId !== requestSeq) return
      positionShares.value = null
      console.error(`[${debugLabel}]`, tGlobal('ui.frontend_log.prediction_market_position_load_failed'), error)
    } finally {
      if (requestId === requestSeq) {
        positionLoading.value = false
      }
    }
  }

  const resetPositionShares = () => {
    requestSeq += 1
    positionShares.value = null
    positionLoading.value = false
  }

  return {
    positionShares,
    positionSharesValue,
    positionSharesText,
    positionLoading,
    loadPositionShares,
    resetPositionShares,
  }
}

export const normalizePmCentsInputText = (rawValue, { allowHundred = false } = {}) => {
  const raw = String(rawValue ?? '')
  const filtered = raw.replace(/[^\d.]/g, '')
  if (!filtered) return ''
  const normalized = filtered.startsWith('.') ? `0${filtered}` : filtered
  const [integerPart, ...decimalParts] = normalized.split('.')
  const nextValue = decimalParts.length
    ? `${integerPart}.${decimalParts.join('').replace(/\./g, '')}`
    : integerPart
  if (nextValue === '' || nextValue === '.' || nextValue === '0.') return nextValue
  const numericValue = Number(nextValue)
  if (!Number.isFinite(numericValue)) return ''
  if (!allowHundred && numericValue >= PM_PRICE_DISPLAY_FACTOR) {
    return String(PM_STRICT_CENTS_MAX_FALLBACK)
  }
  if (allowHundred && numericValue > PM_PRICE_DISPLAY_FACTOR) {
    return String(PM_PRICE_DISPLAY_FACTOR)
  }
  return nextValue
}

export const normalizePmCentsBlurText = (rawValue, { allowZero = false, allowHundred = false } = {}) => {
  const text = String(rawValue ?? '').trim()
  if (!text) return ''
  const numericValue = Number(text)
  if (!Number.isFinite(numericValue)) return ''
  if (!allowZero && numericValue <= 0) return String(PM_STRICT_CENTS_MIN_FALLBACK)
  if (allowZero && numericValue < 0) return '0'
  if (!allowHundred && numericValue >= PM_PRICE_DISPLAY_FACTOR) {
    return String(PM_STRICT_CENTS_MAX_FALLBACK)
  }
  if (allowHundred && numericValue > PM_PRICE_DISPLAY_FACTOR) {
    return String(PM_PRICE_DISPLAY_FACTOR)
  }
  return formatPlainNumberText(numericValue).replace(/\.0$/, '')
}

export const normalizePmCentsDistanceInputText = (rawValue, { allowHundred = false } = {}) => {
  return normalizePmCentsInputText(rawValue, { allowHundred })
}

export const normalizePmCentsDistanceBlurText = (
  rawValue,
  { allowZero = false, allowHundred = false } = {},
) => normalizePmCentsBlurText(rawValue, { allowZero, allowHundred })

export const convertPmCentsTextToPrice = (rawValue) => {
  const text = String(rawValue || '').trim()
  if (!text) return ''
  const normalized = text.startsWith('.') ? `0${text}` : text
  if (!/^\d+(?:\.\d+)?$/.test(normalized)) return ''

  const [integerPartRaw, fractionalPartRaw = ''] = normalized.split('.')
  const digits = `${integerPartRaw}${fractionalPartRaw}`.replace(/^0+(?=\d)/, '') || '0'
  const scale = fractionalPartRaw.length + 2

  if (digits === '0') return '0'
  if (digits.length <= scale) {
    const padded = digits.padStart(scale, '0')
    return `0.${padded}`.replace(/0+$/, '').replace(/\.$/, '')
  }

  const splitIndex = digits.length - scale
  return `${digits.slice(0, splitIndex)}.${digits.slice(splitIndex)}`
    .replace(/0+$/, '')
    .replace(/\.$/, '')
}

export const formatPmPriceText = (rawValue) => {
  const text = String(rawValue ?? '').trim()
  if (!text) return ''
  const parsed = Number(text)
  if (!Number.isFinite(parsed) || parsed < 0) return ''
  return (parsed * PM_PRICE_DISPLAY_FACTOR)
    .toPrecision(6)
    .replace(/\.?0+$/, '')
    .replace(/\.$/, '')
}

export const formatPmOptionalPriceText = (rawValue) => {
  const parsed = Number(rawValue)
  if (!Number.isFinite(parsed) || parsed <= 0) return ''
  return normalizePmCentsBlurText(formatPmPriceText(rawValue))
}

export const parsePmCentsNumber = (rawValue, { allowZero = false, allowHundred = false } = {}) => {
  const text = String(rawValue || '').trim()
  if (!text || text === '0.' || text === '.') return null
  const parsed = Number(text)
  if (!Number.isFinite(parsed)) return null
  const minValue = allowZero ? 0 : 0.00000001
  if (parsed < minValue) return null
  if (allowHundred ? parsed > PM_PRICE_DISPLAY_FACTOR : parsed >= PM_PRICE_DISPLAY_FACTOR) return null
  if (!allowZero && parsed <= 0) return null
  return parsed
}

export const formatPmCentsConfirmText = (value, { fallback = '--', allowZero = true } = {}) => {
  const numericValue = Number.parseFloat(String(value ?? '').trim())
  if (!Number.isFinite(numericValue)) return fallback
  if (!allowZero && numericValue <= 0) return fallback
  if (numericValue < 0) return fallback

  const centsText = String(Number((numericValue * PM_PRICE_DISPLAY_FACTOR).toPrecision(6)))
    .replace(/\.0+$/, '')
    .replace(/(\.\d*?)0+$/, '$1')
    .replace(/\.$/, '')
  return centsText ? `${centsText}${getPmCentSymbol()}` : fallback
}

export const buildPmPriceSuffixParts = (rawValue) => {
  const amountText = formatPmPriceText(rawValue)
  return amountText ? { amount: amountText, suffix: getPmCentSymbol() } : { amount: '--', suffix: '' }
}

export const normalizePmPositionRows = (runtimePayload) => {
  const items = Array.isArray(runtimePayload?.items) ? runtimePayload.items : []
  const rows = []
  for (const accountItem of items) {
    const positions = Array.isArray(accountItem?.markets?.PM?.positions)
      ? accountItem.markets.PM.positions
      : []
    for (const row of positions) {
      rows.push({
        accountId: String(accountItem?.account_id || '').trim(),
        account: String(accountItem?.account || '').trim(),
        tokenId: String(row?.token_id || row?.position_key || '').trim(),
        rawAssetId: String(row?.raw_asset_id || row?.rawAssetId || row?.token_id || row?.position_key || '').trim(),
        marketTitle: String(row?.market_title || row?.display_symbol || '').trim(),
        outcome: String(row?.outcome || '').trim().toUpperCase(),
        shares: Number(row?.position_size ?? row?.long ?? row?.size ?? row?.shares ?? 0),
        avgPrice: Number(row?.avg_price ?? row?.long_entry ?? 0),
        currentPrice: Number(row?.current_price ?? row?.last_trade_price ?? row?.midpoint ?? 0),
        value: Number(row?.current_value ?? row?.value ?? 0),
        raw: row,
      })
    }
  }
  return rows
}

export const findPmPositionRow = ({
  runtimePayload,
  selectedAccount,
  tokenId,
}) => {
  const normalizedTokenId = String(tokenId || '').trim()
  const normalizedSelectedAccount = String(selectedAccount || '').trim()
  if (!normalizedTokenId || !normalizedSelectedAccount) return null
  return (
    normalizePmPositionRows(runtimePayload).find((row) => {
      if (row.tokenId !== normalizedTokenId && row.rawAssetId !== normalizedTokenId) return false
      const normalizedRowAccountId = String(row.accountId || '').trim()
      const normalizedRowAccount = String(row.account || '').trim()
      return (
        normalizedRowAccountId === normalizedSelectedAccount ||
        `polymarket/${normalizedRowAccount}` === normalizedSelectedAccount ||
        `hyperliquid/${normalizedRowAccount}` === normalizedSelectedAccount ||
        normalizedRowAccountId.replace(/#pm$/i, '') === normalizedSelectedAccount
      )
    }) || null
  )
}

export const buildPmIdentifierDisplayText = ({ eventIdentifier, marketLabelDisplay }) =>
  formatPolymarketSpecificMarketText(eventIdentifier, marketLabelDisplay, '--')

export const resolvePmExposedStateValue = (value) => {
  if (value && typeof value === 'object' && 'value' in value) {
    return value.value
  }
  return value
}

export const resolvePmFormFromStrategyRef = (strategyRef) => {
  const form = resolvePmExposedStateValue(strategyRef?.pmForm)
  return form && typeof form === 'object' ? form : {}
}

export const resolvePmExecutionTokenIdFromStrategyRef = (strategyRef) =>
  String(resolvePmExposedStateValue(strategyRef?.pmExecutionTokenId) || '').trim()

export const resolvePmSelectedOptionFromStrategyRef = (strategyRef) => {
  const option = resolvePmExposedStateValue(strategyRef?.pmSelectedOption)
  return option && typeof option === 'object' ? option : null
}

export const buildPmSelectedOptionFromPreset = (presetParams = {}) => {
  if (!presetParams || typeof presetParams !== 'object') return null
  const tokenId = String(
    presetParams.selectedTokenId ||
      presetParams.selected_token_id ||
      presetParams.token_id ||
      '',
  ).trim()
  if (!tokenId) return null

  const outcomeSide = String(presetParams.outcomeSide || presetParams.outcome_side || 'YES')
    .trim()
    .toUpperCase()
  return {
    provider_id: resolvePredictionMarketProviderIdFromSource(presetParams),
    providerId: resolvePredictionMarketProviderIdFromSource(presetParams),
    exchange: resolvePredictionMarketProviderIdFromSource(presetParams),
    token_id: tokenId,
    raw_asset_id: presetParams.raw_asset_id || presetParams.rawAssetId || '',
    outcome_index: outcomeSide === 'NO' ? 1 : 0,
    event_title: presetParams.event_title || presetParams.eventTitle || presetParams.title || '',
    eventTitle: presetParams.eventTitle || presetParams.event_title || presetParams.title || '',
    title: presetParams.title || presetParams.event_title || presetParams.eventTitle || '',
    outcome_label_display:
      presetParams.outcome_label_display ||
      presetParams.outcomeLabelDisplay ||
      presetParams.outcome_label_raw ||
      presetParams.outcomeLabelRaw ||
      outcomeSide,
    outcome_label_raw: presetParams.outcome_label_raw || presetParams.outcomeLabelRaw || outcomeSide,
    market_label_display:
      presetParams.market_label_display ||
      presetParams.marketLabelDisplay ||
      presetParams.market_option_label ||
      presetParams.marketOptionLabel ||
      presetParams.instrument_label ||
      presetParams.title ||
      '',
    market_option_label: presetParams.market_option_label || presetParams.marketOptionLabel || '',
    market_group_label: presetParams.market_group_label || presetParams.marketGroupLabel || '',
    market_alias_label:
      presetParams.market_alias_label ||
      presetParams.marketAliasLabel ||
      presetParams.market_group_title ||
      presetParams.marketGroupTitle ||
      presetParams.market_label_display ||
      presetParams.marketLabelDisplay ||
      '',
    marketAliasLabel:
      presetParams.marketAliasLabel ||
      presetParams.market_alias_label ||
      presetParams.marketGroupTitle ||
      presetParams.market_group_title ||
      presetParams.marketLabelDisplay ||
      presetParams.market_label_display ||
      '',
    market_question:
      presetParams.market_question ||
      presetParams.marketQuestion ||
      presetParams.market_label_display ||
      presetParams.marketLabelDisplay ||
      '',
    market_slug: presetParams.market_slug || presetParams.marketSlug || '',
  }
}

export const applyPmIdentifierPreset = ({
  presetParams,
  formRef,
  selectedOptionRef,
  parsedTitleRef,
  parsedOptionsRef,
}) => {
  if (!presetParams || typeof presetParams !== 'object' || !formRef?.value) return
  const eventIdentifier = String(
    presetParams.eventIdentifier ||
      presetParams.event_identifier ||
      presetParams.originalEventIdentifier ||
      presetParams.original_event_identifier ||
      presetParams.selectedTokenId ||
      presetParams.selected_token_id ||
      presetParams.token_id ||
      '',
  ).trim()
  const selectedOption = buildPmSelectedOptionFromPreset(presetParams)
  const providerId = resolvePredictionMarketProviderIdFromSource(presetParams)
  const outcomeSide = String(
    presetParams.outcomeSide ||
      presetParams.outcome_side ||
      selectedOption?.outcome_label_raw ||
      selectedOption?.outcome_label_display ||
      '',
  )
    .trim()
    .toUpperCase()

  if (eventIdentifier) formRef.value.eventIdentifier = eventIdentifier
  if (eventIdentifier) {
    const submitPayload = normalizePmIdentifierSubmitPayload(eventIdentifier)
    formRef.value.identifierMode = submitPayload.identifierMode || formRef.value.identifierMode || 'URL'
  }
  formRef.value.providerId = providerId
  formRef.value.provider_id = providerId
  if (outcomeSide) formRef.value.outcomeSide = outcomeSide === 'NO' ? 'NO' : 'YES'
  if (selectedOptionRef && selectedOption) selectedOptionRef.value = selectedOption
  if (parsedTitleRef) {
    parsedTitleRef.value = String(
      presetParams.market_question ||
        presetParams.marketQuestion ||
        presetParams.event_title ||
        presetParams.eventTitle ||
        presetParams.title ||
        presetParams.market_label_display ||
        presetParams.marketLabelDisplay ||
        '',
    ).trim()
  }
  if (parsedOptionsRef && selectedOption) parsedOptionsRef.value = [selectedOption]
}

export const usePredictionMarketIdentifierState = () => {
  const parsedTitle = ref('')
  const parsedOptions = ref([])
  const selectedOption = ref(null)
  const pickerResetKey = ref(0)
  const lastUrlOutcomeSide = ref('YES')

  const executionTokenId = computed(() =>
    resolvePmSubmittedTokenId({ selectedOption: selectedOption.value }),
  )
  const outcomeLabels = computed(() => {
    const fallback = { left: 'YES', right: 'NO' }
    const selected = selectedOption.value
    const parsed = parsedOptions.value
    if (!selected && parsed.length === 2) {
      const ordered = [...parsed].sort(
        (a, b) => Number(a?.outcome_index || 0) - Number(b?.outcome_index || 0),
      )
      return {
        left: String(ordered[0]?.outcome_label_display || 'YES').trim() || 'YES',
        right: String(ordered[1]?.outcome_label_display || 'NO').trim() || 'NO',
      }
    }
    if (!selected) return fallback

    const groupKey = String(
      selected.market_slug || selected.market_question || selected.market_label_display || '',
    )
      .trim()
      .toLowerCase()
    const groupItems = parsed.filter(
      (item) =>
        String(item?.market_slug || item?.market_question || item?.market_label_display || '')
          .trim()
          .toLowerCase() === groupKey,
    )
    if (groupItems.length >= 2) {
      const ordered = [...groupItems].sort(
        (a, b) => Number(a?.outcome_index || 0) - Number(b?.outcome_index || 0),
      )
      return {
        left: String(ordered[0]?.outcome_label_display || 'YES').trim() || 'YES',
        right: String(ordered[1]?.outcome_label_display || 'NO').trim() || 'NO',
      }
    }

    const selectedLabel =
      String(selected.outcome_label_display || selected.outcome_label_raw || 'YES').trim() || 'YES'
    return {
      left: Number(selected?.outcome_index ?? 0) === 0 ? selectedLabel : fallback.left,
      right: Number(selected?.outcome_index ?? 0) === 1 ? selectedLabel : fallback.right,
    }
  })

  const resetResolvedSelectionState = () => {
    parsedTitle.value = ''
    parsedOptions.value = []
    selectedOption.value = null
    pickerResetKey.value += 1
  }

  const resolveFormState = (formRef) => {
    const formState = formRef?.value ?? formRef
    return formState && typeof formState === 'object' ? formState : null
  }

  const handleIdentifierParsed = (payload, formRef) => {
    const formState = resolveFormState(formRef)
    if (!formState) return
    parsedTitle.value = String(payload?.title || '').trim()
    parsedOptions.value = Array.isArray(payload?.options) ? payload.options : []
    const identifierMode = String(payload?.identifierMode || '').trim().toUpperCase()
    formState.identifierMode = ['TOKEN_ID', 'RAW_ASSET_ID'].includes(identifierMode) ? identifierMode : 'URL'
    formState.providerId = normalizePredictionMarketProviderId(payload?.providerId || payload?.provider_id)
    formState.provider_id = formState.providerId
    formState.outcomeSide = ''
    selectedOption.value = null
  }

  const handleIdentifierSelected = (option, formRef) => {
    const formState = resolveFormState(formRef)
    if (!formState) return
    selectedOption.value = option || null
    if (!option) return
    const normalizedOutcome = Number(option?.outcome_index ?? 0) === 1 ? 'NO' : 'YES'
    const providerId = resolvePredictionMarketProviderIdFromSource(option)
    const submittedTokenId = resolvePmSubmittedTokenId({ providerId, selectedOption: option })
    formState.providerId = providerId
    formState.provider_id = formState.providerId
    formState.outcomeSide = normalizedOutcome
    formState.selectedTokenId = submittedTokenId
    formState.selected_token_id = submittedTokenId
    formState.token_id = submittedTokenId
    formState.rawAssetId = option.raw_asset_id || option.rawAssetId || ''
    formState.raw_asset_id = option.raw_asset_id || option.rawAssetId || ''
    formState.market_label_display = option.market_label_display || option.marketLabelDisplay || ''
    formState.marketLabelDisplay = option.marketLabelDisplay || option.market_label_display || ''
    formState.market_group_label = option.market_group_label || option.marketGroupLabel || ''
    formState.marketGroupLabel = option.marketGroupLabel || option.market_group_label || ''
    formState.market_option_label = option.market_option_label || option.marketOptionLabel || ''
    formState.marketOptionLabel = option.marketOptionLabel || option.market_option_label || ''
    formState.market_alias_label = option.market_alias_label || option.marketAliasLabel || ''
    formState.marketAliasLabel = option.marketAliasLabel || option.market_alias_label || ''
    formState.outcome_label_display = option.outcome_label_display || option.outcomeLabelDisplay || ''
    formState.outcomeLabelDisplay = option.outcomeLabelDisplay || option.outcome_label_display || ''
    formState.outcome_label_raw = option.outcome_label_raw || option.outcomeLabelRaw || normalizedOutcome
    formState.outcomeLabelRaw = option.outcomeLabelRaw || option.outcome_label_raw || normalizedOutcome
    formState.market_slug = option.market_slug || option.marketSlug || ''
    formState.marketSlug = option.marketSlug || option.market_slug || ''
    if (formState.identifierMode === 'URL') {
      lastUrlOutcomeSide.value = normalizedOutcome
    }
  }

  const handleIdentifierCleared = (formRef) => {
    const formState = resolveFormState(formRef)
    if (!formState) return
    parsedTitle.value = ''
    parsedOptions.value = []
    selectedOption.value = null
    formState.outcomeSide = ''
    formState.providerId = ''
    formState.provider_id = ''
    formState.selectedTokenId = ''
    formState.selected_token_id = ''
    formState.token_id = ''
    formState.rawAssetId = ''
    formState.raw_asset_id = ''
    formState.market_label_display = ''
    formState.marketLabelDisplay = ''
    formState.market_group_label = ''
    formState.marketGroupLabel = ''
    formState.market_option_label = ''
    formState.marketOptionLabel = ''
    formState.market_alias_label = ''
    formState.marketAliasLabel = ''
    formState.outcome_label_display = ''
    formState.outcomeLabelDisplay = ''
    formState.outcome_label_raw = ''
    formState.outcomeLabelRaw = ''
    formState.market_slug = ''
    formState.marketSlug = ''
  }

  return {
    parsedTitle,
    parsedOptions,
    selectedOption,
    pickerResetKey,
    lastUrlOutcomeSide,
    executionTokenId,
    outcomeLabels,
    resetResolvedSelectionState,
    handleIdentifierParsed,
    handleIdentifierSelected,
    handleIdentifierCleared,
  }
}

export const usePredictionMarketReferencePrice = ({
  selectedAccountRef,
  accountNameRef,
  tokenIdRef,
  priceType = 'LAST',
  priceTypeRef = null,
  scene,
  contextLabel,
}) => {
  const referencePriceText = ref('')
  const priceLoading = ref(false)
  let pollingTimer = null

  const stopPricePolling = () => {
    if (!pollingTimer) return
    clearInterval(pollingTimer)
    pollingTimer = null
  }

  const pollPrice = async () => {
    const tokenId = String(tokenIdRef.value || '').trim()
    if (!tokenId || !selectedAccountRef.value) return
    try {
      const res = await api.get('/pm/price', {
        params: {
          event_identifier: tokenId,
          account: accountNameRef.value,
          provider_id: String(selectedAccountRef.value || '').split('/')[0] || undefined,
          price_type: String(priceTypeRef?.value || priceType || 'LAST')
            .trim()
            .toUpperCase(),
          scene,
          context_label: contextLabel,
        },
        timeout: 2000,
      })
      const nextPrice = Number(res?.data?.price ?? res?.data?.reference_price ?? 0)
      if (Number.isFinite(nextPrice) && nextPrice > 0) {
        referencePriceText.value = String(nextPrice)
      }
    } catch (error) {
      console.error('[PM]', tGlobal('ui.frontend_log.prediction_market_price_refresh_failed', { context: contextLabel }), error)
    }
  }

  const startPricePolling = async () => {
    stopPricePolling()
    await pollPrice()
    pollingTimer = setInterval(pollPrice, LIVE_PRICE_POLL_INTERVAL_MS)
  }

  const refreshPrice = async (extraLoaders = []) => {
    if (!tokenIdRef.value || !selectedAccountRef.value) return
    priceLoading.value = true
    try {
      await Promise.all([startPricePolling(), ...extraLoaders])
    } finally {
      priceLoading.value = false
    }
  }

  return {
    referencePriceText,
    priceLoading,
    stopPricePolling,
    pollPrice,
    startPricePolling,
    refreshPrice,
  }
}

export const loadPmRuntimeSummary = async () => {
  const res = await api.get('/pm/positions/runtime', { timeout: 5000 })
  return res?.data
}

const refreshPayloadShares = (row) => {
  const shares = Number(row?.position_size ?? row?.long ?? row?.size ?? row?.shares ?? 0)
  return Number.isFinite(shares) ? shares : 0
}

export const refreshPmTokenPositionShares = async ({
  selectedAccount,
  tokenId,
  scene = POSITION_SCENE_KEYS.MANUAL_REFRESH,
} = {}) => {
  const normalizedSelectedAccount = String(selectedAccount || '').trim()
  const accountName = normalizedSelectedAccount.split('/')[1] || normalizedSelectedAccount
  const normalizedTokenId = String(tokenId || '').trim()
  if (!accountName || !normalizedTokenId) return null
  const res = await api.post('/pm/positions/refresh-token', null, {
    params: {
      account: accountName,
      token_id: normalizedTokenId,
      provider_id: String(normalizedSelectedAccount || '').split('/')[0] || undefined,
      scene,
    },
    timeout: 8000,
  })
  return res?.data || null
}

export const refreshPmRuntimeBucket = async (selectedAccount) => {
  const normalizedSelectedAccount = String(selectedAccount || '').trim()
  const accountName = normalizedSelectedAccount.split('/')[1] || ''
  await api.post('/positions/runtime/refresh', null, {
    params: {
      exchange: String(normalizedSelectedAccount || '').split('/')[0] || 'polymarket',
      account: accountName,
      market_type: 'PM',
    },
    timeout: 5000,
  })
}

export const buildPmOutcomeDisplay = (taskOrParams) => {
  const source = taskOrParams || {}
  return (
    String(source?.outcome_label_display || source?.outcome_label_raw || source?.outcomeSide || source?.outcome_side || '')
      .trim() || '--'
  )
}

export const resolvePmGuardReasonText = () =>
  tGlobal('ui.app.text.prediction_markets_switch_to_pm_account_first')

export const resolvePmCryptoGuardReasonText = () =>
  tGlobal('ui.app.text.prediction_markets_switch_to_crypto_account_first')

export const normalizePmIdentifierSubmitPayload = (value) => {
  const rawText = String(value || '').trim()
  const normalizedInput = normalizePredictionMarketMarketInput(rawText)
  const hyperliquidRawAssetId = normalizeHyperliquidRawAssetId(rawText)
  return {
    normalizedInput,
    identifierMode: hyperliquidRawAssetId
      ? 'RAW_ASSET_ID'
      : getPolymarketIdentifierMode(normalizedInput) || (normalizeHyperliquidLink(rawText) ? 'URL' : ''),
  }
}

export const buildPmIdentifierSubmitFields = ({
  form = {},
  selectedOption = null,
  tokenId = '',
  selectedAccount = '',
} = {}) => {
  const formState = form && typeof form === 'object' ? form : {}
  const option = selectedOption && typeof selectedOption === 'object' ? selectedOption : {}
  const originalEventIdentifier = String(formState.eventIdentifier || formState.event_identifier || '').trim()
  const submitIdentifier = normalizePmIdentifierSubmitPayload(originalEventIdentifier)
  const providerId = resolvePredictionMarketProviderIdFromSource({ ...formState, ...option }, selectedAccount)
  const normalizedTokenId = String(
    tokenId ||
      option.token_id ||
      option.selected_token_id ||
      formState.selectedTokenId ||
      formState.selected_token_id ||
      formState.token_id ||
      '',
  ).trim()
  const rawAssetId = String(
    option.raw_asset_id ||
      option.rawAssetId ||
      formState.raw_asset_id ||
      formState.rawAssetId ||
      (providerId === 'hyperliquid' ? normalizedTokenId : ''),
  ).trim()
  const submitTokenId = resolvePmSubmittedTokenId({
    providerId,
    selectedOption: option,
    form: { ...formState, rawAssetId, raw_asset_id: rawAssetId },
    tokenId: normalizedTokenId,
  })
  const submitEventIdentifier =
    providerId === 'hyperliquid' && submitTokenId
      ? submitTokenId
      : submitIdentifier.normalizedInput
  const identifierMode = String(
    providerId === 'hyperliquid' && submitTokenId
      ? 'RAW_ASSET_ID'
      : formState.identifierMode ||
          formState.identifier_mode ||
          submitIdentifier.identifierMode ||
          (rawAssetId ? 'RAW_ASSET_ID' : ''),
  )
    .trim()
    .toUpperCase()
  const outcomeSide = String(
    formState.outcomeSide ||
      formState.outcome_side ||
      option.outcome_label_raw ||
      option.outcomeLabelRaw ||
      '',
  )
    .trim()
    .toUpperCase()

  return {
    exchange: providerId,
    providerId,
    provider_id: providerId,
    eventIdentifier: submitEventIdentifier,
    event_identifier: submitEventIdentifier,
    originalEventIdentifier,
    original_event_identifier: originalEventIdentifier,
    selectedTokenId: submitTokenId,
    selected_token_id: submitTokenId,
    token_id: submitTokenId,
    rawAssetId: (rawAssetId || (providerId === 'hyperliquid' ? submitTokenId : '')) || undefined,
    raw_asset_id: (rawAssetId || (providerId === 'hyperliquid' ? submitTokenId : '')) || undefined,
    identifierMode,
    identifier_mode: identifierMode,
    outcomeSide,
    outcome_side: outcomeSide,
    market_label_display:
      option.market_label_display || formState.market_label_display || formState.marketLabelDisplay || '',
    marketLabelDisplay:
      option.marketLabelDisplay ||
      option.market_label_display ||
      formState.marketLabelDisplay ||
      formState.market_label_display ||
      '',
    market_group_label:
      option.market_group_label || formState.market_group_label || formState.marketGroupLabel || '',
    marketGroupLabel:
      option.marketGroupLabel ||
      option.market_group_label ||
      formState.marketGroupLabel ||
      formState.market_group_label ||
      '',
    market_option_label:
      option.market_option_label || formState.market_option_label || formState.marketOptionLabel || '',
    marketOptionLabel:
      option.marketOptionLabel ||
      option.market_option_label ||
      formState.marketOptionLabel ||
      formState.market_option_label ||
      '',
    market_alias_label:
      option.market_alias_label || formState.market_alias_label || formState.marketAliasLabel || '',
    marketAliasLabel:
      option.marketAliasLabel ||
      option.market_alias_label ||
      formState.marketAliasLabel ||
      formState.market_alias_label ||
      '',
    outcome_label_display:
      option.outcome_label_display || formState.outcome_label_display || formState.outcomeLabelDisplay || '',
    outcomeLabelDisplay:
      option.outcomeLabelDisplay ||
      option.outcome_label_display ||
      formState.outcomeLabelDisplay ||
      formState.outcome_label_display ||
      '',
    outcome_label_raw: option.outcome_label_raw || formState.outcome_label_raw || formState.outcomeLabelRaw || outcomeSide,
    outcomeLabelRaw:
      option.outcomeLabelRaw || option.outcome_label_raw || formState.outcomeLabelRaw || formState.outcome_label_raw || outcomeSide,
    market_slug: option.market_slug || formState.market_slug || formState.marketSlug || '',
    marketSlug: option.marketSlug || option.market_slug || formState.marketSlug || formState.market_slug || '',
  }
}
