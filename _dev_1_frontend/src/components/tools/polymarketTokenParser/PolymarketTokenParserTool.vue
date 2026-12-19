<script setup>
import { computed, onBeforeUnmount, onDeactivated, ref, watch } from 'vue'
import { onPageRefreshMounted as onMounted } from '@/composables/app/usePageRefresh'
import { useI18n } from 'vue-i18n'
import api from '@/services/api/client'
import { useToast } from '@/composables/shared/useToast'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import { getExchangeLogoMaskStyle } from '@/components/shared/exchangeLogoMasks'
import {
  getPolymarketIdentifierMode,
  normalizePolymarketMarketInput,
} from '@/components/predictionMarkets/polymarketLinkUtils'
import {
  PM_TOKEN_PARSER_MODE_STORAGE_KEY,
  PM_TOKEN_PARSER_HL_INPUT_STORAGE_KEY,
  PM_TOKEN_PARSER_INPUT_STORAGE_KEY,
  persistStoredToolInputValue,
  readStoredToolInputValue,
} from '@/components/tools/polymarketToolStorage'
import { usePolymarketTokenParserTask } from '@/components/tools/polymarketTokenParser/usePolymarketTokenParserTask'

const { t } = useI18n()
const { addToast } = useToast()

const normalizeParserMode = (value) => (value === 'hyperliquid' ? 'hyperliquid' : 'polymarket')
const getParserInputStorageKey = (mode) =>
  normalizeParserMode(mode) === 'hyperliquid'
    ? PM_TOKEN_PARSER_HL_INPUT_STORAGE_KEY
    : PM_TOKEN_PARSER_INPUT_STORAGE_KEY
const initialParserMode = normalizeParserMode(readStoredToolInputValue(PM_TOKEN_PARSER_MODE_STORAGE_KEY))
const parserMode = ref(initialParserMode)
const inputValue = ref(readStoredToolInputValue(getParserInputStorageKey(initialParserMode)))
const {
  isLoading,
  parsedEventTitle,
  parsedRows,
  parsedInputTokenId,
  clearPolymarketParseResult,
  startPolymarketTokenParse,
} = usePolymarketTokenParserTask()
const providerDropdownOpen = ref(false)
const accountItems = ref([])
const accountsLoaded = ref(false)
const accountsError = ref('')
const isHlMetaLoading = ref(false)
const hlMetaError = ref('')
const hlMetaEnvironment = ref('')
const hlOutcomeRows = ref([])
const hlHasParsedInput = ref(false)
const hlParsedRows = ref([])
const hlParsedInputRawAssetId = ref('')
const hlHighlightedRawAssetIds = ref([])
const hlParseError = ref('')
const hlHoveredPath = ref([])
let providerDropdownCloseTimer = 0
let hlMetaRequestSeq = 0

const RAW_OUTCOME_ASSET_OFFSET = 100000000
const HL_SELECTOR_KIND_BY_TOKEN = {
  below: 'below',
  under: 'below',
  less: 'below',
  lower: 'below',
  above: 'above',
  over: 'above',
  greater: 'above',
  higher: 'above',
  exactly: 'exactly',
  exact: 'exactly',
  equal: 'exactly',
  equals: 'exactly',
  at: 'exactly',
  between: 'between',
  range: 'between',
}
const HL_MAINNET_HOSTS = new Set(['app.hyperliquid.xyz'])
const HL_TESTNET_HOSTS = new Set(['app.hyperliquid-testnet.xyz'])
const HL_MONTH_TO_NUMBER = {
  jan: '01',
  january: '01',
  feb: '02',
  february: '02',
  mar: '03',
  march: '03',
  apr: '04',
  april: '04',
  may: '05',
  jun: '06',
  june: '06',
  jul: '07',
  july: '07',
  aug: '08',
  august: '08',
  sep: '09',
  sept: '09',
  september: '09',
  oct: '10',
  october: '10',
  nov: '11',
  november: '11',
  dec: '12',
  december: '12',
}
const HL_NUMBER_TO_MONTH = {
  '01': 'jan',
  '02': 'feb',
  '03': 'mar',
  '04': 'apr',
  '05': 'may',
  '06': 'jun',
  '07': 'jul',
  '08': 'aug',
  '09': 'sep',
  '10': 'oct',
  '11': 'nov',
  '12': 'dec',
}
const isPolymarketMode = computed(() => parserMode.value === 'polymarket')
const isHyperliquidMode = computed(() => parserMode.value === 'hyperliquid')
const normalizedInputValue = computed(() =>
  isPolymarketMode.value ? normalizePolymarketMarketInput(inputValue.value) : '',
)
const providerOptions = computed(() => [
  { id: 'polymarket', label: t('ui.app.text.utility_tool_pm_token_parser_mode_polymarket') },
  { id: 'hyperliquid', label: t('ui.app.text.utility_tool_pm_token_parser_mode_hyperliquid') },
])
const selectedProviderOption = computed(
  () => providerOptions.value.find((option) => option.id === parserMode.value) || providerOptions.value[0],
)
const selectedProviderLogoStyle = computed(() =>
  getExchangeLogoMaskStyle(selectedProviderOption.value.id, '--pm-token-parser-provider-logo'),
)
const getProviderLogoStyle = (providerId) =>
  getExchangeLogoMaskStyle(providerId, '--pm-token-parser-provider-logo')
const inputPlaceholderKey = computed(() =>
  isHyperliquidMode.value
    ? 'ui.app.text.utility_tool_pm_token_parser_input_placeholder_hl'
    : 'ui.app.text.utility_tool_pm_token_parser_input_placeholder',
)

const normalizeText = (value) => String(value ?? '').trim()
const splitDisplayWords = (value) => normalizeText(value).split(/\s+/).filter(Boolean)
const safeDecode = (value) => {
  try {
    return decodeURIComponent(String(value ?? ''))
  } catch {
    return String(value ?? '')
  }
}
const slugifyText = (value) =>
  safeDecode(value)
    .trim()
    .toLowerCase()
    .replace(/&/g, ' and ')
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/-+/g, '-')
    .replace(/^-|-$/g, '')
const slugTokens = (value) => slugifyText(value).split('-').filter(Boolean)
const normalizeArray = (value) => (Array.isArray(value) ? value : [])
const uniqueTokens = (values) => Array.from(new Set(values.flatMap((value) => slugTokens(value))))
const normalizeHlSelectorKind = (value) => HL_SELECTOR_KIND_BY_TOKEN[slugifyText(value)] || ''
const stringSimilarity = (leftValue, rightValue) => {
  const left = String(leftValue || '')
  const right = String(rightValue || '')
  if (!left && !right) return 1
  if (!left || !right) return 0
  const previous = Array.from({ length: right.length + 1 }, (_, index) => index)
  const current = Array.from({ length: right.length + 1 }, () => 0)
  for (let leftIndex = 1; leftIndex <= left.length; leftIndex += 1) {
    current[0] = leftIndex
    for (let rightIndex = 1; rightIndex <= right.length; rightIndex += 1) {
      const substitutionCost = left[leftIndex - 1] === right[rightIndex - 1] ? 0 : 1
      current[rightIndex] = Math.min(
        previous[rightIndex] + 1,
        current[rightIndex - 1] + 1,
        previous[rightIndex - 1] + substitutionCost,
      )
    }
    for (let rightIndex = 0; rightIndex <= right.length; rightIndex += 1) {
      previous[rightIndex] = current[rightIndex]
    }
  }
  const distance = previous[right.length]
  return Math.max(0, 1 - distance / Math.max(left.length, right.length))
}
const normalizeOutcomeSide = (row) => {
  const outcomeText = normalizeText(row?.outcome_label_raw || row?.outcome_label_display).toUpperCase()
  if (outcomeText === 'YES' || outcomeText === 'Y') return 'yes'
  if (outcomeText === 'NO' || outcomeText === 'N') return 'no'
  if (Number.isInteger(Number(row?.side_index))) return Number(row?.side_index) === 1 ? 'no' : 'yes'
  return Number(row?.outcome_index ?? 0) === 1 ? 'no' : 'yes'
}
const normalizeRowMarketKey = (row) => {
  const marketSlug = normalizeText(row?.market_slug)
  if (marketSlug) return `slug:${marketSlug}`
  const marketQuestion = normalizeText(row?.market_question)
  if (marketQuestion) return `question:${marketQuestion}`
  return `index:${normalizeText(row?.market_index)}`
}

