<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import api from '@/services/api/client'
import {
  getPolymarketIdentifierMode,
  isPolymarketLink,
  normalizePolymarketMarketInput,
} from '@/components/predictionMarkets/polymarketLinkUtils'
import {
  buildHyperliquidMarketTitle,
  buildHyperliquidOutcomeRows,
  isHyperliquidLink,
  matchHyperliquidRowsFromInput,
  normalizeHyperliquidLink,
  normalizeHyperliquidPickerOptions,
  normalizeHyperliquidRawAssetId,
  parseHyperliquidIdentifierInput,
  resolveHyperliquidEnvironmentFromInput,
} from '@/components/predictionMarkets/hyperliquidOutcomeUtils'

const props = defineProps({
  modelValue: { type: String, default: '' },
  headingText: { type: String, default: '' },
  placeholder: { type: String, default: '' },
  disabled: { type: Boolean, default: false },
  confirmedOption: { type: Object, default: null },
  selectedAccount: { type: String, default: '' },
})

const emit = defineEmits(['update:modelValue', 'parsed', 'selected', 'parse-error', 'cleared'])

const { t } = useI18n()
const rootRef = ref(null)
const isParsing = ref(false)
const parsingDotCount = ref(1)
const isOpen = ref(false)
const parsedTitle = ref('')
const parsedOptions = ref([])
const parsedProviderId = ref('polymarket')
const confirmedOptionState = ref(null)
const tokenIdFirstGoConsumedInput = ref('')
let parseSeq = 0
let parsingDotTimer = null

const POLYMARKET_IDENTIFIER_PICKER_PARSE_TIMEOUT_MS = 15000

const normalizedValue = computed(() => String(props.modelValue || '').trim())
const displayHeadingText = computed(
  () =>
    (!normalizedValue.value
      ? ''
      : parsedTitle.value || props.headingText || '') ||
    t('ui.app.text.prediction_markets_identifier_label'),
)
const isConfirmed = computed(() => Boolean(confirmedOptionState.value?.token_id))
const activeProviderId = computed(() =>
  String(
    confirmedOptionState.value?.provider_id ||
      confirmedOptionState.value?.providerId ||
      parsedProviderId.value ||
      'polymarket',
  )
    .trim()
    .toLowerCase() === 'hyperliquid'
    ? 'hyperliquid'
    : 'polymarket',
)
const shouldShowGoAttention = computed(
  () => Boolean(normalizedValue.value) && !isConfirmed.value && !isParsing.value && !isOpen.value,
)
const inputPlaceholder = computed(() => props.placeholder || t('ui.app.text.prediction_markets_identifier_placeholder_url_or_token_id'))
const inputValue = computed({
  get: () => props.modelValue,
  set: (value) => emit('update:modelValue', value),
})

const clearSelection = () => {
  if (!confirmedOptionState.value) return
  confirmedOptionState.value = null
}

const normalizeProviderId = (value) =>
  String(value || '').trim().toLowerCase() === 'hyperliquid' ? 'hyperliquid' : 'polymarket'

const closeDropdown = () => {
  isOpen.value = false
}

const stopParsingDots = () => {
  if (parsingDotTimer) {
    window.clearInterval(parsingDotTimer)
    parsingDotTimer = null
  }
  parsingDotCount.value = 1
}

const startParsingDots = () => {
  stopParsingDots()
  parsingDotCount.value = 1
  parsingDotTimer = window.setInterval(() => {
    parsingDotCount.value = parsingDotCount.value >= 3 ? 1 : parsingDotCount.value + 1
  }, 90)
}

const normalizeOptionKey = (row) =>
  `${normalizeProviderId(row?.provider_id || row?.providerId || row?.exchange)}-${String(row?.market_slug || '').trim()}-${String(row?.outcome_index ?? '').trim()}-${String(row?.token_id || row?.raw_asset_id || '').trim()}`

const normalizeOptions = (rows = []) =>
  (Array.isArray(rows) ? rows : [])
    .map((row) => ({
      ...row,
      provider_id: normalizeProviderId(row?.provider_id || row?.providerId || row?.exchange),
      _picker_key: normalizeOptionKey(row),
    }))
    .filter((row) => row._picker_key)

const normalizeConfirmedOption = (option) => {
  if (!option || typeof option !== 'object') return null
  const tokenId = String(
    option.token_id ||
      option.raw_asset_id ||
      option.rawAssetId ||
      option.selectedTokenId ||
      option.selected_token_id ||
      option.tokenId ||
      '',
  ).trim()
  if (!tokenId) return null
  return normalizeOptions([{ ...option, token_id: tokenId }])[0] || null
}

