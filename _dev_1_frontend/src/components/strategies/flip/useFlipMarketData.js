import { nextTick, onUnmounted, watch } from 'vue'

// Flip 的输入稳定后自动建立行情和规则引用；Tab、刷新立即执行同一组操作。
export const useFlipMarketData = (props, runtime) => {
  let timer = null
  let completingSymbol = false
  const cancelPending = () => {
    clearTimeout(timer)
    timer = null
  }
  watch(
    [
      () => props.selectedAccount,
      runtime.symbol,
      runtime.quoteCurrency,
      () => runtime.hyperliquidTradePair.selectedDexType.value,
      () => runtime.hyperliquidTradePair.submitBlocked.value,
      runtime.tradePairCompleteForSubmit,
    ],
    () => {
      cancelPending()
      if (completingSymbol) return
      runtime.stopPricePolling()
      runtime.resetMarketSnapshot()
      if (!props.selectedAccount || !runtime.symbol.value.trim() || !runtime.tradePairCompleteForSubmit.value) return
      timer = setTimeout(() => {
        timer = null
        runtime.fetchMarketRulesOnce('SCHEDULED_REFRESH')
        runtime.startPricePolling()
      }, 2000)
    },
    { immediate: true, flush: 'post' },
  )
  onUnmounted(cancelPending)
  return {
    handleTabComplete: async () => {
      cancelPending()
      completingSymbol = true
      try {
        runtime.stopPricePolling()
        runtime.resetMarketSnapshot()
        runtime.handleTabComplete()
        await nextTick()
      } finally {
        completingSymbol = false
      }
    },
    refreshPosition: () => {
      cancelPending()
      runtime.refreshPosition()
    },
  }
}