const parsedRowsWithMeta = computed(() =>
  parsedRows.value.map((row) => {
    const tokenId = normalizeText(row?.token_id)
    const outcomeSide = normalizeOutcomeSide(row)
    return {
      ...row,
      _token_parser_key: [
        normalizeText(row?.market_slug),
        normalizeText(row?.outcome_index),
        tokenId,
      ].join('-'),
      _outcome_side: outcomeSide,
      _result_id: tokenId,
    }
  }),
)
const hasRows = computed(() => parsedRowsWithMeta.value.length > 0)
const isDemoAccount = (account) => {
  const idText = normalizeText(account?.id).toLowerCase()
  const nameText = normalizeText(account?.name).toLowerCase()
  return Boolean(
    account?.local_account_is_demo ||
      idText.includes('test') ||
      idText.includes('demo') ||
      nameText.includes('模拟') ||
      nameText.includes('test') ||
      nameText.includes('demo'),
  )
}
const polymarketAccounts = computed(() =>
  accountItems.value.filter((account) => normalizeText(account?.id).startsWith('polymarket/')),
)
const hyperliquidAccounts = computed(() =>
  accountItems.value.filter((account) => normalizeText(account?.id).startsWith('hyperliquid/')),
)
const hasPolymarketAccount = computed(() => polymarketAccounts.value.length > 0)
const hasHyperliquidMainnetAccount = computed(() =>
  hyperliquidAccounts.value.some((account) => !isDemoAccount(account)),
)
const hasHyperliquidTestnetAccount = computed(() =>
  hyperliquidAccounts.value.some((account) => isDemoAccount(account)),
)
const selectedHyperliquidEnvironment = computed(() => {
  if (hasHyperliquidMainnetAccount.value) return 'mainnet'
  if (hasHyperliquidTestnetAccount.value) return 'testnet'
  return ''
})
const hasHyperliquidAccount = computed(() => Boolean(selectedHyperliquidEnvironment.value))
const tokenReverseOptions = computed(() => {
  const inputTokenId = normalizeText(parsedInputTokenId.value)
  if (!inputTokenId) return []
  const sourceRow = parsedRowsWithMeta.value.find((row) => normalizeText(row?.token_id) === inputTokenId)
  if (!sourceRow) return []
  const marketKey = normalizeRowMarketKey(sourceRow)
  const marketRows = parsedRowsWithMeta.value.filter((row) => normalizeRowMarketKey(row) === marketKey)
  return ['yes', 'no']
    .map((outcomeSide) => {
      const row = marketRows.find((item) => item._outcome_side === outcomeSide) || null
      if (!row) return null
      const isInputToken = normalizeText(row.token_id) === inputTokenId
      return {
        key: outcomeSide,
        outcomeSide,
        outcomeText: normalizeText(row.outcome_label_display) || outcomeSide,
        labelKey: isInputToken
          ? 'ui.app.text.utility_tool_pm_token_parser_current_token_label'
          : 'ui.app.text.utility_tool_pm_token_parser_opposite_token_label',
        tokenId: normalizeText(row.token_id),
      }
    })
    .filter(Boolean)
})
const buildHyperliquidMarketTitle = (rows) => {
  const sourceRow = normalizeArray(rows)[0]
  if (!sourceRow) return ''
  const labelParts = [
    normalizeText(sourceRow.market_group_label),
    normalizeText(sourceRow.market_option_label),
  ]
    .filter(Boolean)
    .filter((item, index, items) => items.indexOf(item) === index)
  return labelParts.join(' ') || normalizeText(sourceRow.market_label_display)
}
const hlRawAssetReverseOptions = computed(() => {
  const inputRawAssetId = normalizeText(hlParsedInputRawAssetId.value)
  if (!inputRawAssetId || hlParsedRows.value.length <= 0) return []
  const sourceRow = hlParsedRows.value.find((row) => normalizeText(row.raw_asset_id) === inputRawAssetId)
  if (!sourceRow) return []
  return hlParsedRows.value.map((row) => {
    const rawAssetId = normalizeText(row.raw_asset_id)
    const isInputRawAsset = rawAssetId === inputRawAssetId
    return {
      key: rawAssetId,
      outcomeSide: row._outcome_side,
      outcomeText: normalizeText(row.outcome_label_display) || row._outcome_side,
      labelKey: isInputRawAsset
        ? 'ui.app.text.utility_tool_pm_token_parser_current_raw_asset_label'
        : 'ui.app.text.utility_tool_pm_token_parser_opposite_raw_asset_label',
      rawAssetId,
    }
  })
})
const shouldShowHyperliquidRawAssetReverse = computed(() =>
  Boolean(isHyperliquidMode.value && hlRawAssetReverseOptions.value.length > 0),
)
const hlRawAssetReverseTitle = computed(() =>
  shouldShowHyperliquidRawAssetReverse.value ? buildHyperliquidMarketTitle(hlParsedRows.value) : '',
)
const modeStatusLine = computed(() => {
  if (accountsError.value) return { text: accountsError.value, type: 'danger' }
  if (isPolymarketMode.value && accountsLoaded.value && !hasPolymarketAccount.value) {
    return {
      text: t('ui.app.text.utility_tool_pm_token_parser_poly_account_missing'),
      type: 'danger',
    }
  }
  if (isHyperliquidMode.value && accountsLoaded.value && !hasHyperliquidAccount.value) {
    return {
      text: t('ui.app.text.utility_tool_pm_token_parser_hl_account_missing'),
      type: 'danger',
    }
  }
  if (isHyperliquidMode.value && isHlMetaLoading.value) {
    return {
      text: t('ui.app.text.utility_tool_pm_token_parser_hl_meta_loading'),
      type: '',
    }
  }
  if (isHyperliquidMode.value && hlMetaError.value) return { text: hlMetaError.value, type: 'danger' }
  if (isHyperliquidMode.value && hlParseError.value) return { text: hlParseError.value, type: 'danger' }
  if (isHyperliquidMode.value && hlRawAssetReverseTitle.value) return { text: hlRawAssetReverseTitle.value, type: '' }
  if (isPolymarketMode.value && parsedEventTitle.value) return { text: parsedEventTitle.value, type: '' }
  return { text: '', type: '' }
})
const shouldShowModeStatusLine = computed(() => Boolean(modeStatusLine.value.text))
const shouldShowTokenReverse = computed(() => Boolean(isPolymarketMode.value && tokenReverseOptions.value.length > 0))
const shouldShowParsedTable = computed(() =>
  Boolean(isPolymarketMode.value && hasRows.value && !shouldShowTokenReverse.value),
)
const shouldShowHyperliquidTable = computed(() =>
  Boolean(
    isHyperliquidMode.value &&
      hlTableRows.value.length > 0 &&
      !shouldShowHyperliquidRawAssetReverse.value &&
      !isHlMetaLoading.value &&
      !hlMetaError.value,
  ),
)
const hlTableRows = computed(() => (hlHasParsedInput.value ? hlParsedRows.value : hlOutcomeRows.value))
const isFallbackOption = (option) => normalizeText(option?.optionLabel).toLowerCase().includes('fallback')
const hlGroupedMarketRows = computed(() => {
  const markets = []
  const marketMap = new Map()
  hlTableRows.value.forEach((row) => {
    const groupLabel = normalizeText(row?.market_group_label || row?.market_label_display) || '--'
    const optionLabel = normalizeText(row?.market_option_label)
    const marketKey = groupLabel
    let market = marketMap.get(marketKey)
    if (!market) {
      market = {
        key: marketKey,
        groupLabel,
        rowSpan: 0,
        hasOptionLevels: false,
        options: [],
        optionMap: new Map(),
      }
      markets.push(market)
      marketMap.set(marketKey, market)
    }
    const optionKey = optionLabel || '__single__'
    let option = market.optionMap.get(optionKey)
    if (!option) {
      option = {
        key: `${marketKey}-${optionKey}`,
        optionLabel,
        rows: [],
      }
      market.options.push(option)
      market.optionMap.set(optionKey, option)
    }
    option.rows.push(row)
    market.rowSpan += 1
    if (optionLabel) market.hasOptionLevels = true
  })
  return markets.map((market) => ({
    ...market,
    options: market.options
      .map((option) => ({
        ...option,
        rowSpan: option.rows.length,
      }))
      .sort((left, right) => Number(isFallbackOption(left)) - Number(isFallbackOption(right))),
    optionMap: undefined,
  }))
})
const shouldShowEmpty = computed(() =>
  Boolean(
    isPolymarketMode.value &&
      !shouldShowModeStatusLine.value &&
      !shouldShowTokenReverse.value &&
      !shouldShowParsedTable.value,
  ),
)

const parseDescriptionFields = (description) => {
  const fields = {}
  String(description || '')
    .split('|')
    .forEach((part) => {
      const normalizedPart = String(part || '').trim().replace(/^metadata=/, '')
      const [rawKey, ...valueParts] = normalizedPart.split(':')
      const key = normalizeText(rawKey)
      if (!key || valueParts.length <= 0) return
      fields[key] = normalizeText(valueParts.join(':'))
    })
  return fields
}
const normalizeNumberText = (value) =>
  normalizeText(value)
    .replace(/,/g, '')
    .replace(/\.0+$/, '')
    .replace(/(\.\d*?)0+$/, '$1')
    .replace(/\.$/, '')