const resolveConfirmedOptionTitle = (option) =>
  String(
    option?.market_question ||
      option?.marketQuestion ||
      option?.event_title ||
      option?.eventTitle ||
      option?.title ||
      option?.market_label_display ||
      option?.marketLabelDisplay ||
      '',
  ).trim()

const syncConfirmedOption = (option) => {
  const nextOption = normalizeConfirmedOption(option)
  if (!nextOption) {
    clearSelection()
    if (!parsedOptions.value.length) parsedProviderId.value = 'polymarket'
    return
  }

  const nextKey = nextOption._picker_key
  confirmedOptionState.value = nextOption
  parsedProviderId.value = normalizeProviderId(nextOption.provider_id || nextOption.providerId || nextOption.exchange)
  if (!parsedOptions.value.some((item) => item._picker_key === nextKey)) {
    parsedOptions.value = [nextOption]
  }
  const nextTitle = resolveConfirmedOptionTitle(option || nextOption)
  if (nextTitle && parsedTitle.value !== nextTitle) {
    parsedTitle.value = nextTitle
  }
  closeDropdown()
}

const setParsedResult = (payload) => {
  parsedTitle.value = String(payload?.title || '').trim()
  parsedProviderId.value = normalizeProviderId(payload?.providerId || payload?.provider_id)
  parsedOptions.value = normalizeOptions(payload?.options)
  isOpen.value = parsedOptions.value.length > 0
  emit('parsed', {
    title: parsedTitle.value,
    options: parsedOptions.value,
    identifierMode: String(payload?.identifierMode || '').trim().toUpperCase(),
    normalizedInput: String(payload?.normalizedInput || '').trim(),
    providerId: parsedProviderId.value,
    provider_id: parsedProviderId.value,
  })
}

const resolveHyperliquidEnvironment = (rawInput) => {
  const fromInput = resolveHyperliquidEnvironmentFromInput(rawInput)
  if (fromInput) return fromInput
  const accountText = String(props.selectedAccount || '').trim().toLowerCase()
  if (accountText.includes('test') || accountText.includes('demo') || accountText.includes('模拟')) {
    return 'testnet'
  }
  return 'mainnet'
}

const loadHyperliquidParsedResult = async (rawInput) => {
  const normalizedInput =
    normalizeHyperliquidLink(rawInput) || normalizeHyperliquidRawAssetId(rawInput) || String(rawInput || '').trim()
  const environment = resolveHyperliquidEnvironment(normalizedInput)
  const res = await api.get('/pm/hyperliquid/outcome-meta', {
    params: { environment },
    timeout: 15000,
  })
  const rows = buildHyperliquidOutcomeRows(res?.data, environment, t)
  const matchResult = matchHyperliquidRowsFromInput({
    rawValue: normalizedInput,
    rows,
    environment,
    t,
  })
  if (matchResult.error || matchResult.rows.length <= 0) {
    throw new Error(matchResult.error || t('ui.app.text.utility_tool_pm_token_parser_hl_no_match'))
  }
  const options = normalizeHyperliquidPickerOptions(matchResult.rows)
  const rawAssetId = String(matchResult.rawAssetId || parseHyperliquidIdentifierInput(normalizedInput).rawAssetId || '').trim()
  return {
    title: buildHyperliquidMarketTitle(options),
    options,
    identifierMode: rawAssetId ? 'RAW_ASSET_ID' : 'URL',
    normalizedInput,
    providerId: 'hyperliquid',
    rawAssetId,
  }
}

const loadPolymarketParsedResult = async (rawInput) => {
  const normalized = normalizePolymarketMarketInput(rawInput)
  if (!normalized) {
    throw new Error(t('ui.app.text.prediction_markets_invalid_specific_market_link'))
  }
  const identifierMode = getPolymarketIdentifierMode(normalized)
  const res = await api.get('/pm/parse-token-ids', {
    params: { event_identifier: normalized },
    timeout: POLYMARKET_IDENTIFIER_PICKER_PARSE_TIMEOUT_MS,
  })
  return {
    title: res?.data?.event_title || '',
    options: Array.isArray(res?.data?.items) ? res.data.items : [],
    identifierMode,
    normalizedInput: normalized,
    providerId: 'polymarket',
  }
}

const loadParsedResultByInput = async (rawInput) => {
  const rawText = String(rawInput || '').trim()
  if (isHyperliquidLink(rawText)) return loadHyperliquidParsedResult(rawText)
  if (isPolymarketLink(rawText)) return loadPolymarketParsedResult(rawText)
  if (/^\d+$/.test(rawText)) {
    const preferPolymarket = rawText.length > 10
    const loaders = preferPolymarket
      ? [loadPolymarketParsedResult, loadHyperliquidParsedResult]
      : [loadHyperliquidParsedResult, loadPolymarketParsedResult]
    let lastError = null
    for (const loader of loaders) {
      try {
        return await loader(rawText)
      } catch (error) {
        lastError = error
      }
    }
    throw lastError || new Error(t('ui.app.text.prediction_markets_invalid_specific_market_link'))
  }
  return loadPolymarketParsedResult(rawText)
}

