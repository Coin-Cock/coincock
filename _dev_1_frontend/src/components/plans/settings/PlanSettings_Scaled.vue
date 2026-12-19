<!-- src/components/plans/PlanSettingsModal.vue -->
<script setup>
import { tGlobal } from '@/i18n'
import { ref, computed } from 'vue'
import api from '@/services/api/client'
import { usePlanStore } from '@/composables/plan/usePlanStore'
import {
  SettingsSaveFooter,
  clonePlan,
  useAmountSummary,
  useAmountTransferInput,
  useSettingsSaveFlow,
} from '../base/Base_PlanSettings.vue'

// ===== Module: scaledSettings =====
// ===== Inputs =====
const props = defineProps({
  plan: { type: Object, required: true },
  realtimeInvested: { type: Number, default: 0 },
  liveParams: { type: Object, default: null },
  liveTask: { type: Object, default: null },
  allAccounts: { type: Array, default: () => [] },
  globalTasks: { type: Object, default: () => ({}) },
})

// ===== Outputs =====
const emit = defineEmits(['close'])

const { localPlans } = usePlanStore()
const saveFlow = useSettingsSaveFlow(props, localPlans, emit)
const isSaveDisabled = computed(() => saveFlow.isTerminal.value)

const localPlan = ref(clonePlan(props.plan))
const localTotalAmount = ref(0)

const SCALED_SEGMENT_PARAM_MODE = Object.freeze({
  GENERIC_TRIGGER: 'GENERIC_TRIGGER',
  LIMIT_PRICE: 'LIMIT_PRICE',
  COND_LIMIT_PRICE: 'COND_LIMIT_PRICE',
  BE_ROI: 'BE_ROI',
  WICK_OFFSET: 'WICK_OFFSET',
})

const scaledSettingsNormalizeScaledSegmentMode = (raw) => {
  const v = String(raw || '')
    .trim()
    .toUpperCase()
  return Object.values(SCALED_SEGMENT_PARAM_MODE).includes(v)
    ? v
    : SCALED_SEGMENT_PARAM_MODE.GENERIC_TRIGGER
}

const scaledSettingsWithQuotaLockState = (slots = []) => {
  return slots.map((slot) => ({
    ...slot,
    quotaLocked: slot.quotaLocked === true,
  }))
}

const scaledSettingsNormalizeSlotsForPersist = (slots = [], lockSourceSlots = []) => {
  const lockMap = new Map((lockSourceSlots || []).map((s) => [parseInt(s.index), !!s.isLocked]))

  return (slots || []).map((slot) => {
    const { quotaLocked, ...rest } = slot
    const slotIndex = parseInt(rest.index)
    return {
      ...rest,
      isLocked: lockMap.has(slotIndex) ? lockMap.get(slotIndex) : !!rest.isLocked,
    }
  })
}

const scaledSettingsInitData = () => {
  if (!props.plan) return
  localPlan.value = clonePlan(props.plan)
  localPlan.value.slots = scaledSettingsWithQuotaLockState(localPlan.value.slots || [])

  if (props.liveTask && props.liveTask.plan_state && props.liveTask.plan_state.slots) {
    const remoteSlots = props.liveTask.plan_state.slots
    localPlan.value.slots.forEach((localSlot) => {
      const remoteSlot = remoteSlots.find((rs) => rs.index === localSlot.index)
      if (remoteSlot) {
        if (remoteSlot.price !== undefined) localSlot.price = remoteSlot.price
        if (remoteSlot.quota !== undefined) localSlot.quota = remoteSlot.quota
      }
    })
  }

  const backendAmount = props.liveParams?.totalAmount
  const localAmount = props.plan.params?.totalAmount
  localTotalAmount.value = parseFloat(backendAmount || localAmount || 0)
}

scaledSettingsInitData()

const scaledSegmentMode = computed(() =>
  scaledSettingsNormalizeScaledSegmentMode(
    localPlan.value?.params?.segmentParamMode || props.plan?.params?.segmentParamMode,
  ),
)