const buildHlNumberVariants = (value) => {
  const normalized = normalizeNumberText(value)
  if (!normalized) return []
  const variants = [normalized]
  if (normalized.includes('.')) {
    variants.push(normalized.replace('.', ''))
  }
  return Array.from(new Set(variants))
}
const buildHlSelectorValueVariants = (values) =>
  normalizeArray(values).map((value) => buildHlNumberVariants(value))
const extractHlSelectorFromLabel = (label) => {
  const match = normalizeText(label).match(/\b([a-z]+)\s+(\d+(?:\.\d+)?)/i)
  if (!match) return null
  const [, rawKind, rawValue] = match
  const kind = normalizeHlSelectorKind(rawKind)
  if (!kind || kind === 'between') return null
  return {
    kind,
    values: [normalizeNumberText(rawValue)],
  }
}
const parseNumberList = (value) =>
  normalizeText(value)
    .split(',')
    .map((item) => normalizeNumberText(item))
    .filter(Boolean)
const buildHlClassLabel = (className) => {
  if (className === 'priceBucket') return t('ui.app.text.utility_tool_pm_token_parser_hl_class_price_bucket')
  if (className === 'priceBinary') return t('ui.app.text.utility_tool_pm_token_parser_hl_class_price_binary')
  return normalizeText(className)
}
const buildHlQuestionTitle = (fields, question) =>
  [
    normalizeText(fields.underlying).toUpperCase(),
    buildHlClassLabel(fields.class),
    normalizeText(fields.expiry),
  ]
    .filter(Boolean)
    .join(' ') || normalizeText(question?.name)
const buildHlOutcomeSelector = (fields, outcomePosition, outcome) => {
  if (outcomePosition < 0) {
    return {
      kind: 'fallback',
      values: [slugifyText(outcome?.name)].filter(Boolean),
      label: normalizeText(outcome?.name),
    }
  }
  const thresholds = parseNumberList(fields.priceThresholds)
  if (fields.class === 'priceBucket' && thresholds.length > 0) {
    if (outcomePosition <= 0) {
      return {
        kind: 'below',
        values: [thresholds[0]],
        label: t('ui.app.text.utility_tool_pm_token_parser_hl_bucket_below', { p0: thresholds[0] }),
      }
    }
    if (outcomePosition >= thresholds.length) {
      return {
        kind: 'above',
        values: [thresholds[thresholds.length - 1]],
        label: t('ui.app.text.utility_tool_pm_token_parser_hl_bucket_above', {
          p0: thresholds[thresholds.length - 1],
        }),
      }
    }
    return {
      kind: 'between',
      values: [thresholds[outcomePosition - 1], thresholds[outcomePosition]],
      label: t('ui.app.text.utility_tool_pm_token_parser_hl_bucket_between', {
        p0: thresholds[outcomePosition - 1],
        p1: thresholds[outcomePosition],
      }),
    }
  }
  const targetPrice = normalizeNumberText(fields.targetPrice)
  if (fields.class === 'priceBinary' && targetPrice) {
    return {
      kind: 'target',
      values: [targetPrice],
      label: t('ui.app.text.utility_tool_pm_token_parser_hl_target_price', { p0: targetPrice }),
    }
  }
  const outcomeName = normalizeText(outcome?.name)
  const labelSelector = extractHlSelectorFromLabel(outcomeName)
  if (labelSelector) {
    return {
      ...labelSelector,
      label: outcomeName,
    }
  }
  return {
    kind: fields.class ? 'named' : '',
    values: [slugifyText(outcomeName)].filter(Boolean),
    label: outcomeName,
  }
}
const buildHlClassSlugAlias = (className) => {
  if (className === 'priceBucket') return 'price range'
  if (className === 'priceBinary') return 'price binary'
  return normalizeText(className)
}
const buildHlExpirySlugParts = (expiry) => {
  const expiryText = normalizeText(expiry)
  const match = expiryText.match(/^(\d{4})(\d{2})(\d{2})-(\d{4})$/)
  if (!match) return slugTokens(expiryText)
  const [, , month, day, hhmm] = match
  return [`${month}${day}-${hhmm}`, HL_NUMBER_TO_MONTH[month] || month, String(Number.parseInt(day, 10)), hhmm]
}
const appendHyperliquidOutcomeRows = ({
  rows,
  environment,
  fields,
  questionTitle,
  selector,
  outcome,
}) => {
  const outcomeId = Number.parseInt(outcome?.outcome, 10)
  if (!Number.isFinite(outcomeId)) return
  const className = normalizeText(fields?.class)
  const underlying = normalizeText(fields?.underlying).toUpperCase()
  const expiry = normalizeText(fields?.expiry)
  const normalizedQuestionTitle = normalizeText(questionTitle)
  const outcomeSegment = normalizeText(selector?.label)
  const normalizedOutcomeSegment = normalizeText(outcomeSegment)
  const fallbackOutcomeName = normalizeText(outcome?.name)
  const labelParts = [questionTitle, outcomeSegment]
    .map((item) => normalizeText(item))
    .filter(Boolean)
    .filter((item, index, items) => items.indexOf(item) === index)
  const marketLabel = labelParts.join(' ') || fallbackOutcomeName
  const marketGroupLabel = normalizedQuestionTitle || normalizedOutcomeSegment || fallbackOutcomeName
  const marketOptionLabel =
    normalizedQuestionTitle && normalizedOutcomeSegment && normalizedQuestionTitle !== normalizedOutcomeSegment
      ? normalizedOutcomeSegment
      : ''
  const sideSpecs = Array.isArray(outcome?.sideSpecs) ? outcome.sideSpecs : []
  sideSpecs.forEach((sideSpec, sideIndex) => {
    const sideName = normalizeText(sideSpec?.name)
    if (!sideName) return
    const encoding = outcomeId * 10 + sideIndex
    const searchSlug = slugifyText([
      normalizedQuestionTitle,
      underlying,
      buildHlClassSlugAlias(className),
      ...buildHlExpirySlugParts(expiry),
      outcomeSegment,
      fallbackOutcomeName,
      sideName,
    ].join(' '))
    rows.push({
      _hl_key: `${environment}-${encoding}`,
      _hl_unit_key: `${environment}-${outcomeId}`,
      market_label_display: marketLabel,
      market_group_label: marketGroupLabel,
      market_option_label: marketOptionLabel,
      class_name: className,
      underlying,
      expiry,
      selector_kind: normalizeText(selector?.kind),
      selector_values: normalizeArray(selector?.values).map((item) => normalizeNumberText(item) || slugifyText(item)),
      selector_value_variants: buildHlSelectorValueVariants(selector?.values),
      side_slug: slugifyText(sideName),
      search_slug: searchSlug,
      search_tokens: uniqueTokens([searchSlug]),
      outcome_label_display: sideName,
      outcome_label_raw: sideName,
      outcome_id: outcomeId,
      side_index: sideIndex,
      _outcome_side: normalizeOutcomeSide({ outcome_label_raw: sideName, side_index: sideIndex }),
      raw_asset_id: String(RAW_OUTCOME_ASSET_OFFSET + encoding),
    })
  })
}
const buildHyperliquidOutcomeRows = (payload, environment) => {
  const outcomeMeta = payload?.outcome_meta || payload || {}
  const rawOutcomes = Array.isArray(outcomeMeta.outcomes) ? outcomeMeta.outcomes : []
  const outcomesById = new Map()
  rawOutcomes.forEach((outcome) => {
    const outcomeId = Number.parseInt(outcome?.outcome, 10)
    if (Number.isFinite(outcomeId)) outcomesById.set(outcomeId, outcome)
  })

  const rows = []
  const groupedOutcomeIds = new Set()
  ;(Array.isArray(outcomeMeta.questions) ? outcomeMeta.questions : []).forEach((question) => {
    const fields = parseDescriptionFields(question?.description)
    const questionTitle = buildHlQuestionTitle(fields, question)
    const questionOutcomes = []
    const fallbackOutcomeId = Number.parseInt(question?.fallbackOutcome, 10)
    if (Number.isFinite(fallbackOutcomeId)) {
      questionOutcomes.push({ outcomeId: fallbackOutcomeId, outcomePosition: -1 })
    }
    ;(Array.isArray(question?.namedOutcomes) ? question.namedOutcomes : []).forEach(
      (rawOutcomeId, outcomePosition) => {
        const outcomeId = Number.parseInt(rawOutcomeId, 10)
        if (Number.isFinite(outcomeId)) questionOutcomes.push({ outcomeId, outcomePosition })
      },
    )
    questionOutcomes.forEach(({ outcomeId, outcomePosition }) => {
      const outcome = outcomesById.get(outcomeId)
      if (!outcome || !Number.isFinite(outcomeId)) return
      const selector = buildHlOutcomeSelector(fields, outcomePosition, outcome)
      groupedOutcomeIds.add(outcomeId)
      appendHyperliquidOutcomeRows({
        rows,
        environment,
        fields,
        questionTitle,
        selector,
        outcome,
      })
    })
  })
  rawOutcomes.forEach((outcome) => {
    const outcomeId = Number.parseInt(outcome?.outcome, 10)
    if (!Number.isFinite(outcomeId) || groupedOutcomeIds.has(outcomeId)) return
    const fields = parseDescriptionFields(outcome?.description)
    const hasStructuredTitle = Boolean(fields.class || fields.underlying || fields.expiry)
    const questionTitle = hasStructuredTitle ? buildHlQuestionTitle(fields, outcome) : ''
    const selector = buildHlOutcomeSelector(fields, 0, outcome)
    appendHyperliquidOutcomeRows({
      rows,
      environment,
      fields,
      questionTitle,
      selector,
      outcome,
    })
  })
  return rows
}