const handleGo = async () => {
  if (isParsing.value || props.disabled) return
  const rawInput = normalizedValue.value
  if (!rawInput) {
    emit('parse-error', t('ui.app.text.prediction_markets_invalid_specific_market_link'))
    return
  }

  const hadSelectionState = Boolean(parsedTitle.value || parsedOptions.value.length || confirmedOptionState.value)
  parsedTitle.value = ''
  parsedOptions.value = []
  parsedProviderId.value = 'polymarket'
  clearSelection()
  if (hadSelectionState) emit('cleared')
  isParsing.value = true
  startParsingDots()
  const currentSeq = ++parseSeq
  try {
    const parsedResult = await loadParsedResultByInput(rawInput)
    if (currentSeq !== parseSeq) return
    clearSelection()
    setParsedResult(parsedResult)
    const identifierMode = String(parsedResult.identifierMode || '').trim().toUpperCase()
    const normalizedInput = String(parsedResult.normalizedInput || '').trim()
    const firstGoKey = `${normalizeProviderId(parsedResult.providerId)}:${normalizedInput}`
    const shouldAutoConfirmTokenId =
      ['TOKEN_ID', 'RAW_ASSET_ID'].includes(identifierMode) &&
      tokenIdFirstGoConsumedInput.value !== firstGoKey
    if (['TOKEN_ID', 'RAW_ASSET_ID'].includes(identifierMode)) {
      tokenIdFirstGoConsumedInput.value = firstGoKey
      if (shouldAutoConfirmTokenId) {
        const exactOption =
          parsedOptions.value.find((item) => String(item?.token_id || item?.raw_asset_id || '').trim() === normalizedInput) || null
        if (exactOption) {
          confirmedOptionState.value = exactOption
          closeDropdown()
          emit('selected', exactOption)
        }
      }
    } else {
      tokenIdFirstGoConsumedInput.value = ''
    }
  } catch (error) {
    if (currentSeq !== parseSeq) return
    parsedTitle.value = ''
    parsedOptions.value = []
    parsedProviderId.value = 'polymarket'
    closeDropdown()
    emit(
      'parse-error',
      String(error?.response?.data?.detail || error?.message || t('ui.app.text.prediction_markets_invalid_specific_market_link')),
    )
  } finally {
    if (currentSeq === parseSeq) {
      isParsing.value = false
      stopParsingDots()
    }
  }
}

const handleSelectOption = (option) => {
  const picked = parsedOptions.value.find((item) => item._picker_key === option?._picker_key) || null
  if (!picked) return
  confirmedOptionState.value = picked
  parsedProviderId.value = normalizeProviderId(picked.provider_id || picked.providerId || picked.exchange)
  closeDropdown()
  emit('selected', picked)
}

const handleInput = () => {
  const hadSelectionState = Boolean(parsedTitle.value || parsedOptions.value.length || confirmedOptionState.value)
  parsedTitle.value = ''
  parsedOptions.value = []
  parsedProviderId.value = 'polymarket'
  clearSelection()
  tokenIdFirstGoConsumedInput.value = ''
  if (hadSelectionState) emit('cleared')
  closeDropdown()
}

const resolveOutcomeTone = (option) =>
  Number(option?.outcome_index ?? 0) === 1 ? 'no' : 'yes'

const handleGlobalPointerDown = (event) => {
  if (!isOpen.value) return
  const root = rootRef.value
  if (root?.contains?.(event.target)) return
  closeDropdown()
}

watch(
  () => normalizedValue.value,
  (nextValue, prevValue) => {
    if (nextValue === prevValue) return
    parsedTitle.value = ''
    parsedOptions.value = []
    parsedProviderId.value = 'polymarket'
    clearSelection()
    tokenIdFirstGoConsumedInput.value = ''
    closeDropdown()
    syncConfirmedOption(props.confirmedOption)
  },
)

watch(
  () => props.confirmedOption,
  (nextOption) => {
    syncConfirmedOption(nextOption)
  },
  { deep: true, immediate: true },
)

onMounted(() => {
  if (typeof window !== 'undefined') {
    window.addEventListener('pointerdown', handleGlobalPointerDown, true)
  }
})

onBeforeUnmount(() => {
  stopParsingDots()
  if (typeof window !== 'undefined') {
    window.removeEventListener('pointerdown', handleGlobalPointerDown, true)
  }
})
</script>

