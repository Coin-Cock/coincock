<script setup>
import { computed, ref } from 'vue'
import { tGlobal } from '@/i18n'
import BoardStrategy from '@/components/workbench/panels/BoardStrategy.vue'
import { fitInputUnitText as vFitInputUnitText } from '@/directives/fitInputUnitText'
import { orderEntryTitle as vOrderEntryTitle } from '@/directives/orderEntryTitle'
import { useHotkeys } from './useHotkeys'
import { getDefaultTaskFeedModeForPayload } from '@/utils/feedMode'

const props = defineProps({
  availableAccounts: Array,
  globalTasks: Object,
  isBaseAmountLocked: Boolean,
})
const { draft, configuringTask } = useHotkeys()
const configuredTask = draft.value.task ? JSON.parse(JSON.stringify(draft.value.task)) : null
const selectedAccount = ref(
  configuredTask
    ? `${configuredTask.exchange}/${configuredTask.account}`
    : localStorage.getItem('trade_selected_account') || '',
)
const selectableAccounts = computed(
  () =>
    props.availableAccounts?.filter((item) => item.id && !item.isBreak && !item.isLayoutSpacer) ||
    [],
)
const slotConfig = computed(() => ({
  ...configuredTask,
  params: configuredTask,
  _preferredStrategy: configuredTask?.strategy_name,
  _allowControlProcess: true,
  _configTitle: tGlobal('ui.hotkeys.task_title'),
  _headerMeta: { mode: 'NONE', rows: [] },
}))
const confirm = (payload) => {
  const account = selectableAccounts.value.find((item) => item.id === selectedAccount.value)
  if (!account) {
    alert(tGlobal('ui.board_strategy.dialog.select_account'))
    return
  }
  const [exchange, accountName] = selectedAccount.value.split('/')
  const clean = Object.fromEntries(
    Object.entries(payload).filter(
      ([key]) =>
        !key.startsWith('_') &&
        !['parent_id', 'prereq_id', 'requested_task_id', 'requestedTaskId', 'hotkey_id'].includes(
          key,
        ),
    ),
  )
  draft.value.task = {
    ...clean,
    exchange,
    account: accountName,
    account_desc: account.name,
    feedMode: clean.feedMode || getDefaultTaskFeedModeForPayload(clean, clean.strategy_name),
  }
  configuringTask.value = false
}
</script>

<template>
  <section v-fit-input-unit-text v-order-entry-title class="trade-panel hotkey-task-panel">
    <div class="account-selector-group hotkey-task-accounts">
      <template v-for="(account, index) in availableAccounts" :key="account.id || index">
        <div v-if="account.isLayoutSpacer" class="account-flex-row-spacer"></div>
        <div
          v-else-if="account.isBreak"
          class="flex-break"
          :class="{ 'account-flex-empty-row': account.isEmptyRow }"
        ></div>
        <template v-else>
          <input
            :id="`hotkey-account-${account.id}`"
            v-model="selectedAccount"
            type="radio"
            :value="account.id"
            class="account-radio-input"
          />
          <label :for="`hotkey-account-${account.id}`" class="account-radio-label">{{
            account.name
          }}</label>
        </template>
      </template>
    </div>
    <BoardStrategy
      mode="EMBEDDED"
      :slot-config="slotConfig"
      :selected-account="selectedAccount"
      :available-accounts="availableAccounts"
      :global-tasks="globalTasks"
      :is-base-amount-locked="isBaseAmountLocked"
      @confirm-config="confirm"
      @cancel-config="configuringTask = false"
    />
  </section>
</template>

<style scoped>
.hotkey-task-panel {
  border-color: #a7f3d0;
  box-shadow: 0 0 22px rgb(167 243 208 / 20%);
  padding: 10px 4px 0;
}
.hotkey-task-accounts {
  margin: 0 6px 4px;
}
:global([data-theme='light']) .hotkey-task-panel {
  border-color: #15803d;
  box-shadow: 0 0 22px rgb(21 128 61 / 15%);
}
</style>
