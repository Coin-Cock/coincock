import { computed, inject } from 'vue'

export const TRADE_PAIR_QUOTE_RESOLVER_KEY = Symbol('trade-pair-quote-resolver')

export function createTradePairConfigBindings(symbol, quoteCurrency, { available = () => true, resolveQuote } = {}) {
  const parentResolver = inject(TRADE_PAIR_QUOTE_RESOLVER_KEY, null)
  const resolveRememberedQuote = resolveQuote || parentResolver || ((value) => value)
  return {
    tradePairSymbol: { source: symbol, available },
    tradePairQuoteCurrency: {
      source: computed({
        get: () => quoteCurrency.value,
        set: (value) => { quoteCurrency.value = resolveRememberedQuote(value) },
      }),
      available,
    },
  }
}
