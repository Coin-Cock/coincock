export const SCALED_SEGMENT_PARAM_MODE = Object.freeze({
  GENERIC_TRIGGER: 'GENERIC_TRIGGER',
  LIMIT_PRICE: 'LIMIT_PRICE',
  COND_LIMIT_PRICE: 'COND_LIMIT_PRICE',
  BE_ROI: 'BE_ROI',
  WICK_OFFSET: 'WICK_OFFSET',
})

export const SCALED_SMART_ALGORITHM = Object.freeze({
  A_MIN_NOTIONAL_PLUS_STEP: 'A_MIN_NOTIONAL_PLUS_STEP',
  B_STEP_ONLY: 'B_STEP_ONLY',
  C_MIN_SIZE_PLUS_STEP: 'C_MIN_SIZE_PLUS_STEP',
  UNSUPPORTED: 'UNSUPPORTED',
})

const normalizeScaledExchangeId = (value) =>
  String(value || '')
    .trim()
    .toLowerCase()

const normalizeScaledPredictionMarketProviderId = (value) => {
  const normalized = String(value || '')
    .trim()
    .toLowerCase()
  if (normalized === 'hyperliquid' || normalized === 'hl') return 'hyperliquid'
  if (normalized === 'polymarket' || normalized === 'poly') return 'polymarket'
  return ''
}

export const normalizeScaledSegmentMode = (value) => {
  const normalized = String(value || '')
    .trim()
    .toUpperCase()
  return Object.values(SCALED_SEGMENT_PARAM_MODE).includes(normalized)
    ? normalized
    : SCALED_SEGMENT_PARAM_MODE.GENERIC_TRIGGER
}

export const normalizeScaledMarketType = (value) => {
  const normalized = String(value || '')
    .trim()
    .toUpperCase()
  if (normalized === 'PM' || normalized === 'PREDICTION_MARKET') return 'PM'
  if (normalized === 'SPOT' || normalized === 'CASH') return 'SPOT'
  if (['FUTURES', 'FUTURE', 'SWAP', 'PERP', 'PERPETUAL', 'CONTRACT'].includes(normalized)) {
    return 'FUTURES'
  }
  return 'FUTURES'
}

export const normalizeScaledFuturesAction = (value) =>
  String(value || '')
    .trim()
    .toUpperCase() === 'CLOSE'
    ? 'CLOSE'
    : 'OPEN'

const buildScaledRuleProfile = ({
  algorithm,
  supported,
  showFuturesActionControl = false,
  lockFuturesAction = false,
  forcedFuturesAction = '',
}) => ({
  algorithm,
  supported,
  showFuturesActionControl,
  lockFuturesAction,
  forcedFuturesAction,
  usesStep: algorithm !== SCALED_SMART_ALGORITHM.UNSUPPORTED,
  usesMinNotional: algorithm === SCALED_SMART_ALGORITHM.A_MIN_NOTIONAL_PLUS_STEP,
  usesMinSize: algorithm === SCALED_SMART_ALGORITHM.C_MIN_SIZE_PLUS_STEP,
})

export const resolveScaledSmartRuleProfile = ({
  exchangeId,
  marketType,
  futuresAction,
  segmentParamMode,
  predictionMarketProviderId,
} = {}) => {
  const exchange = normalizeScaledExchangeId(exchangeId)
  const market = normalizeScaledMarketType(marketType)
  const action = normalizeScaledFuturesAction(futuresAction)
  const segment = normalizeScaledSegmentMode(segmentParamMode)
  const pmProvider = normalizeScaledPredictionMarketProviderId(predictionMarketProviderId)

  if (segment === SCALED_SEGMENT_PARAM_MODE.WICK_OFFSET) {
    return buildScaledRuleProfile({
      algorithm: SCALED_SMART_ALGORITHM.UNSUPPORTED,
      supported: false,
    })
  }

  if (market === 'PM' && pmProvider !== 'hyperliquid') {
    return buildScaledRuleProfile({
      algorithm: SCALED_SMART_ALGORITHM.UNSUPPORTED,
      supported: false,
    })
  }

  if (market === 'PM') {
    return buildScaledRuleProfile({
      algorithm: SCALED_SMART_ALGORITHM.A_MIN_NOTIONAL_PLUS_STEP,
      supported: true,
    })
  }

  if (market === 'FUTURES') {
    if (segment === SCALED_SEGMENT_PARAM_MODE.BE_ROI) {
      return buildScaledRuleProfile({
        algorithm: SCALED_SMART_ALGORITHM.B_STEP_ONLY,
        supported: true,
        showFuturesActionControl: true,
        lockFuturesAction: true,
        forcedFuturesAction: 'CLOSE',
      })
    }

    if (action === 'CLOSE') {
      return buildScaledRuleProfile({
        algorithm: SCALED_SMART_ALGORITHM.B_STEP_ONLY,
        supported: true,
        showFuturesActionControl: true,
      })
    }

    return buildScaledRuleProfile({
      algorithm:
        exchange === 'okx' || exchange === 'gateio' || exchange === 'gate'
          ? SCALED_SMART_ALGORITHM.B_STEP_ONLY
          : SCALED_SMART_ALGORITHM.A_MIN_NOTIONAL_PLUS_STEP,
      supported: true,
      showFuturesActionControl: true,
    })
  }

  return buildScaledRuleProfile({
    algorithm:
      exchange === 'okx'
        ? SCALED_SMART_ALGORITHM.C_MIN_SIZE_PLUS_STEP
        : SCALED_SMART_ALGORITHM.A_MIN_NOTIONAL_PLUS_STEP,
    supported: true,
  })
}