<template>
  <div
    ref="rootRef"
    class="pm-identifier-picker"
    :class="{
      'is-confirmed': isConfirmed,
      'is-disabled': disabled,
      'is-provider-hyperliquid': activeProviderId === 'hyperliquid',
      'is-provider-polymarket': activeProviderId === 'polymarket',
    }"
  >
    <div class="pm-identifier-picker__label-row">
      <label
        class="pm-identifier-picker__label"
        :class="{ 'pm-identifier-picker__label--resolved': Boolean(parsedTitle) }"
        :title="displayHeadingText"
      >
        {{ displayHeadingText }}
      </label>
      <div class="pm-identifier-picker__label-actions">
        <slot name="label-actions" :refresh="handleGo" :refreshing="isParsing" :can-refresh="Boolean(normalizedValue)" />
      </div>
    </div>

    <div class="pm-identifier-picker__input-row">
      <div class="pm-identifier-picker__input-shell">
        <span v-if="isConfirmed" class="pm-identifier-picker__badge" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none">
            <path
              fill-rule="evenodd"
              clip-rule="evenodd"
              d="M10.5936 2.31883C11.483 1.89372 12.517 1.89372 13.4064 2.31883C13.7928 2.50351 14.1468 2.80551 14.6371 3.22367C14.6625 3.24538 14.6884 3.2674 14.7146 3.28973C14.9526 3.49262 15.0276 3.555 15.1035 3.60585C15.2965 3.73519 15.5132 3.82495 15.7411 3.86995C15.8307 3.88764 15.9278 3.89654 16.2396 3.92143C16.2739 3.92417 16.3078 3.92685 16.3411 3.92949C16.9834 3.98046 17.4473 4.01727 17.8511 4.15991C18.7807 4.48822 19.5118 5.21935 19.8401 6.14885C19.9827 6.55267 20.0195 7.01656 20.0705 7.6589C20.0732 7.69224 20.0758 7.72607 20.0786 7.76039C20.1035 8.0722 20.1124 8.16933 20.1301 8.25894C20.175 8.48684 20.2648 8.70355 20.3941 8.89652C20.445 8.97239 20.5074 9.04737 20.7103 9.28545C20.7326 9.31166 20.7546 9.33748 20.7763 9.36293C21.1945 9.85316 21.4965 10.2072 21.6812 10.5936C22.1063 11.483 22.1063 12.517 21.6812 13.4064C21.4965 13.7928 21.1945 14.1468 20.7763 14.6371C20.7546 14.6625 20.7326 14.6883 20.7103 14.7146C20.5074 14.9526 20.445 15.0276 20.3941 15.1035C20.2648 15.2965 20.175 15.5132 20.1301 15.7411C20.1124 15.8307 20.1035 15.9278 20.0786 16.2396C20.0758 16.2739 20.0732 16.3078 20.0705 16.3411C20.0195 16.9834 19.9827 17.4473 19.8401 17.8511C19.5118 18.7807 18.7807 19.5118 17.8511 19.8401C17.4473 19.9827 16.9834 20.0195 16.3411 20.0705C16.3078 20.0732 16.2739 20.0758 16.2396 20.0786C15.9278 20.1035 15.8307 20.1124 15.7411 20.1301C15.5132 20.175 15.2965 20.2648 15.1035 20.3941C15.0276 20.445 14.9526 20.5074 14.7146 20.7103C14.6883 20.7326 14.6625 20.7546 14.6371 20.7763C14.1468 21.1945 13.7928 21.4965 13.4064 21.6812C12.517 22.1063 11.483 22.1063 10.5936 21.6812C10.2072 21.4965 9.85315 21.1945 9.3629 20.7763C9.33746 20.7546 9.31165 20.7326 9.28545 20.7103C9.04736 20.5074 8.97239 20.445 8.89652 20.3941C8.70355 20.2648 8.48684 20.175 8.25894 20.1301C8.16933 20.1124 8.0722 20.1035 7.76039 20.0786C7.72607 20.0758 7.69225 20.0732 7.6589 20.0705C7.01656 20.0195 6.55267 19.9827 6.14885 19.8401C5.21935 19.5118 4.48822 18.7807 4.15991 17.8511C4.01727 17.4473 3.98046 16.9834 3.92949 16.3411C3.92685 16.3078 3.92417 16.2739 3.92143 16.2396C3.89654 15.9278 3.88764 15.8307 3.86995 15.7411C3.82495 15.5132 3.73519 15.2965 3.60585 15.1035C3.555 15.0276 3.49262 14.9526 3.28973 14.7146C3.2674 14.6884 3.24538 14.6625 3.22368 14.6371C2.80551 14.1469 2.50351 13.7928 2.31883 13.4064C1.89372 12.517 1.89372 11.483 2.31883 10.5936C2.50351 10.2072 2.80551 9.85315 3.22367 9.36291C3.24537 9.33747 3.26739 9.31165 3.28973 9.28545C3.49262 9.04736 3.555 8.97239 3.60585 8.89652C3.73519 8.70355 3.82495 8.48684 3.86995 8.25894C3.88764 8.16933 3.89654 8.0722 3.92143 7.76039C3.92417 7.72607 3.92685 7.69225 3.92949 7.6589C3.98046 7.01657 4.01727 6.55267 4.15991 6.14885C4.48822 5.21935 5.21935 4.48822 6.14885 4.15991C6.55267 4.01727 7.01657 3.98046 7.6589 3.92949C7.69225 3.92685 7.72607 3.92417 7.76039 3.92143C8.0722 3.89654 8.16933 3.88764 8.25894 3.86995C8.48684 3.82495 8.70355 3.73519 8.89652 3.60585C8.97239 3.555 9.04736 3.49262 9.28545 3.28973C9.31165 3.26739 9.33746 3.24538 9.36291 3.22367C9.85315 2.80551 10.2072 2.50351 10.5936 2.31883ZM12.7573 3.6769C12.2784 3.44799 11.7216 3.44799 11.2427 3.6769C11.0576 3.76539 10.8624 3.92352 10.2618 4.43537C10.2519 4.44378 10.2422 4.45207 10.2326 4.46026C10.0354 4.6283 9.89156 4.75097 9.73456 4.8562C9.37619 5.09639 8.97373 5.2631 8.55048 5.34666C8.36505 5.38327 8.17657 5.39827 7.91837 5.41883C7.90579 5.41983 7.89304 5.42084 7.88012 5.42187C7.09348 5.48465 6.84366 5.51084 6.65016 5.57919C6.14966 5.75597 5.75597 6.14966 5.57919 6.65016C5.51084 6.84366 5.48465 7.09348 5.42187 7.88012C5.42084 7.89304 5.41983 7.90579 5.41883 7.91837C5.39827 8.17657 5.38327 8.36505 5.34666 8.55048C5.2631 8.97373 5.09639 9.37619 4.8562 9.73456C4.75097 9.89156 4.6283 10.0354 4.46025 10.2326C4.45207 10.2422 4.44377 10.2519 4.43537 10.2618C3.92352 10.8624 3.76539 11.0576 3.6769 11.2427C3.44799 11.7216 3.44799 12.2784 3.6769 12.7573C3.76539 12.9424 3.92352 13.1376 4.43537 13.7382C4.44378 13.7481 4.45207 13.7578 4.46026 13.7674C4.6283 13.9646 4.75097 14.1084 4.8562 14.2654C5.09639 14.6238 5.2631 15.0263 5.34666 15.4495C5.38327 15.6349 5.39827 15.8234 5.41883 16.0816C5.41983 16.0942 5.42084 16.107 5.42187 16.1199C5.48465 16.9065 5.51084 17.1563 5.57919 17.3498C5.75597 17.8503 6.14966 18.244 6.65016 18.4208C6.84366 18.4892 7.09348 18.5154 7.88012 18.5781L7.91836 18.5812C8.17658 18.6017 8.36506 18.6167 8.55048 18.6533C8.97373 18.7369 9.37619 18.9036 9.73456 19.1438C9.89156 19.249 10.0354 19.3717 10.2326 19.5397L10.2618 19.5646C10.8624 20.0765 11.0576 20.2346 11.2427 20.3231C11.7216 20.552 12.2784 20.552 12.7573 20.3231C12.9424 20.2346 13.1376 20.0765 13.7382 19.5646L13.7675 19.5397C13.9646 19.3717 14.1084 19.249 14.2654 19.1438C14.6238 18.9036 15.0263 18.7369 15.4495 18.6533C15.6349 18.6167 15.8234 18.6017 16.0816 18.5812L16.1199 18.5781C16.9065 18.5154 17.1563 18.4892 17.3498 18.4208C17.8503 18.244 18.244 17.8503 18.4208 17.3498C18.4892 17.1563 18.5154 16.9065 18.5781 16.1199L18.5812 16.0816C18.6017 15.8234 18.6167 15.6349 18.6533 15.4495C18.7369 15.0263 18.9036 14.6238 19.1438 14.2654C19.249 14.1084 19.3717 13.9646 19.5397 13.7675L19.5646 13.7382C20.0765 13.1376 20.2346 12.9424 20.3231 12.7573C20.552 12.2784 20.552 11.7216 20.3231 11.2427C20.2346 11.0576 20.0765 10.8624 19.5646 10.2618L19.5397 10.2325C19.3717 10.0354 19.249 9.89155 19.1438 9.73456C18.9036 9.37619 18.7369 8.97373 18.6533 8.55048C18.6167 8.36505 18.6017 8.17658 18.5812 7.91836L18.5781 7.88012C18.5154 7.09348 18.4892 6.84366 18.4208 6.65016C18.244 6.14966 17.8503 5.75597 17.3498 5.57919C17.1563 5.51084 16.9065 5.48465 16.1199 5.42187C16.107 5.42084 16.0942 5.41983 16.0816 5.41883C15.8234 5.39827 15.6349 5.38327 15.4495 5.34666C15.0263 5.2631 14.6238 5.09639 14.2654 4.8562C14.1084 4.75097 13.9646 4.6283 13.7674 4.46025C13.7578 4.45207 13.7481 4.44377 13.7382 4.43537C13.1376 3.92352 12.9424 3.76539 12.7573 3.6769ZM16.0443 8.95913C16.3383 9.25304 16.3383 9.72957 16.0443 10.0235L11.027 15.0409C10.733 15.3348 10.2565 15.3348 9.96261 15.0409L7.95565 13.0339C7.66174 12.74 7.66174 12.2635 7.95565 11.9696C8.24957 11.6757 8.72609 11.6757 9.02 11.9696L10.4948 13.4443L14.98 8.95913C15.2739 8.66522 15.7504 8.66522 16.0443 8.95913Z"
              stroke="currentColor"
              stroke-width="1.6"
              stroke-linecap="round"
              stroke-linejoin="round"
            />
          </svg>
        </span>
        <input
          v-model="inputValue"
          class="pm-identifier-picker__input"
          autocomplete="off"
          :disabled="disabled || isParsing"
          :placeholder="inputPlaceholder"
          @input="handleInput"
          @keydown.enter.prevent
        />
        <button
          type="button"
          class="input-text-action pm-identifier-picker__go-btn"
          :class="{ 'add-slot-hint-anchor': shouldShowGoAttention }"
          :disabled="disabled || isParsing"
          @click="handleGo"
        >
          <span v-if="shouldShowGoAttention" class="exclamation-icon">!</span>
          <span v-if="isParsing" class="pm-identifier-picker__loading-dots" aria-label="loading">
            <span
              v-for="dotIndex in 3"
              :key="dotIndex"
              class="pm-identifier-picker__loading-dot"
              :class="{ 'is-visible': dotIndex <= parsingDotCount }"
            >.</span>
          </span>
          <template v-else>GO</template>
        </button>
      </div>
    </div>

    <div
      v-if="isOpen && parsedOptions.length"
      class="pm-identifier-picker__dropdown"
      :class="{ 'pm-identifier-picker__dropdown--hyperliquid': activeProviderId === 'hyperliquid' }"
    >
      <button
        v-for="option in parsedOptions"
        :key="option._picker_key"
        type="button"
        class="pm-identifier-picker__option"
        v-option-title
        :class="[
          { 'is-active': confirmedOptionState?._picker_key === option._picker_key },
          `pm-identifier-picker__option--${resolveOutcomeTone(option)}`,
        ]"
        @click="handleSelectOption(option)"
      >
        <span class="pm-identifier-picker__option-market">
          {{ option.market_label_display || option.market_question || '--' }}
        </span>
        <span class="pm-identifier-picker__option-outcome">
          {{ option.outcome_label_display || option.outcome_label_raw || '--' }}
        </span>
      </button>
    </div>
  </div>
