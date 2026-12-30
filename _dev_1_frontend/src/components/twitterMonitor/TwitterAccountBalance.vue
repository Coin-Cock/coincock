<script setup>
import { onActivated, onBeforeUnmount, onDeactivated, onMounted, ref, watch } from 'vue'
import PageRefreshIcon from '@/components/shared/PageRefreshIcon.vue'
import { fetchTwitterMonitorAccountBalance } from '@/components/twitterMonitor/twitterMonitorTaskService'

const props = defineProps({ selectedAccountId: String })
defineExpose({
  getBalance: () => accountBalance.value,
  isLoading: () => balanceLoading.value,
  refresh: () => refreshAccountBalance(),
})

const accountBalance = ref(null)
const balanceLoading = ref(false)
const balanceFormatter = new Intl.NumberFormat('en-US', {
  useGrouping: false,
  minimumFractionDigits: 2,
  maximumFractionDigits: 20,
})
let balanceRequest = null
let captureActive = false
let entryBalancePending = false

const resetAccountBalance = () => {
  balanceRequest?.abort()
  balanceRequest = null
  accountBalance.value = null
  balanceLoading.value = false
}

const refreshAccountBalance = async () => {
  if (!props.selectedAccountId || balanceLoading.value) return
  const request = new AbortController()
  balanceRequest = request
  balanceLoading.value = true
  try {
    const balance = await fetchTwitterMonitorAccountBalance(props.selectedAccountId, request.signal)
    if (!request.signal.aborted) accountBalance.value = balance
  } catch {
    if (!request.signal.aborted) accountBalance.value = null
  } finally {
    if (!request.signal.aborted) {
      balanceRequest = null
      balanceLoading.value = false
    }
  }
}

const refreshEntryBalance = () => {
  if (!entryBalancePending || !props.selectedAccountId) return
  entryBalancePending = false
  void refreshAccountBalance()
}

const enterCapture = () => {
  if (captureActive) return
  captureActive = true
  entryBalancePending = true
  refreshEntryBalance()
}

const leaveCapture = () => {
  captureActive = false
  entryBalancePending = false
  resetAccountBalance()
}

watch(() => props.selectedAccountId, () => {
  resetAccountBalance()
  refreshEntryBalance()
}, { flush: 'sync' })

onMounted(enterCapture)
onActivated(enterCapture)
onDeactivated(leaveCapture)
onBeforeUnmount(leaveCapture)
</script>

<template>
  <div class="twitter-monitor-capture__label-cell twitter-monitor-capture__balance">
    <span class="twitter-monitor-capture__field-label">
      {{ $t('ui.app.text.twitter_monitor_account_balance') }}:
    </span>
    <span aria-live="polite">
      <template v-if="accountBalance !== null">
        <span class="twitter-monitor-capture__balance-amount" :class="{ 'is-low': accountBalance <= 0 }">{{
          balanceFormatter.format(accountBalance)
        }}</span> $
      </template>
      <template v-else>--</template>
    </span>
    <button
      type="button"
      class="twitter-monitor-capture__balance-refresh"
      :disabled="!selectedAccountId || balanceLoading"
      :aria-busy="balanceLoading"
      :aria-label="$t('ui.app.text.twitter_monitor_account_balance_refresh')"
      :title="$t('ui.app.text.twitter_monitor_account_balance_refresh')"
      @click="refreshAccountBalance"
    >
      <PageRefreshIcon />
    </button>
  </div>
</template>

<style scoped>
.twitter-monitor-capture__balance {
  font-size: 12px;
}

.twitter-monitor-capture__balance-amount {
  color: var(--text-primary);
}

.twitter-monitor-capture__balance-amount.is-low {
  color: var(--accent-red-base);
}

.twitter-monitor-capture__balance-refresh {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--accent-gold);
  cursor: pointer;
}

.twitter-monitor-capture__balance-refresh:disabled {
  opacity: 0.5;
  cursor: default;
}

.twitter-monitor-capture__balance-refresh svg {
  width: 12px;
  height: 12px;
}
</style>