const resetHyperliquidParseState = () => {
  hlHasParsedInput.value = false
  hlParsedRows.value = []
  hlParsedInputRawAssetId.value = ''
  hlHighlightedRawAssetIds.value = []
  hlParseError.value = ''
  clearHlHoveredPath()
}

const clearHyperliquidOutcomeMetaState = () => {
  hlMetaRequestSeq += 1
  isHlMetaLoading.value = false
  hlMetaError.value = ''
  hlMetaEnvironment.value = ''
  hlOutcomeRows.value = []
  resetHyperliquidParseState()
}

const parseHyperliquidIdentifierInput = (rawValue) => {
  const identifier = normalizeText(rawValue)
  if (!identifier) return { slug: '', rawAssetId: '', environment: '' }
  if (/^\d+$/.test(identifier)) return { slug: '', rawAssetId: identifier, environment: '' }
  if (/^https?:\/\//i.test(identifier)) {
    try {
      const parsedUrl = new URL(identifier)
      const host = parsedUrl.hostname.toLowerCase()
      const environment = HL_TESTNET_HOSTS.has(host) ? 'testnet' : HL_MAINNET_HOSTS.has(host) ? 'mainnet' : ''
      const pathParts = parsedUrl.pathname
        .split('/')
        .map((part) => safeDecode(part).trim())
        .filter(Boolean)
      const slug = pathParts[0]?.toLowerCase() === 'trade' ? slugifyText(pathParts.at(-1)) : ''
      return { slug, rawAssetId: '', environment }
    } catch {
      return { slug: slugifyText(identifier), rawAssetId: '', environment: '' }
    }
  }
  return { slug: slugifyText(identifier), rawAssetId: '', environment: '' }
}

const extractHlExpirySuffix = (tokens) => {
  for (let index = 0; index < tokens.length; index += 1) {
    const month = HL_MONTH_TO_NUMBER[tokens[index]]
    if (!month || index + 2 >= tokens.length) continue
    const day = tokens[index + 1]
    const hhmm = tokens[index + 2]
    if (!/^\d{1,2}$/.test(day) || !/^\d{4}$/.test(hhmm)) continue
    return `${month}${String(Number.parseInt(day, 10)).padStart(2, '0')}-${hhmm}`
  }
  for (let index = 0; index < tokens.length; index += 1) {
    if (/^\d{8}$/.test(tokens[index]) && index + 1 < tokens.length && /^\d{4}$/.test(tokens[index + 1])) {
      return `${tokens[index].slice(-4)}-${tokens[index + 1]}`
    }
  }
  return ''
}

const extractHlNumericSelectorValue = (tokens, index) => {
  const nextValue = tokens[index + 1] || ''
  const decimalValue = tokens[index + 2] || ''
  if (!/^\d+$/.test(nextValue)) return ''
  if (/^\d+$/.test(decimalValue) && nextValue.length <= 2 && decimalValue.length <= 3) {
    return normalizeNumberText(`${nextValue}.${decimalValue}`)
  }
  return normalizeNumberText(nextValue)
}

const extractHlSelector = (tokens) => {
  for (let index = 0; index < tokens.length; index += 1) {
    const token = tokens[index]
    const selectorKind = normalizeHlSelectorKind(token)
    const selectorValue = extractHlNumericSelectorValue(tokens, index)
    if (['below', 'above', 'exactly'].includes(selectorKind) && selectorValue) {
      return { kind: selectorKind, values: [selectorValue] }
    }
    if (selectorKind === 'between') {
      const followingNumbers = tokens
        .slice(index + 1, index + 4)
        .filter((item) => /^\d+(?:\.\d+)?$/.test(item))
        .map((item) => normalizeNumberText(item))
      if (followingNumbers.length >= 2) return { kind: 'between', values: followingNumbers.slice(0, 2) }
    }
  }
  return { kind: '', values: [] }
}

const slugContainsSideTokens = (tokens, sideSlug) => {
  const sideTokens = slugTokens(sideSlug)
  if (tokens.length <= 0 || sideTokens.length <= 0 || sideTokens.length > tokens.length) return false
  return tokens.some((_, startIndex) =>
    sideTokens.every((sideToken, sideIndex) => tokens[startIndex + sideIndex] === sideToken),
  )
}

const extractHlSideSlugs = (tokens, candidates) => {
  const matchedSideSlugs = Array.from(new Set(candidates.map((row) => row.side_slug).filter(Boolean)))
    .map((sideSlug) => ({
      sideSlug,
      tokenCount: slugTokens(sideSlug).length,
    }))
    .filter((item) => item.tokenCount > 0 && slugContainsSideTokens(tokens, item.sideSlug))
  if (matchedSideSlugs.length <= 0) return []
  const maxTokenCount = Math.max(...matchedSideSlugs.map((item) => item.tokenCount))
  return matchedSideSlugs
    .filter((item) => item.tokenCount === maxTokenCount)
    .map((item) => item.sideSlug)
}

const extractHlQueryFeatures = (slug, candidates) => {
  const tokens = slugTokens(slug)
  const tokenSet = new Set(tokens)
  const selector = extractHlSelector(tokens)
  let className = ''
  if (tokenSet.has('price') && tokenSet.has('range')) {
    className = 'priceBucket'
  } else if (tokenSet.has('price') && tokenSet.has('binary')) {
    className = 'priceBinary'
  }
  const underlying = Array.from(new Set(candidates.map((row) => row.underlying).filter(Boolean)))
    .sort((left, right) => right.length - left.length)
    .find((item) => tokenSet.has(slugifyText(item))) || ''
  const sideSlugs = extractHlSideSlugs(tokens, candidates)
  return {
    slug,
    tokens,
    className,
    underlying,
    expirySuffix: extractHlExpirySuffix(tokens),
    selectorKind: selector.kind,
    selectorValues: selector.values,
    sideSlugs,
  }
}

const hlCandidatePassesHardFilters = (query, candidate) => {
  if (query.className && candidate.class_name !== query.className) return false
  if (query.underlying && candidate.underlying !== query.underlying) return false
  if (query.expirySuffix && !normalizeText(candidate.expiry).endsWith(query.expirySuffix)) return false
  if (query.selectorKind && !hlSelectorMatches(query, candidate)) return false
  if (query.sideSlugs.length > 0 && !query.sideSlugs.includes(candidate.side_slug)) return false
  return true
}

const hlSelectorMatches = (query, candidate) => {
  if (!hlSelectorValuesMatch(query, candidate)) return false
  if (candidate.selector_kind === query.selectorKind) return true
  return candidate.selector_kind === 'target' && ['above', 'below', 'exactly'].includes(query.selectorKind)
}

const hlSelectorValuesMatch = (query, candidate) => {
  const queryValues = normalizeArray(query.selectorValues)
  const candidateValues = normalizeArray(candidate.selector_values)
  const candidateValueVariants = normalizeArray(candidate.selector_value_variants)
  if (queryValues.length <= 0 || candidateValues.length !== queryValues.length) return false
  return queryValues.every((queryValue, index) => {
    const queryVariants = buildHlNumberVariants(queryValue)
    const candidateVariants = normalizeArray(candidateValueVariants[index]).length > 0
      ? normalizeArray(candidateValueVariants[index])
      : buildHlNumberVariants(candidateValues[index])
    return queryVariants.some((variant) => candidateVariants.includes(variant))
  })
}

const hasMeaningfulHlHardFilter = (query) =>
  Boolean(
    query.className ||
      query.underlying ||
      query.expirySuffix ||
      query.selectorKind,
  )