</template>

<style scoped>
.pm-identifier-picker {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 0;
}

.pm-identifier-picker__label-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  height: 14px;
  margin-bottom: 6px;
}

.pm-identifier-picker__label-actions {
  display: inline-flex;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  flex: 0 0 auto;
  min-width: 0;
}

:is(.form-row, .strat-form-row) .pm-identifier-picker__label-actions {
  align-self: end;
  margin-bottom: 2px;
}

.pm-identifier-picker__label-actions :deep(.info-icon-wrapper),
.pm-identifier-picker__label-actions :deep(.refresh-btn) {
  flex: 0 0 auto;
}

.pm-identifier-picker__label-actions :deep(.refresh-btn--inline) {
  position: static;
}

.pm-identifier-picker__label-actions :deep(.info-icon-wrapper) {
  margin-left: 0;
}

.pm-identifier-picker__label-actions :deep(.refresh-btn--inline svg) {
  display: block;
}

.pm-identifier-picker__label {
  color: var(--text-secondary);
  font-size: 12px;
  font-weight: 400;
  margin: 0;
  line-height: 1;
  display: block;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.pm-identifier-picker__label--resolved {
  color: #fff;
}

.pm-identifier-picker__input-row {
  display: block;
  width: 100%;
}

.pm-identifier-picker__input-shell {
  position: relative;
  display: flex;
  align-items: center;
  min-width: 0;
  height: 40px;
  border: 1px solid var(--border-color);
  border-radius: 4px;
  background: var(--bg-input);
  transition: border-color 0.2s ease;
}

.pm-identifier-picker.is-confirmed .pm-identifier-picker__input-shell {
  --pm-confirmed-badge-offset: 8px;
  --pm-confirmed-badge-size: 17px;
}

.pm-identifier-picker__input-shell:focus-within {
  border-color: rgba(255, 255, 255, 0.18);
}

.pm-identifier-picker.is-disabled .pm-identifier-picker__input-shell {
  background: var(--bg-segment);
  border-color: var(--border-color);
  cursor: not-allowed;
  opacity: 0.6;
}

.pm-identifier-picker.is-disabled .pm-identifier-picker__input-shell:focus-within {
  background: var(--bg-segment);
  border-color: var(--border-color);
}

.pm-identifier-picker.is-disabled .pm-identifier-picker__input-shell * {
  cursor: not-allowed !important;
}

.pm-identifier-picker__input {
  width: 100%;
  min-width: 0;
  height: 100%;
  border: 0;
  outline: 0;
  background: transparent;
  color: var(--text-primary);
  font-size: 13px;
  padding: 0 40px 0 12px;
  transition: padding-left 0.18s ease;
}

.pm-identifier-picker.is-confirmed .pm-identifier-picker__input {
  padding-left: 32px;
  padding-right: 40px;
}

.pm-identifier-picker.is-disabled .pm-identifier-picker__input {
  color: var(--text-secondary);
  -webkit-text-fill-color: var(--text-secondary);
}

.pm-identifier-picker__badge {
  position: absolute;
  left: var(--pm-confirmed-badge-offset, 12px);
  top: 50%;
  width: var(--pm-confirmed-badge-size, 17px);
  height: var(--pm-confirmed-badge-size, 17px);
  transform: translateY(-50%);
  color: var(--pm-confirmed-badge-color, #7e8795);
  pointer-events: none;
}

.pm-identifier-picker__badge svg {
  display: block;
  width: 100%;
  height: 100%;
}

.pm-identifier-picker__go-btn {
  position: absolute;
  top: 50%;
  right: 12px;
  min-width: 0;
  height: auto;
  padding: 0;
  border: 0;
  background: transparent;
  box-shadow: none;
  font-size: 12px;
  letter-spacing: 0.02em;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  white-space: nowrap;
  transform: translateY(-50%);
  transition:
    color 0.16s ease,
    transform 0.14s ease;
}

.pm-identifier-picker__go-btn:hover {
  color: var(--accent-gold);
}

.pm-identifier-picker__go-btn:active {
  transform: translateY(calc(-50% + 1px));
}

.pm-identifier-picker__go-btn:disabled {
  cursor: not-allowed;
  opacity: 0.72;
}

.pm-identifier-picker__loading-dots {
  display: inline-grid;
  grid-template-columns: repeat(3, 0.35em);
  justify-content: start;
  width: 1.05em;
  color: currentColor;
  text-align: left;
}

.pm-identifier-picker__loading-dot {
  display: inline-block;
  width: 0.35em;
  opacity: 0;
}

.pm-identifier-picker__loading-dot.is-visible {
  opacity: 1;
}

.pm-identifier-picker__dropdown {
  position: absolute;
  top: calc(100% + 4px);
  left: 0;
  right: 0;
  z-index: 260;
  display: flex;
  flex-direction: column;
  gap: 4px;
  width: 100%;
  max-height: min(340px, 48vh);
  overflow-y: auto;
  padding: 6px;
  border: 1px solid var(--border-color);
  border-radius: 6px;
  background: var(--bg-card);
  box-shadow: 0 10px 28px rgba(0, 0, 0, 0.28);
  scrollbar-width: thin;
  scrollbar-color: var(--text-tertiary) transparent;
}

.pm-identifier-picker__dropdown--hyperliquid {
  border-color: color-mix(in srgb, var(--accent-green) 34%, var(--border-color));
  background:
    linear-gradient(
      180deg,
      color-mix(in srgb, var(--accent-green) 10%, var(--bg-card)) 0%,
      var(--bg-card) 100%
    );
  box-shadow: 0 12px 30px rgba(0, 0, 0, 0.34);
}

.pm-identifier-picker__dropdown::-webkit-scrollbar {
  width: 4px;
}

.pm-identifier-picker__dropdown::-webkit-scrollbar-track {
  background: transparent;
}

.pm-identifier-picker__dropdown::-webkit-scrollbar-thumb {
  background-color: var(--text-tertiary);
  border-radius: 4px;
}

.pm-identifier-picker__dropdown::-webkit-scrollbar-thumb:hover {
  background-color: var(--text-secondary);
}

.pm-identifier-picker__option {
  display: grid;
  grid-template-columns: minmax(0, 5fr) minmax(0, 2fr);
  gap: 4px;
  align-items: stretch;
  width: 100%;
  padding: 4px 6px;
  border: 1px solid transparent;
  border-radius: 4px;
  background: var(--bg-input);
  color: var(--text-primary);
  text-align: left;
  cursor: pointer;
  transition:
    border-color 0.16s ease,
    background-color 0.16s ease,
    color 0.16s ease,
    transform 0.14s ease;
}

.pm-identifier-picker__option:hover {
  border-color: rgba(255, 255, 255, 0.12);
  background: var(--bg-input);
}

.pm-identifier-picker__option.is-active {
  border-color: rgba(255, 255, 255, 0.16);
  background: var(--bg-input);
}

.pm-identifier-picker__option-market,
.pm-identifier-picker__option-outcome {
  display: flex;
  align-items: flex-start;
  min-width: 0;
  height: 100%;
  white-space: normal;
  word-break: break-word;
  line-height: 1.3;
  font-size: 12px;
  padding: 8px 10px;
  border-radius: 6px;
  position: relative;
  transition: background-color 0.16s ease;
}

.pm-identifier-picker__option-market {
  color: var(--text-primary);
  font-weight: 600;
  padding-right: 10px;
}

.pm-identifier-picker__option-outcome {
  color: var(--text-secondary);
  justify-content: flex-end;
  text-align: right;
  padding-left: 10px;
}

.pm-identifier-picker__option:hover .pm-identifier-picker__option-market,
.pm-identifier-picker__option:hover .pm-identifier-picker__option-outcome,
.pm-identifier-picker__option.is-active .pm-identifier-picker__option-market,
.pm-identifier-picker__option.is-active .pm-identifier-picker__option-outcome {
  background: var(--pm-option-hover-card-bg, var(--bg-segment));
}

.pm-identifier-picker__option--yes .pm-identifier-picker__option-outcome {
  color: var(--accent-blue-base);
}

.pm-identifier-picker__option--no .pm-identifier-picker__option-outcome {
  color: var(--accent-orange-base);
}

.pm-identifier-picker.is-provider-hyperliquid {
  --pm-confirmed-badge-color: var(--accent-green);
}

.pm-identifier-picker.is-provider-hyperliquid .pm-identifier-picker__input-shell:focus-within {
  border-color: color-mix(in srgb, var(--accent-green) 45%, var(--border-color));
}

.pm-identifier-picker.is-provider-hyperliquid .pm-identifier-picker__option {
  border-color: var(--pm-hl-option-border, rgba(80, 94, 87, 0.9));
  border-radius: 8px;
  background: var(--pm-hl-option-bg, rgba(16, 20, 18, 0.92));
}

.pm-identifier-picker.is-provider-hyperliquid .pm-identifier-picker__option:hover,
.pm-identifier-picker.is-provider-hyperliquid .pm-identifier-picker__option.is-active {
  border-color: var(--pm-hl-option-hover-border, rgba(119, 226, 166, 0.6));
  background: var(--pm-hl-option-bg, rgba(16, 20, 18, 0.92));
}

.pm-identifier-picker.is-provider-hyperliquid .pm-identifier-picker__option--yes .pm-identifier-picker__option-outcome {
  color: var(--accent-blue-base);
}

[data-theme='dark'] .pm-identifier-picker,
[data-theme='hyperliquid'] .pm-identifier-picker {
  --pm-option-hover-card-bg: rgba(10, 12, 16, 0.88);
  --pm-confirmed-badge-color: #8b94a2;
}

[data-theme='light'] .pm-identifier-picker {
  --pm-option-hover-card-bg: #e9edf2;
  --pm-confirmed-badge-color: #8f98a6;
}

[data-theme='dark'] .pm-identifier-picker.is-provider-hyperliquid,
[data-theme='hyperliquid'] .pm-identifier-picker.is-provider-hyperliquid {
  --pm-hl-option-border: rgba(80, 94, 87, 0.9);
  --pm-hl-option-bg: rgba(16, 20, 18, 0.92);
  --pm-hl-option-hover-border: rgba(119, 226, 166, 0.6);
  --pm-option-hover-card-bg: color-mix(in srgb, var(--spot-symbol-green) 15%, rgb(27, 36, 41) 85%);
}

[data-theme='light'] .pm-identifier-picker.is-provider-hyperliquid {
  --pm-hl-option-border: rgba(95, 113, 105, 0.58);
  --pm-hl-option-bg: color-mix(in srgb, var(--spot-symbol-green) 3%, #ffffff 97%);
  --pm-hl-option-hover-border: rgba(63, 153, 105, 0.55);
  --pm-option-hover-card-bg: color-mix(in srgb, var(--spot-symbol-green) 10%, #eef5f1 90%);
}
</style>
