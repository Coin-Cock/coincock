import { computed, onActivated, onBeforeUnmount, onDeactivated, onMounted, ref, watch } from 'vue'
import { POSITION_STATS_CREATE_ALERT_SUBSCRIPTION_EVENT } from '@/constants/account/positionStatsBinding'

export const pendingPositionQuantityScopeJump = ref(false)

export function createPositionQuantityJumpMemorySource(source, skipRestore) {
  return computed({
    get: () => source.value,
    set: (value) => { if (!skipRestore) source.value = value },
  })
}

export function createAlertModeJumpMemorySource(source, props) {
  return createPositionQuantityJumpMemorySource(source,
    props.mode === 'STANDALONE' && pendingPositionQuantityScopeJump.value)
}

export function openPositionQuantityScope(selectNav) {
  pendingPositionQuantityScopeJump.value = true
  localStorage.setItem('trade_current_view', 'STRATEGY')
  localStorage.setItem('trade_strategy_tab', 'alert')
  selectNav('trading-panel')
  window.dispatchEvent(new CustomEvent(POSITION_STATS_CREATE_ALERT_SUBSCRIPTION_EVENT))
}

export function usePositionQuantityScopeJump(props, quantity) {
  const highlighted = ref(false)
  const consumeJump = () => {
    if (props.mode !== 'STANDALONE' || !pendingPositionQuantityScopeJump.value) return
    pendingPositionQuantityScopeJump.value = false
    quantity.marketType = 'SPOT'
    quantity.spotQuantityScope = 'TRADABLE'
    highlighted.value = true
  }
  const clearHighlight = () => { highlighted.value = false }
  onMounted(consumeJump)
  onActivated(consumeJump)
  onDeactivated(clearHighlight)
  onBeforeUnmount(clearHighlight)
  watch([() => quantity.marketType, () => quantity.spotQuantityScope], () => {
    if (quantity.marketType !== 'SPOT' || quantity.spotQuantityScope !== 'TRADABLE') clearHighlight()
  })
  return highlighted
}