const scoreHlCandidate = (query, candidate) => {
  const queryTokenSet = new Set(query.tokens)
  const candidateTokenSet = new Set(normalizeArray(candidate.search_tokens))
  if (queryTokenSet.size <= 0 || candidateTokenSet.size <= 0) return 0
  const intersectionCount = Array.from(queryTokenSet).filter((token) => candidateTokenSet.has(token)).length
  const unionCount = new Set([...queryTokenSet, ...candidateTokenSet]).size
  const jaccardScore = unionCount ? intersectionCount / unionCount : 0
  const sequenceScore = stringSimilarity(query.slug, candidate.search_slug)
  let score = jaccardScore * 0.55 + sequenceScore * 0.25
  if (query.className && candidate.class_name === query.className) score += 0.04
  if (query.underlying && candidate.underlying === query.underlying) score += 0.06
  if (query.expirySuffix && normalizeText(candidate.expiry).endsWith(query.expirySuffix)) score += 0.05
  if (query.selectorKind && hlSelectorMatches(query, candidate)) {
    score += candidate.selector_kind === query.selectorKind ? 0.08 : 0.1
  } else if (
    query.selectorValues.length > 0 &&
    query.selectorValues.every((value) => candidateTokenSet.has(slugifyText(value)))
  ) {
    score += 0.06
  }
  if (query.sideSlugs.length > 0 && query.sideSlugs.includes(candidate.side_slug)) score += 0.07
  if (query.sideSlugs.length > 0 && !query.sideSlugs.includes(candidate.side_slug)) score -= 0.12
  return Math.max(0, Math.min(1, score))
}

const expandHyperliquidRowsByUnits = (matchedRows) => {
  const unitKeys = new Set(matchedRows.map((row) => row._hl_unit_key).filter(Boolean))
  if (unitKeys.size <= 0) return []
  return hlOutcomeRows.value.filter((row) => unitKeys.has(row._hl_unit_key))
}

const buildHyperliquidHighlightedRawAssetIds = (query, matchedRows) => {
  if (!query?.sideSlugs?.length) return []
  return matchedRows
    .filter((row) => query.sideSlugs.includes(row.side_slug))
    .map((row) => normalizeText(row.raw_asset_id))
    .filter(Boolean)
}

const isHyperliquidRawAssetHighlighted = (row) => {
  if (!hlHasParsedInput.value || hlHighlightedRawAssetIds.value.length <= 0) return true
  return hlHighlightedRawAssetIds.value.includes(normalizeText(row?.raw_asset_id))
}

const matchHyperliquidRowsFromInput = (rawValue) => {
  const parsedInput = parseHyperliquidIdentifierInput(rawValue)
  if (parsedInput.environment && hlMetaEnvironment.value && parsedInput.environment !== hlMetaEnvironment.value) {
    return {
      rows: [],
      error: t('ui.app.text.utility_tool_pm_token_parser_hl_env_mismatch'),
      rawAssetId: parsedInput.rawAssetId,
      highlightedRawAssetIds: [],
    }
  }
  if (parsedInput.rawAssetId) {
    const exactRow = hlOutcomeRows.value.find((row) => normalizeText(row.raw_asset_id) === parsedInput.rawAssetId)
    return {
      rows: exactRow ? expandHyperliquidRowsByUnits([exactRow]) : [],
      error: '',
      rawAssetId: parsedInput.rawAssetId,
      highlightedRawAssetIds: exactRow ? [parsedInput.rawAssetId] : [],
    }
  }
  if (!parsedInput.slug) return { rows: [], error: '', rawAssetId: '', highlightedRawAssetIds: [] }
  const candidates = hlOutcomeRows.value
  const query = extractHlQueryFeatures(parsedInput.slug, candidates)
  const hardMatches = candidates.filter((candidate) => hlCandidatePassesHardFilters(query, candidate))
  if (hardMatches.length > 0 && hasMeaningfulHlHardFilter(query)) {
    return {
      rows: expandHyperliquidRowsByUnits(hardMatches),
      error: '',
      rawAssetId: '',
      highlightedRawAssetIds: buildHyperliquidHighlightedRawAssetIds(query, hardMatches),
    }
  }
  const scored = candidates
    .map((candidate) => ({ candidate, score: scoreHlCandidate(query, candidate) }))
    .sort((left, right) => right.score - left.score)
  if (scored.length <= 0 || scored[0].score < 0.58) {
    return { rows: [], error: '', rawAssetId: '', highlightedRawAssetIds: [] }
  }
  const topScore = scored[0].score
  const selectedRows = scored
    .slice(0, 8)
    .filter((item) => item.score >= Math.max(0.58, topScore - 0.04))
    .map((item) => item.candidate)
  return {
    rows: expandHyperliquidRowsByUnits(selectedRows),
    error: '',
    rawAssetId: '',
    highlightedRawAssetIds: buildHyperliquidHighlightedRawAssetIds(query, selectedRows),
  }
}

watch(inputValue, (value) => {
  persistStoredToolInputValue(getParserInputStorageKey(parserMode.value), value)
  if (isHyperliquidMode.value && hlHasParsedInput.value) {
    resetHyperliquidParseState()
  }
})

watch(parserMode, (value) => {
  const nextMode = normalizeParserMode(value)
  persistStoredToolInputValue(PM_TOKEN_PARSER_MODE_STORAGE_KEY, nextMode)
  inputValue.value = readStoredToolInputValue(getParserInputStorageKey(nextMode))
  clearProviderDropdownCloseTimer()
  providerDropdownOpen.value = false
})

const clearProviderDropdownCloseTimer = () => {
  if (!providerDropdownCloseTimer) return
  window.clearTimeout(providerDropdownCloseTimer)
  providerDropdownCloseTimer = 0
}

const openProviderDropdown = () => {
  clearProviderDropdownCloseTimer()
  providerDropdownOpen.value = true
}

const scheduleProviderDropdownClose = () => {
  clearProviderDropdownCloseTimer()
  providerDropdownCloseTimer = window.setTimeout(() => {
    providerDropdownOpen.value = false
    providerDropdownCloseTimer = 0
  }, 180)
}

const toggleProviderDropdown = () => {
  clearProviderDropdownCloseTimer()
  providerDropdownOpen.value = !providerDropdownOpen.value
}

const getHlMarketPathKey = (market) => `market:${market?.key || ''}`
const getHlOptionPathKey = (option) => `option:${option?.key || ''}`
const getHlOutcomePathKey = (row) => `outcome:${row?._hl_key || ''}`
const getHlAssetPathKey = (row) => `asset:${row?._hl_key || ''}`
const setHlHoveredPath = (...pathKeys) => {
  hlHoveredPath.value = pathKeys.filter(Boolean)
}
const clearHlHoveredPath = () => {
  hlHoveredPath.value = []
}
const isHlPathHovered = (pathKey) => hlHoveredPath.value.includes(pathKey)

const loadAccounts = async () => {
  accountsError.value = ''
  try {
    const res = await api.get('/accounts', { timeout: 15000 })
    accountItems.value = Array.isArray(res?.data) ? res.data : []
    accountsLoaded.value = true
  } catch (error) {
    accountItems.value = []
    accountsLoaded.value = true
    accountsError.value = String(
      error?.response?.data?.detail ||
        error?.message ||
        t('ui.app.text.utility_tool_pm_token_parser_accounts_failed'),
    )
  }
}

const loadHyperliquidOutcomeMeta = async () => {
  const environment = selectedHyperliquidEnvironment.value
  if (!isHyperliquidMode.value || !environment || isHlMetaLoading.value) return
  if (hlMetaEnvironment.value === environment && hlOutcomeRows.value.length > 0) return

  const requestSeq = hlMetaRequestSeq + 1
  hlMetaRequestSeq = requestSeq
  isHlMetaLoading.value = true
  hlMetaError.value = ''
  hlOutcomeRows.value = []
  resetHyperliquidParseState()
  try {
    const res = await api.get('/pm/hyperliquid/outcome-meta', {
      params: { environment },
      timeout: 15000,
    })
    if (requestSeq !== hlMetaRequestSeq) return
    hlMetaEnvironment.value = environment
    hlOutcomeRows.value = buildHyperliquidOutcomeRows(res?.data, environment)
  } catch (error) {
    if (requestSeq !== hlMetaRequestSeq) return
    hlMetaEnvironment.value = ''
    hlOutcomeRows.value = []
    hlMetaError.value = String(
      error?.response?.data?.detail ||
        error?.message ||
        t('ui.app.text.utility_tool_pm_token_parser_hl_meta_failed'),
    )
  } finally {
    if (requestSeq === hlMetaRequestSeq) {
      isHlMetaLoading.value = false
    }
  }
}

