import { computed, inject, provide, ref, watch } from 'vue'
import { useLockControl } from '@/composables/shared/useLockControl'
import { usePositionRuntimeStore } from '@/composables/market/usePositionRuntimeStore'
import { POSITION_SCENE_KEYS } from '@/composables/market/runtimeSceneLabels'

const OKX_MARGIN_MODE = Symbol('okxMarginMode')

export function provideOkxMarginMode(
  props,
  { marketType = () => 'FUTURES', mode = ref('isolated'), enabled = () => true, onModeChange = null } = {},
) {
  const { requestSinglePositionRefresh } = usePositionRuntimeStore()
  const visible = computed(
    () => enabled() &&
      ['okx', 'gateio'].includes(String(props.selectedAccount || '').split('/')[0].toLowerCase()) &&
      marketType() === 'FUTURES',
  )
  const inherited = computed(
    () => props.mode === 'EMBEDDED' ? props.planParams?.margin_mode : undefined,
  )
  const { isLocked } = useLockControl({
    get lockedFields() { return props.slotConfig?._readOnlyFields || [] },
  })
  const locked = computed(() => Boolean(inherited.value) || isLocked('margin_mode'))
  watch(
    () => [
      inherited.value,
      props.slotConfig?.margin_mode,
      props.copiedTask?.margin_mode,
      props.copiedPlan?.params?.margin_mode,
    ],
    (values) => {
      const value = values.find((item) => item !== undefined)
      if (value === 'cross' || value === 'isolated') mode.value = value
    },
    { immediate: true },
  )
  const state = {
    mode,
    visible,
    locked,
    hintTitleKey: computed(() => String(props.selectedAccount || '').split('/')[0].toLowerCase() === 'gateio'
      ? 'ui.app.text.gate_margin_mode_hint_title'
      : 'ui.app.text.okx_margin_mode_hint_title'),
    extraHintKey: computed(() => String(props.selectedAccount || '').split('/')[0].toLowerCase() === 'gateio'
      ? 'ui.app.text.gate_margin_mode_hint'
      : ''),
    toggle: async () => {
      if (!visible.value || locked.value) return
      mode.value = mode.value === 'cross' ? 'isolated' : 'cross'
      if (onModeChange) {
        await onModeChange()
        return
      }
      if (!props.symbol || !props.quoteCurrency) return
      try {
        await requestSinglePositionRefresh(
          props.selectedAccount,
          props.symbol,
          props.quoteCurrency,
          marketType(),
          '',
          '',
          POSITION_SCENE_KEYS.TRADING_PANEL_MANUAL_REFRESH,
          mode.value,
        )
      } catch (error) {
        console.error('Margin mode position refresh failed', error)
      }
    },
    payload: () => visible.value ? { margin_mode: mode.value } : {},
  }
  provide(OKX_MARGIN_MODE, state)
  return state
}

export const useOkxMarginMode = () => inject(OKX_MARGIN_MODE, null)
