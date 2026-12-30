<script>
import { reactive } from 'vue'

const pendingConnections = reactive(new Set())

export function handlePositionDataAmountTab(event, fillAmount) {
  if (event.currentTarget.parentElement?.querySelector('.get-position-data-button:enabled')) return
  event.preventDefault()
  fillAmount()
}
</script>

<script setup>
import { computed } from 'vue'
import { tGlobal } from '@/i18n'
import { useToast } from '@/composables/shared/useToast'
import { usePositionRuntimeStore } from '@/composables/market/usePositionRuntimeStore'

const props = defineProps({
  accountId: { type: String, default: '' },
  marketType: { type: String, required: true },
})

const { addToast } = useToast()
const { findBucketRuntimeSnapshot, requestRuntimeBucketAction } = usePositionRuntimeStore()
const connectionKey = computed(() => JSON.stringify([props.accountId, props.marketType]))
const isConnecting = computed(() => pendingConnections.has(connectionKey.value))
const canConnect = computed(
  () => (props.marketType === 'FUTURES' || props.marketType === 'SPOT') &&
    findBucketRuntimeSnapshot(props.accountId, props.marketType)?.activation_enabled === false,
)

const connectPositionData = async () => {
  if (!canConnect.value || isConnecting.value) return
  const { accountId, marketType } = props
  const key = connectionKey.value
  pendingConnections.add(key)
  try {
    const result = await requestRuntimeBucketAction('connect', accountId, marketType)
    if (result.status === 'invalid') throw new Error('Invalid position data connection target')
  } catch {
    addToast({
      message: tGlobal('ui.app.text.settings_position_data_connect_request_failed'),
      type: 'error',
      size: 'small',
    })
  } finally {
    pendingConnections.delete(key)
  }
}
</script>

<template>
  <button
    v-if="canConnect"
    type="button"
    class="input-text-action get-position-data-button"
    :disabled="isConnecting"
    @click.stop="connectPositionData"
  >
    {{
      $t(isConnecting
        ? 'ui.app.text.settings_position_data_client_connecting'
        : 'ui.app.text.settings_position_data_get_button')
    }}
  </button>
</template>

<style scoped>
:global(.input-wrapper:has(> .get-position-data-button) > input.no-border) {
  min-inline-size: 3ch;
}

.get-position-data-button {
  flex: 0 1 auto;
  min-width: 0;
  max-inline-size: 50%;
  margin-inline-start: 6px;
  padding: 4px 0;
  border: 0;
  background: transparent;
  font-family: inherit;
  font-size: 12px;
  line-height: 1.15;
  overflow-wrap: anywhere;
  text-align: end;
  cursor: pointer;
}

.get-position-data-button:disabled {
  cursor: wait;
}

.get-position-data-button:enabled:hover,
.get-position-data-button:focus-visible {
  color: var(--text-primary);
  text-decoration: underline;
}
</style>