watch(
  [isHyperliquidMode, selectedHyperliquidEnvironment],
  ([nextIsHyperliquidMode]) => {
    if (!nextIsHyperliquidMode || !accountsLoaded.value) return
    loadHyperliquidOutcomeMeta()
  },
)

onMounted(async () => {
  await loadAccounts()
  if (isHyperliquidMode.value) {
    await loadHyperliquidOutcomeMeta()
  }
})

onBeforeUnmount(() => {
  clearProviderDropdownCloseTimer()
  clearHyperliquidOutcomeMetaState()
})

onDeactivated(() => {
  clearProviderDropdownCloseTimer()
  clearHyperliquidOutcomeMetaState()
})

const selectParserMode = (mode) => {
  const nextMode = normalizeParserMode(mode)
  if (parserMode.value === nextMode) {
    clearProviderDropdownCloseTimer()
    providerDropdownOpen.value = false
    return
  }
  parserMode.value = nextMode
  clearPolymarketParseResult()
  resetHyperliquidParseState()
  if (nextMode === 'hyperliquid') {
    loadHyperliquidOutcomeMeta()
  } else {
    clearHyperliquidOutcomeMetaState()
  }
}

const copyParsedIdentifier = async (identifier) => {
  if (!identifier) return
  try {
    if (navigator?.clipboard?.writeText) {
      await navigator.clipboard.writeText(identifier)
      addToast({
        title: t('ui.app.text.position_stats_token_id_copied_title'),
        message: '',
        type: 'success',
        size: 'small',
        force: true,
      })
      return
    }
  } catch {
    return false
  }
  addToast({
    title: t('ui.app.text.utility_tools_toast_copy_failed_title'),
    message: t('ui.app.text.utility_tool_pm_token_parser_copy_failed'),
    type: 'error',
    size: 'small',
  })
}

const handleHyperliquidParse = () => {
  const normalized = normalizeText(inputValue.value)
  hlParseError.value = ''
  if (!normalized) {
    addToast({
      title: t('ui.app.text.utility_tools_toast_missing_data_title'),
      message: t('ui.app.text.utility_tool_pm_token_parser_hl_missing_input'),
      type: 'warning',
      size: 'small',
    })
    return
  }
  const matchResult = matchHyperliquidRowsFromInput(normalized)
  hlHasParsedInput.value = true
  hlParsedRows.value = matchResult.rows
  hlParsedInputRawAssetId.value = matchResult.rows.length > 0 ? normalizeText(matchResult.rawAssetId) : ''
  hlHighlightedRawAssetIds.value = matchResult.rows.length > 0
    ? normalizeArray(matchResult.highlightedRawAssetIds).map((item) => normalizeText(item)).filter(Boolean)
    : []
  if (matchResult.error || matchResult.rows.length <= 0) {
    hlParseError.value = matchResult.error || t('ui.app.text.utility_tool_pm_token_parser_hl_no_match')
    addToast({
      title: t('ui.app.text.prediction_markets_request_failed'),
      message: hlParseError.value,
      type: 'warning',
      size: 'small',
    })
    return
  }
  addToast({
    title: t('ui.app.text.utility_tools_toast_generated_title'),
    message: t('ui.app.text.utility_tool_pm_token_parser_hl_parse_success', { p0: matchResult.rows.length }),
    type: 'success',
    size: 'small',
  })
}

const handleParse = async () => {
  if (isHyperliquidMode.value) {
    handleHyperliquidParse()
    return
  }
  const normalized = normalizedInputValue.value
  if (!normalized) {
    addToast({
      title: t('ui.app.text.utility_tools_toast_missing_data_title'),
      message: t('ui.app.text.utility_tool_pm_token_parser_missing_input'),
      type: 'warning',
      size: 'small',
    })
    return
  }

  const identifierMode = getPolymarketIdentifierMode(normalized)
  try {
    const result = await startPolymarketTokenParse({
      input: normalized,
      identifierMode,
    })
    if (result?.stale) return
    addToast({
      title: t('ui.app.text.utility_tools_toast_generated_title'),
      message: t('ui.app.text.utility_tool_pm_token_parser_parse_success', { p0: result.rows.length }),
      type: 'success',
      size: 'small',
    })
  } catch (error) {
    addToast({
      title: t('ui.app.text.prediction_markets_request_failed'),
      message: String(error?.response?.data?.detail || error?.message || t('ui.app.text.utility_tool_pm_token_parser_parse_failed')),
      type: 'error',
      size: 'small',
    })
  }
}
</script>