const scaledPriceLabel = computed(() => {
  if (scaledSegmentMode.value === SCALED_SEGMENT_PARAM_MODE.LIMIT_PRICE) return tGlobal('plan.plan_settings_scaled.text.exchange_listed_order_price')
  if (scaledSegmentMode.value === SCALED_SEGMENT_PARAM_MODE.COND_LIMIT_PRICE) return tGlobal('plan.plan_settings_scaled.text.cond_order_limit_price')
  if (scaledSegmentMode.value === SCALED_SEGMENT_PARAM_MODE.BE_ROI) return tGlobal('plan.plan_settings_scaled.text.capital_guaranteed_activation_ratio')
  if (scaledSegmentMode.value === SCALED_SEGMENT_PARAM_MODE.WICK_OFFSET) return tGlobal('plan.plan_settings_scaled.text.pin_offset_ratio')
  return tGlobal('plan.plan_settings_scaled.text.trigger_price')
})

const showScaledPricePercent = computed(
  () =>
    scaledSegmentMode.value === SCALED_SEGMENT_PARAM_MODE.BE_ROI ||
    scaledSegmentMode.value === SCALED_SEGMENT_PARAM_MODE.WICK_OFFSET,
)

const scaledSettingsIsQuoteMode = computed(
  () =>
    String(localPlan.value?.params?.orderMode || props.plan?.params?.orderMode || '')
      .trim()
      .toUpperCase() === 'BY_QUOTE',
)

const scaledSettingsFormatAutoQuota = (value) => {
  const n = Number(value)
  if (!Number.isFinite(n)) return value
  if (scaledSettingsIsQuoteMode.value) {
    const roundedUp = Math.ceil((n - 1e-12) * 100) / 100
    return Number.parseFloat(roundedUp.toFixed(2))
  }
  return Number.parseFloat(n.toFixed(6))
}

const scaledSettingsGetUsedQuota = (slot) => {
  if (!slot.tasks) return 0
  return slot.tasks.reduce((sum, t) => {
    if (t.isPlaceholder || t.status === 'CANCELLED') return sum
    return sum + parseFloat(t.params?.amount || 0)
  }, 0)
}

const allocatedTotalExact = computed(() => {
  const normalized = (localPlan.value.slots || [])
    .map((slot) => String(slot.quota ?? '').trim())
    .map((s) => (s.startsWith('.') ? `0${s}` : s.startsWith('-.') ? s.replace('-.', '-0.') : s))
    .map((s) => (/^-?\d+(\.\d+)?$/.test(s) ? s : '0'))
  const scale = normalized.reduce((m, s) => Math.max(m, (s.split('.')[1] || '').length), 0)
  const base = BigInt(10) ** BigInt(scale)
  const total = normalized.reduce((acc, s) => {
    const sign = s.startsWith('-') ? -1n : 1n
    const abs = s.startsWith('-') ? s.slice(1) : s
    const [i, f = ''] = abs.split('.')
    return acc + sign * BigInt((i || '0') + f.padEnd(scale, '0'))
  }, 0n)
  const neg = total < 0n
  const abs = neg ? -total : total
  const intPart = (abs / base).toString()
  const fracPart = (abs % base).toString().padStart(scale, '0').replace(/0+$/, '')
  return `${neg ? '-' : ''}${intPart}${fracPart ? `.${fracPart}` : ''}`
})

const allocatedTotal = computed(() => {
  const n = Number(allocatedTotalExact.value)
  return Number.isFinite(n) ? n : 0
})

const allocatedTotalDisplay = computed(() => {
  return allocatedTotalExact.value
})

const { unitDisplay, planTotal, isOverAllocated } = useAmountSummary({
  localPlan,
  localTotalAmount,
  allocatedTotal,
  fallbackUnit: '?',
})

