import { reactive, toRefs } from 'vue'
import api from '@/services/api/client'

export const POLYMARKET_TOKEN_PARSE_TIMEOUT_MS = 30000

const parseState = reactive({
  requestSeq: 0,
  isLoading: false,
  parsedEventTitle: '',
  parsedRows: [],
  parsedInputTokenId: '',
  errorMessage: '',
})

const normalizeText = (value) => String(value ?? '').trim()

export const clearPolymarketParseResult = () => {
  parseState.parsedEventTitle = ''
  parseState.parsedRows = []
  parseState.parsedInputTokenId = ''
  parseState.errorMessage = ''
}

export const startPolymarketTokenParse = async ({ input, identifierMode } = {}) => {
  const normalized = normalizeText(input)
  const currentSeq = parseState.requestSeq + 1
  parseState.requestSeq = currentSeq
  parseState.isLoading = true
  clearPolymarketParseResult()

  try {
    const res = await api.get('/pm/parse-token-ids', {
      params: {
        event_identifier: normalized,
      },
      timeout: POLYMARKET_TOKEN_PARSE_TIMEOUT_MS,
    })
    if (currentSeq !== parseState.requestSeq) {
      return { stale: true, rows: [] }
    }

    const rows = Array.isArray(res?.data?.items) ? res.data.items : []
    parseState.parsedEventTitle = normalizeText(res?.data?.event_title)
    parseState.parsedRows = rows
    parseState.parsedInputTokenId = identifierMode === 'TOKEN_ID' ? normalized : ''
    return { stale: false, rows }
  } catch (error) {
    if (currentSeq !== parseState.requestSeq) {
      return { stale: true, rows: [] }
    }
    clearPolymarketParseResult()
    parseState.errorMessage = String(error?.response?.data?.detail || error?.message || '')
    throw error
  } finally {
    if (currentSeq === parseState.requestSeq) {
      parseState.isLoading = false
    }
  }
}

export const usePolymarketTokenParserTask = () => ({
  ...toRefs(parseState),
  clearPolymarketParseResult,
  startPolymarketTokenParse,
})