<template>
  <section class="trade-panel pm-token-parser">
    <div class="pm-token-parser__header">
      <div class="pm-token-parser__title-row">
        <h2 class="utility-tool-title">{{ $t('ui.app.text.utility_tool_pm_token_parser_title') }}</h2>
        <InfoIcon width="420px">
          <div class="tt-desc">
            {{ $t('ui.app.text.utility_tool_pm_token_parser_intro') }}
          </div>
        </InfoIcon>
      </div>
    </div>

    <div class="pm-token-parser__toolbar">
      <div class="input-wrapper pm-token-parser__input-shell">
        <div
          class="pm-token-parser__provider-picker"
          :class="{ 'is-open': providerDropdownOpen }"
          @mouseenter="openProviderDropdown"
          @mouseleave="scheduleProviderDropdownClose"
          @focusin="openProviderDropdown"
        >
          <button
            type="button"
            class="pm-token-parser__provider-btn"
            :aria-label="$t('ui.app.text.utility_tool_pm_token_parser_mode_select')"
            @click="toggleProviderDropdown"
          >
            <span
              class="pm-token-parser__provider-logo"
              :class="`is-${selectedProviderOption.id}`"
              :style="selectedProviderLogoStyle"
            ></span>
            <span
              class="pm-token-parser__provider-caret"
              :class="{ 'is-open': providerDropdownOpen }"
            ></span>
          </button>
          <div v-if="providerDropdownOpen" class="pm-token-parser__provider-menu">
            <button
              v-for="option in providerOptions"
              :key="option.id"
              type="button"
              class="pm-token-parser__provider-option"
              v-option-title
              :class="{ 'is-active': option.id === parserMode }"
              @click="selectParserMode(option.id)"
            >
              <span
                class="pm-token-parser__provider-logo"
                :class="`is-${option.id}`"
                :style="getProviderLogoStyle(option.id)"
              ></span>
              <span>{{ option.label }}</span>
            </button>
          </div>
        </div>
        <input
          v-model.trim="inputValue"
          autocomplete="off"
          class="no-border"
          :placeholder="$t(inputPlaceholderKey)"
        />
      </div>
      <button
        type="button"
        class="action-btn pm-token-parser__parse-btn"
        :disabled="isLoading || (isHyperliquidMode && (isHlMetaLoading || !hasHyperliquidAccount || hlOutcomeRows.length <= 0))"
        @click="handleParse"
      >
        {{ isLoading ? $t('ui.app.text.utility_tool_pm_token_parser_parsing') : $t('ui.app.text.utility_tool_pm_token_parser_parse') }}
      </button>
    </div>

    <div
      v-if="shouldShowModeStatusLine"
      class="pm-token-parser__event-title"
      :class="{ 'pm-token-parser__event-title--danger': modeStatusLine.type === 'danger' }"
    >
      {{ modeStatusLine.text }}
    </div>

    <div v-if="shouldShowTokenReverse" class="pm-token-parser__reverse-card">
      <div class="pm-token-parser__reverse-grid">
        <div
          v-for="option in tokenReverseOptions"
          :key="option.key"
          class="pm-token-parser__reverse-item"
          :class="{
            'pm-token-parser__reverse-item--yes': option.outcomeSide === 'yes',
            'pm-token-parser__reverse-item--no': option.outcomeSide === 'no',
          }"
        >
          <span class="pm-token-parser__direction-label">
            {{ $t(option.labelKey) }}
            <strong class="pm-token-parser__direction-outcome">{{ option.outcomeText || '--' }}</strong>
          </span>
          <button type="button" class="copy-press-feedback" @click="copyParsedIdentifier(option.tokenId)">
            {{ option.tokenId }}
          </button>
        </div>
      </div>
    </div>

    <div v-if="shouldShowHyperliquidRawAssetReverse" class="pm-token-parser__reverse-card">
      <div class="pm-token-parser__reverse-grid">
        <div
          v-for="option in hlRawAssetReverseOptions"
          :key="option.key"
          class="pm-token-parser__reverse-item"
          :class="{
            'pm-token-parser__reverse-item--yes': option.outcomeSide === 'yes',
            'pm-token-parser__reverse-item--no': option.outcomeSide === 'no',
          }"
        >
          <span class="pm-token-parser__direction-label">
            {{ $t(option.labelKey) }}
            <strong class="pm-token-parser__direction-outcome">{{ option.outcomeText || '--' }}</strong>
          </span>
          <button type="button" class="copy-press-feedback" @click="copyParsedIdentifier(option.rawAssetId)">
            {{ option.rawAssetId }}
          </button>
        </div>
      </div>
    </div>

    <div v-if="shouldShowParsedTable" class="pm-token-parser__table">
      <div class="pm-token-parser__row pm-token-parser__row--head">
        <div>{{ $t('ui.app.text.utility_tool_pm_token_parser_market_column') }}</div>
        <div class="pm-token-parser__outcome-col-head">{{ $t('ui.app.text.utility_tool_pm_token_parser_outcome_column') }}</div>
        <div class="pm-token-parser__token-col-head">{{ $t('ui.app.text.utility_tool_pm_token_parser_token_column') }}</div>
      </div>

      <button
        v-for="row in parsedRowsWithMeta"
        :key="row._token_parser_key"
        type="button"
        class="pm-token-parser__row pm-token-parser__row--item"
        @click="copyParsedIdentifier(row._result_id)"
      >
        <div class="pm-token-parser__market-text">{{ row.market_label_display || '--' }}</div>
        <div
          class="pm-token-parser__outcome-text"
          :class="{
            'pm-token-parser__outcome-text--yes': row._outcome_side === 'yes',
            'pm-token-parser__outcome-text--no': row._outcome_side === 'no',
          }"
        >
          {{ row.outcome_label_display || '--' }}
        </div>
        <div class="pm-token-parser__token-text">{{ row._result_id }}</div>
      </button>
    </div>

    <div v-if="shouldShowHyperliquidTable" class="pm-token-parser__table pm-token-parser__hl-table">
      <table
        class="pm-token-parser__hl-native-table"
        @mouseleave="clearHlHoveredPath"
      >
        <colgroup>
          <col class="pm-token-parser__hl-col-market-major" />
          <col class="pm-token-parser__hl-col-market-option" />
          <col class="pm-token-parser__hl-col-outcome" />
          <col class="pm-token-parser__hl-col-asset" />
        </colgroup>
        <thead>
          <tr>
            <th class="pm-token-parser__hl-market-head" colspan="2">
              {{ $t('ui.app.text.utility_tool_pm_token_parser_market_column') }}
            </th>
            <th>{{ $t('ui.app.text.utility_tool_pm_token_parser_outcome_column') }}</th>
            <th>{{ $t('ui.app.text.utility_tool_pm_token_parser_raw_asset_column') }}</th>
          </tr>
        </thead>
        <tbody>
          <template
            v-for="market in hlGroupedMarketRows"
            :key="market.key"
          >
            <template
              v-for="(option, optionIndex) in market.options"
              :key="option.key"
            >
              <tr
                v-for="(row, rowIndex) in option.rows"
                :key="row._hl_key"
                class="pm-token-parser__hl-row"
              >
                <td
                  v-if="optionIndex === 0 && rowIndex === 0"
                  class="pm-token-parser__hl-market-major"
                  :class="{
                    'pm-token-parser__hl-market-major--full': !market.hasOptionLevels,
                    'pm-token-parser__hl-cell--hovered': isHlPathHovered(getHlMarketPathKey(market)),
                  }"
                  :rowspan="market.rowSpan"
                  :colspan="market.hasOptionLevels ? 1 : 2"
                  @mouseenter="setHlHoveredPath(getHlMarketPathKey(market))"
                >
                  <span class="pm-token-parser__hl-market-main">
                    <span
                      v-for="(word, wordIndex) in splitDisplayWords(market.groupLabel)"
                      :key="`${market.key}-${wordIndex}-${word}`"
                      class="pm-token-parser__hl-market-word"
                    >
                      {{ word }}
                    </span>
                  </span>
                </td>
                <td
                  v-if="market.hasOptionLevels && rowIndex === 0"
                  class="pm-token-parser__hl-market-option"
                  :class="{ 'pm-token-parser__hl-cell--hovered': isHlPathHovered(getHlOptionPathKey(option)) }"
                  :rowspan="option.rowSpan"
                  @mouseenter="setHlHoveredPath(getHlMarketPathKey(market), getHlOptionPathKey(option))"
                >
                  <span class="pm-token-parser__hl-market-sub">
                    <span
                      v-for="(word, wordIndex) in splitDisplayWords(option.optionLabel)"
                      :key="`${option.key}-${wordIndex}-${word}`"
                      class="pm-token-parser__hl-market-word"
                    >
                      {{ word }}
                    </span>
                  </span>
                </td>
                <td
                  class="pm-token-parser__hl-outcome-cell"
                  :class="{ 'pm-token-parser__hl-cell--hovered': isHlPathHovered(getHlOutcomePathKey(row)) }"
                  @mouseenter="
                    setHlHoveredPath(
                      getHlMarketPathKey(market),
                      market.hasOptionLevels ? getHlOptionPathKey(option) : '',
                      getHlOutcomePathKey(row),
                    )
                  "
                >
                  <span
                    class="pm-token-parser__outcome-text"
                    :class="{
                      'pm-token-parser__outcome-text--yes': row._outcome_side === 'yes',
                      'pm-token-parser__outcome-text--no': row._outcome_side === 'no',
                    }"
                  >
                    {{ row.outcome_label_display || '--' }}
                  </span>
                </td>
                <td
                  class="pm-token-parser__hl-asset-cell"
                  :class="{ 'pm-token-parser__hl-cell--hovered': isHlPathHovered(getHlAssetPathKey(row)) }"
                  @mouseenter="
                    setHlHoveredPath(
                      getHlMarketPathKey(market),
                      market.hasOptionLevels ? getHlOptionPathKey(option) : '',
                      getHlOutcomePathKey(row),
                      getHlAssetPathKey(row),
                    )
                  "
                >
                  <button
                    type="button"
                    class="pm-token-parser__hl-asset-btn copy-press-feedback"
                    :class="{ 'pm-token-parser__hl-asset-btn--muted': !isHyperliquidRawAssetHighlighted(row) }"
                    @click.stop="copyParsedIdentifier(row.raw_asset_id)"
                    @focus="
                      setHlHoveredPath(
                        getHlMarketPathKey(market),
                        market.hasOptionLevels ? getHlOptionPathKey(option) : '',
                        getHlOutcomePathKey(row),
                        getHlAssetPathKey(row),
                      )
                    "
                    @blur="clearHlHoveredPath"
                  >
                    {{ row.raw_asset_id }}
                  </button>
                </td>
              </tr>
            </template>
          </template>
        </tbody>
      </table>
    </div>

    <div v-else-if="shouldShowEmpty" class="pm-token-parser__empty">
      {{ $t('ui.app.text.utility_tool_pm_token_parser_empty') }}
    </div>
  </section>
</template>

<style scoped>
.pm-token-parser {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 14px 14px 12px;
}