const scaledSettingsRedistributeRemaining = () => {
  const slots = localPlan.value.slots || []
  const total = localTotalAmount.value
  let lockedSum = 0
  const unlockedSlots = []
  slots.forEach((slot) => {
    if (slot.quotaLocked) lockedSum += parseFloat(slot.quota || 0)
    else unlockedSlots.push(slot)
  })
  const remaining = total - lockedSum
  if (unlockedSlots.length > 0) {
    const perSlot = Math.max(0, remaining / unlockedSlots.length)
    const perSlotFormatted = scaledSettingsFormatAutoQuota(perSlot)
    unlockedSlots.forEach((slot) => {
      slot.quota = perSlotFormatted
    })
  }
}

const scaledSettingsHandleLockToggle = (slot) => {
  slot.quotaLocked = !slot.quotaLocked
  if (slot.quotaLocked) scaledSettingsRedistributeRemaining()
}

const {
  showTransferInput,
  transferInputValue,
  transferInputRef,
  openTransferInput,
  confirmTransfer,
  closeTransferInput,
} = useAmountTransferInput({
  getCurrentValue: () => localTotalAmount.value,
  applyValue: (val) => {
    // Transfer updates plan total only; keep slot quotas unchanged.
    localTotalAmount.value = val
    return true
  },
  onInvalid: () => alert(tGlobal('plan.plan_settings_scaled.dialog.enter_valid_number')),
})

const scaledSettingsIsSlotInvalid = (slot) => {
  return parseFloat(slot.quota) < scaledSettingsGetUsedQuota(slot) - 0.0001
}

const scaledSettingsClampSlotQuotaToUsed = (slot) => {
  const usedQuota = scaledSettingsGetUsedQuota(slot)
  if (!Number.isFinite(usedQuota)) return
  slot.quota = scaledSettingsFormatAutoQuota(usedQuota)
}

const scaledSettingsHandleSave = async () => {
  if (saveFlow.abortIfTerminal()) return

  if (isOverAllocated.value) {
    alert(
      tGlobal('plan.plan_settings_scaled.dialog.error_occupied_slash_allocated_param0_exceeds_newly_set_total_param1', {
        p0: allocatedTotalDisplay.value,
        p1: localTotalAmount.value,
      }),
    )
    return
  }
  for (const slot of localPlan.value.slots || []) {
    if (scaledSettingsIsSlotInvalid(slot)) {
      scaledSettingsClampSlotQuotaToUsed(slot)
      alert(tGlobal('plan.plan_settings_scaled.dialog.allocated_quota_slot_param0_cannot_used_quota', { p0: slot.index }))
      return
    }
  }

  saveFlow.closeSettings()
  try {
    const normalizedSlots = scaledSettingsNormalizeSlotsForPersist(localPlan.value.slots || [], props.plan.slots)
    const payload = {
      totalAmount: localTotalAmount.value,
      slots: normalizedSlots.map((s) => ({
        index: parseInt(s.index),
        price: parseFloat(s.price),
        quota: parseFloat(s.quota),
      })),
    }

    await api.patch(`/plans/${props.plan.plan_id}/params`, payload)
  } catch (e) {
    alert(saveFlow.formatSaveError(e))
  }
}
</script>