.pm-token-parser__header {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.pm-token-parser__title-row {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.pm-token-parser__title-row :deep(.info-tooltip) {
  left: 0;
  transform: none;
  max-width: min(420px, calc(100vw - 48px));
}

.pm-token-parser__title-row :deep(.info-tooltip)::after {
  left: 9px;
  margin-left: 0;
}

.pm-token-parser__toolbar {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 92px;
  gap: 8px;
  align-items: stretch;
}

.pm-token-parser__input-shell {
  position: relative;
  padding: 0 10px;
}

.pm-token-parser__input-shell input.no-border {
  margin-left: 30px;
  padding-left: 6px;
}

.pm-token-parser__provider-picker {
  position: absolute;
  left: 4px;
  top: 50%;
  z-index: 5;
  display: inline-flex;
  transform: translateY(-50%);
}

.pm-token-parser__provider-picker.is-open::after {
  position: absolute;
  left: -4px;
  top: 100%;
  z-index: 19;
  width: 148px;
  height: 14px;
  content: '';
}

.pm-token-parser__provider-btn {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  width: 36px;
  height: 28px;
  border: 0;
  padding: 0 4px;
  border-radius: 5px;
  background: transparent;
  color: var(--text-secondary);
  cursor: pointer;
}

.pm-token-parser__provider-btn:hover,
.pm-token-parser__provider-picker:focus-within .pm-token-parser__provider-btn {
  background: var(--bg-segment);
  color: var(--text-primary);
}

.pm-token-parser__provider-logo {
  display: inline-block;
  width: 18px;
  height: 18px;
  flex: 0 0 auto;
  background:
    linear-gradient(
      135deg,
      rgba(255, 255, 255, 0.96) 0%,
      rgba(214, 220, 228, 0.94) 24%,
      rgba(168, 176, 187, 0.9) 52%,
      rgba(116, 124, 136, 0.86) 76%,
      rgba(228, 233, 240, 0.9) 100%
    );
  -webkit-mask-image: var(--pm-token-parser-provider-logo);
  mask-image: var(--pm-token-parser-provider-logo);
  -webkit-mask-repeat: no-repeat;
  mask-repeat: no-repeat;
  -webkit-mask-position: center;
  mask-position: center;
  -webkit-mask-size: var(--pm-token-parser-provider-logo-size, 82% auto);
  mask-size: var(--pm-token-parser-provider-logo-size, 82% auto);
  filter:
    drop-shadow(0 0 0.45px rgba(255, 255, 255, 0.65))
    drop-shadow(0 1px 1px rgba(0, 0, 0, 0.5));
}

.pm-token-parser__provider-logo.is-polymarket {
  width: 20px;
  --pm-token-parser-provider-logo-size: 102% auto;
}

.pm-token-parser__provider-caret {
  width: 0;
  height: 0;
  border-top: 4px solid transparent;
  border-bottom: 4px solid transparent;
  border-left: 5px solid currentColor;
  transition: transform 0.14s ease;
}

.pm-token-parser__provider-caret.is-open {
  transform: rotate(90deg);
}

.pm-token-parser__provider-menu {
  position: absolute;
  left: 0;
  top: calc(100% + 4px);
  z-index: 20;
  display: flex;
  min-width: 132px;
  flex-direction: column;
  gap: 2px;
  padding: 5px;
  border: 1px solid var(--border-color);
  border-radius: 7px;
  background: var(--bg-card);
  box-shadow: 0 10px 24px rgba(0, 0, 0, 0.32);
}

.pm-token-parser__provider-option {
  display: flex;
  align-items: center;
  gap: 7px;
  min-width: 0;
  border: 0;
  border-radius: 5px;
  padding: 6px 8px;
  background: transparent;
  color: var(--text-secondary);
  font-size: 12px;
  font-weight: 700;
  text-align: left;
  cursor: pointer;
}

.pm-token-parser__provider-option:hover,
.pm-token-parser__provider-option.is-active {
  background: var(--bg-segment);
  color: var(--text-primary);
}

.pm-token-parser__parse-btn {
  margin-top: 0;
  height: 40px;
}

.pm-token-parser__event-title {
  font-size: 16px;
  font-weight: 600;
  color: var(--accent-gold);
  line-height: 1.35;
}

.pm-token-parser__event-title--danger {
  color: var(--accent-red);
  font-size: 14px;
}

.pm-token-parser__reverse-card {
  display: block;
}

.pm-token-parser__reverse-item span {
  color: var(--text-secondary);
  font-weight: 600;
}

.pm-token-parser__direction-label {
  display: block;
}

.pm-token-parser__direction-outcome {
  font: inherit;
  font-weight: 700;
}

.pm-token-parser__reverse-item--yes .pm-token-parser__direction-outcome,
.pm-token-parser__outcome-text.pm-token-parser__outcome-text--yes {
  color: var(--accent-blue-base);
}

.pm-token-parser__reverse-item--no .pm-token-parser__direction-outcome,
.pm-token-parser__outcome-text.pm-token-parser__outcome-text--no {
  color: var(--accent-orange-base);
}

.pm-token-parser__reverse-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
}

.pm-token-parser__reverse-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
  padding: 10px 12px;
  border: 1px solid var(--border-color);
  border-radius: 6px;
  background: var(--bg-card);
  font-size: 12px;
  line-height: 1.45;
}

.pm-token-parser__reverse-item button {
  display: block;
  width: 100%;
  min-width: 0;
  border: 0;
  padding: 0;
  background: transparent;
  color: var(--accent-gold);
  font-family: var(--font-mono);
  font-size: 12px;
  font-weight: 700;
  line-height: 1.45;
  text-align: left;
  word-break: break-all;
  cursor: pointer;
}

.pm-token-parser__table {
  display: flex;
  flex-direction: column;
  border: 1px solid var(--border-color);
  border-radius: 8px;
  overflow: hidden;
  background: var(--bg-input);
}

.pm-token-parser__row {
  display: grid;
  grid-template-columns: minmax(0, 1.5fr) minmax(0, 0.9fr) minmax(0, 1.6fr);
  gap: 10px;
  align-items: center;
  padding: 8px 10px;
}

.pm-token-parser__row--head {
  background: var(--bg-segment);
  color: var(--text-secondary);
  font-size: 11px;
  font-weight: 600;
}

.pm-token-parser__row--item {
  border: 0;
  border-top: 1px solid var(--border-color);
  background: transparent;
  color: inherit;
  text-align: left;
  cursor: pointer;
  transition: background-color 0.16s ease;
}

.pm-token-parser__row--item:hover {
  background: var(--bg-card);
}

.pm-token-parser__market-text,
.pm-token-parser__outcome-text,
.pm-token-parser__token-text {
  min-width: 0;
  font-size: 12px;
  line-height: 1.45;
}

.pm-token-parser__market-text,
.pm-token-parser__outcome-text {
  color: var(--text-primary);
}

.pm-token-parser__outcome-col-head,
.pm-token-parser__outcome-text {
  transform: translateX(-8px);
}

.pm-token-parser__token-col-head,
.pm-token-parser__token-text {
  transform: translateX(-16px);
}

.pm-token-parser__token-text {
  color: var(--accent-gold);
  font-family: var(--font-mono);
  word-break: break-all;
  transition:
    transform 0.14s ease,
    text-shadow 0.18s ease;
}

.pm-token-parser__row--item:active .pm-token-parser__token-text {
  transform: translateX(-16px) translateY(1px);
}

.pm-token-parser__hl-table {
  overflow: hidden;
}

.pm-token-parser__hl-native-table {
  width: 100%;
  border-collapse: collapse;
  table-layout: fixed;
  background: var(--bg-input);
}

.pm-token-parser__hl-col-market-major,
.pm-token-parser__hl-col-market-option {
  width: 30%;
}

.pm-token-parser__hl-col-outcome,
.pm-token-parser__hl-col-asset {
  width: 20%;
}

.pm-token-parser__hl-native-table th,
.pm-token-parser__hl-native-table td {
  min-width: 0;
  padding: 8px 10px;
  border-top: 1px solid var(--border-color);
  border-left: 1px solid var(--border-color);
  color: var(--text-primary);
  font-size: 12px;
  line-height: 1.45;
  text-align: left;
  vertical-align: middle;
}

.pm-token-parser__hl-native-table thead th {
  border-top: 0;
  background: var(--bg-segment);
  color: var(--text-secondary);
  font-size: 11px;
  font-weight: 600;
}

.pm-token-parser__hl-market-head,
.pm-token-parser__hl-market-major {
  border-left: 0;
}

.pm-token-parser__hl-row {
  transition: background-color 0.16s ease;
}

.pm-token-parser__hl-cell--hovered {
  background: var(--bg-card);
}

.pm-token-parser__hl-market-main,
.pm-token-parser__hl-market-sub {
  display: flex;
  flex-wrap: wrap;
  column-gap: 0.32em;
  row-gap: 0;
  min-width: 0;
  overflow-wrap: normal;
  word-break: normal;
}

.pm-token-parser__hl-market-main {
  font-weight: 650;
}

.pm-token-parser__hl-market-sub {
  color: var(--text-primary);
}

.pm-token-parser__hl-market-word {
  flex: 0 0 auto;
  max-width: 100%;
  white-space: nowrap;
}

.pm-token-parser__hl-native-table .pm-token-parser__outcome-text {
  display: inline-block;
  transform: none;
}

.pm-token-parser__hl-asset-btn {
  display: block;
  width: 100%;
  min-width: 0;
  border: 0;
  padding: 0;
  background: transparent;
  color: var(--accent-gold);
  font-family: var(--font-mono);
  font-size: 12px;
  font-weight: 700;
  line-height: 1.45;
  overflow-wrap: anywhere;
  text-align: left;
  word-break: break-all;
  cursor: pointer;
}

.pm-token-parser__hl-asset-btn--muted {
  color: var(--text-primary);
}

.pm-token-parser__hl-asset-btn:focus {
  outline: none;
}

.pm-token-parser__hl-asset-btn:focus-visible {
  text-shadow: 0 0 10px color-mix(in srgb, var(--accent-gold) 38%, transparent);
}

.pm-token-parser__empty {
  padding: 10px 2px 2px;
  color: var(--text-secondary);
  font-size: 12px;
  line-height: 1.55;
}

@media (max-width: 900px) {
  .pm-token-parser__toolbar {
    grid-template-columns: 1fr;
  }

  .pm-token-parser__row {
    grid-template-columns: minmax(0, 1fr);
  }

  .pm-token-parser__row--head {
    display: none;
  }
}
</style>
<style scoped src="@/assets/styles/utility-tool-title.css"></style>