<template>
  <div class="plan-settings-body">
    <div class="compact-info-bar">
      <div class="info-group">
        <span class="label">{{ $t('plan.plan_settings_scaled.text.total_planned_cost') }}</span>
        <span class="value main-val">{{ planTotal }} {{ unitDisplay }}</span>
      </div>
      <div class="info-group">
        <span class="label">{{ $t('plan.plan_settings_scaled.text.already_assigned') }}</span>
        <span class="value" :class="{ 'text-red': isOverAllocated }">
          {{ allocatedTotalDisplay }} {{ unitDisplay }}
        </span>
      </div>
      <div class="spacer"></div>

      <div class="transfer-wrapper">
        <div class="transfer-icon-btn" @click="openTransferInput" :title="$t('plan.plan_settings_scaled.tooltip.fund_transfer')">
          <svg
            :aria-label="$t('plan.plan_settings_scaled.tooltip.fund_transfer')"
            class="bn-svg text-PrimaryYellow cursor-pointer"
            width="16"
            height="16"
            viewBox="0 0 24 24"
            xmlns="http://www.w3.org/2000/svg"
          >
            <path
              d="M15.863 12.363a.9.9 0 011.205-.061l.069.061 3.5 3.5.061.069a.9.9 0 01-.061 1.205l-3.5 3.5a.9.9 0 01-1.274-1.274l1.963-1.963H4a.9.9 0 010-1.8h13.826l-1.963-1.963-.061-.069a.9.9 0 01.061-1.205zM8.137 11.637a.9.9 0 01-1.205.061l-.069-.061-3.5-3.5-.061-.069a.9.9 0 01.061-1.205l3.5-3.5a.9.9 0 011.274 1.274L6.174 6.6H20a.9.9 0 010 1.8H6.174l1.963 1.963.061.069a.9.9 0 01-.061 1.205z"
              fill="currentColor"
            ></path>
          </svg>
        </div>

        <div
          v-if="showTransferInput"
          class="alias-popup"
          @click.stop
          @keydown.esc.stop="closeTransferInput"
        >
          <input
            ref="transferInputRef"
            v-number-input
            min="0"
            type="number"
            autocomplete="off"
            v-model="transferInputValue"
            :placeholder="$t('plan.plan_settings_scaled.placeholder.new_quota')"
            class="alias-input"
            @keydown.enter.stop="confirmTransfer"
          />
          <button class="alias-confirm-btn" @click="confirmTransfer">OK</button>
        </div>
      </div>
    </div>

    <div class="slots-editor-list simple-scrollbar">
      <div class="editor-header-row">
        <div class="col-index">#</div>
        <div class="col-price">{{ scaledPriceLabel }}</div>
        <div class="col-quota">{{ $t('plan.plan_settings_scaled.text.allocation_quota') }}</div>
        <div class="col-lock"></div>
      </div>
      <div v-for="slot in localPlan.slots" :key="slot.index" class="editor-slot-row">
        <div class="col-index">{{ slot.index }}</div>
        <div class="col-price">
          <div class="scaled-slot-price-input" :class="{ 'suffix-input': showScaledPricePercent }">
            <input
              v-number-input
              min="0"
              type="number"
              autocomplete="off"
              v-model="slot.price"
              :class="{ 'with-suffix': showScaledPricePercent }"
            />
            <span v-if="showScaledPricePercent" class="suffix">%</span>
          </div>
        </div>
        <div class="col-quota quota-container">
          <input
            v-number-input
            min="0"
            type="number"
            autocomplete="off"
            v-model="slot.quota"
            :class="{ 'input-error': scaledSettingsIsSlotInvalid(slot) }"
          />
        </div>
        <div class="col-lock">
          <button
            class="lock-icon"
            :class="{ locked: slot.quotaLocked }"
            @click="scaledSettingsHandleLockToggle(slot)"
          >
            <svg
              v-if="slot.quotaLocked"
              viewBox="0 0 24 24"
              width="14"
              height="14"
              fill="none"
              stroke="currentColor"
              stroke-width="2"
            >
              <rect x="3" y="11" width="18" height="11" rx="2" ry="2"></rect>
              <path d="M7 11V7a5 5 0 0 1 10 0v4"></path>
            </svg>
            <svg
              v-else
              viewBox="0 0 24 24"
              width="14"
              height="14"
              fill="none"
              stroke="currentColor"
              stroke-width="2"
            >
              <rect x="3" y="11" width="18" height="11" rx="2" ry="2"></rect>
              <path d="M7 11V7a5 5 0 0 1 9.9-1"></path>
            </svg>
          </button>
        </div>
      </div>
    </div>

    <SettingsSaveFooter :disabled="isSaveDisabled" @save="scaledSettingsHandleSave" />
  </div>
</template>

<style scoped>
@import '@/components/plans/base/plancard.css';

.scaled-slot-price-input {
  display: flex;
  align-items: center;
  position: relative;
}

.scaled-slot-price-input .suffix {
  position: absolute;
  right: 8px;
}

.scaled-slot-price-input .with-suffix {
  padding-right: 24px;
}
</style>


