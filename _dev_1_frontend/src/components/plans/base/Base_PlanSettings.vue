<script>
import { tGlobal } from '@/i18n'
import { computed, defineComponent, h, nextTick, ref as vueRef } from 'vue'

// ============================================================
// 通用常量与基础工具
// ============================================================
export const PLAN_TERMINAL_STATUSES = ['COMPLETED', 'FAILED', 'CANCELLED', 'PARTIAL']

export const clonePlan = (plan) => JSON.parse(JSON.stringify(plan || {}))

export const isPlanTerminalStatus = (status) => PLAN_TERMINAL_STATUSES.includes(status || '')

export const isDraftStatus = (status) => status === 'DRAFT' || !status

// ============================================================
// 保存流程工具
// ============================================================
export const useSettingsSaveFlow = (props, localPlans, emit) => {
  const isTerminal = computed(() => isPlanTerminalStatus(props.plan?.status))
  const isDraft = computed(() => isDraftStatus(props.plan?.status))

  const abortIfTerminal = () => isTerminal.value
  const findLocalTargetPlan = () =>
    localPlans.value.find((p) => p.plan_id === props.plan?.plan_id) || null
  const closeSettings = () => emit('close')
  const formatSaveError = (e, prefix = tGlobal('plan.base_plan_settings.text.save_failed')) =>
    `${prefix}: ${e?.response?.data?.detail || e?.message || tGlobal('plan.base_plan_settings.text.unknown_error')}`

  return {
    isTerminal,
    isDraft,
    abortIfTerminal,
    findLocalTargetPlan,
    closeSettings,
    formatSaveError,
  }
}

// ============================================================
// 额度划转输入状态机
// ============================================================
export const useAmountTransferInput = ({ getCurrentValue, applyValue, onInvalid }) => {
  const showTransferInput = vueRef(false)
  const transferInputValue = vueRef('')
  const transferInputRef = vueRef(null)

  const openTransferInput = () => {
    transferInputValue.value = String(getCurrentValue?.() ?? '')
    showTransferInput.value = true
    nextTick(() => transferInputRef.value?.focus?.())
  }

  const closeTransferInput = () => {
    showTransferInput.value = false
  }

  const confirmTransfer = () => {
    const val = parseFloat(transferInputValue.value)
    if (!Number.isFinite(val) || val <= 0) {
      onInvalid?.(val)
      return false
    }

    const shouldClose = applyValue?.(val)
    if (shouldClose !== false) {
      closeTransferInput()
      return true
    }
    return false
  }

  return {
    showTransferInput,
    transferInputValue,
    transferInputRef,
    openTransferInput,
    closeTransferInput,
    confirmTransfer,
  }
}

// ============================================================
// 额度汇总展示
// ============================================================
export const useAmountSummary = ({
  localPlan,
  localTotalAmount,
  allocatedTotal,
  fallbackUnit = '?',
}) => {
  const unitDisplay = computed(() => {
    if (localPlan.value?.params?.orderMode === 'BY_QUOTE') return 'U'
    const symbol = localPlan.value?.params?.symbol
    return symbol ? symbol.split('/')[0] : fallbackUnit
  })

  const planTotal = computed(() => localTotalAmount.value)
  const isOverAllocated = computed(
    () => parseFloat(allocatedTotal.value || 0) > parseFloat(localTotalAmount.value || 0) + 0.0001,
  )

  return {
    unitDisplay,
    planTotal,
    isOverAllocated,
  }
}

// ============================================================
// 通用保存按钮区
// ============================================================
export const SettingsSaveFooter = defineComponent({
  name: 'SettingsSaveFooter',
  props: {
    disabled: { type: Boolean, default: false },
    text: { type: String, default: tGlobal('plan.base_plan_settings.text.save_changes') },
  },
  emits: ['save'],
  setup(props, { emit }) {
    return () =>
      h('div', { class: 'modal-footer' }, [
        h(
          'button',
          {
            class: 'modal-action-btn save',
            disabled: props.disabled,
            onClick: () => emit('save'),
          },
          props.text,
        ),
      ])
  },
})
</script>

<script setup>
import { ref, onUnmounted } from 'vue'
import { fitInputUnitText as vFitInputUnitText } from '@/directives/fitInputUnitText'
import { orderEntryTitle as vOrderEntryTitle } from '@/directives/orderEntryTitle'

// ============================================================
// Props / Emits
// ============================================================
const props = defineProps({
  dimBackground: { type: Boolean, default: true },
  title: {
    type: String,
    default: tGlobal('plan.base_plan_settings.tooltip.policy_details_configuration'),
  },
})

const emit = defineEmits(['close'])

// ============================================================
// 拖拽状态
// ============================================================
const modalRef = ref(null)
const dragOffset = ref({ x: 0, y: 0 })
let isDragging = false
let startMouse = { x: 0, y: 0 }
let startOffset = { x: 0, y: 0 }

// ============================================================
// 拖拽事件处理
// ============================================================
const handleDragStart = (e) => {
  if (e.button !== 0) return
  isDragging = true
  startMouse = { x: e.clientX, y: e.clientY }
  startOffset = { ...dragOffset.value }

  document.addEventListener('mousemove', handleDragMove)
  document.addEventListener('mouseup', handleDragEnd)
}

const handleDragMove = (e) => {
  if (!isDragging) return
  const dx = e.clientX - startMouse.x
  const dy = e.clientY - startMouse.y
  dragOffset.value = {
    x: startOffset.x + dx,
    y: startOffset.y + dy,
  }
}

const handleDragEnd = () => {
  isDragging = false
  document.removeEventListener('mousemove', handleDragMove)
  document.removeEventListener('mouseup', handleDragEnd)
}

onUnmounted(() => {
  document.removeEventListener('mousemove', handleDragMove)
  document.removeEventListener('mouseup', handleDragEnd)
})
</script>

<template>
  <!-- ==========================================================
       通用弹窗外壳
  =========================================================== -->
  <div class="modal-overlay" :class="{ 'modal-overlay-clear': !dimBackground }">
    <div
      class="modal-content"
      ref="modalRef"
      :style="{ transform: `translate(${dragOffset.x}px, ${dragOffset.y}px)` }"
    >
      <div class="modal-header" @mousedown="handleDragStart">
        <slot name="title">
          <h3>{{ title }}</h3>
        </slot>
        <slot name="actions">
          <button class="modal-action-btn cancel" @click="emit('close')">
            {{ $t('plan.base_plan_settings.text.cancel') }}
          </button>
        </slot>
      </div>
      <div v-fit-input-unit-text v-order-entry-title class="modal-body">
        <slot />
      </div>
    </div>
  </div>
</template>

<style scoped>
@import '@/components/plans/base/plancard.css';
.modal-overlay :deep(.switch-container) {
  width: 44px;
  height: 24px;
  border-radius: 12px;
  background-color: var(--bg-segment);
  border: 1px solid var(--border-color);
  cursor: pointer;
  padding: 2px;
  transition: background-color 0.3s ease;
  position: relative;
}
.modal-overlay :deep(.switch-container:hover) {
  border-color: var(--text-tertiary);
}
.modal-overlay :deep(.switch-container.active-profit) {
  background-color: var(--accent-green);
  border-color: var(--accent-green);
}
.modal-overlay :deep(.switch-container.active-loss) {
  background-color: var(--accent-red);
  border-color: var(--accent-red);
}
.modal-overlay :deep(.switch-knob) {
  width: 18px;
  height: 18px;
  border-radius: 50%;
  background-color: var(--text-secondary);
  transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
  position: absolute;
  left: 2px;
  top: 2px;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.3);
}
.modal-overlay :deep(.switch-knob.knob-on) {
  left: 22px;
  background-color: #ffffff;
}
.modal-overlay :deep(.modal-footer) {
  display: flex;
  justify-content: flex-end;
  padding-top: 24px;
  border-top: none;
}
.modal-overlay {
  position: fixed;
  top: 0;
  left: 0;
  width: 100%;
  height: 100%;
  background-color: rgba(0, 0, 0, 0.6);
  display: flex;
  justify-content: center;
  align-items: center;
  z-index: 1000;
}
.modal-overlay.modal-overlay-clear {
  background-color: transparent;
}
.modal-overlay :deep(.modal-content) {
  width: 420px;
  background-color: var(--bg-card);
  border: 1px solid var(--border-color);
  border-radius: 8px;
  box-shadow: 0 10px 30px rgba(0, 0, 0, 0.4);
  display: flex;
  flex-direction: column;
  /* [新增] 优化拖动性能 */
  will-change: transform;
}
.modal-overlay :deep(.modal-header) {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 5px 8px 5px 12px;
  border-bottom: 1px solid var(--border-color);
  background-color: var(--bg-header);
  /* [新增] 拖动光标样式 */
  cursor: grab;
  user-select: none; /* 防止拖动时选中文字 */
}
.modal-overlay :deep(.modal-header:active) {
  cursor: grabbing;
}
.modal-overlay :deep(.modal-header h3) {
  margin: 0;
  font-size: 13px;
  font-weight: 600;
  line-height: 1.15;
  color: var(--text-primary);
}
.modal-overlay :deep(.modal-action-btn) {
  padding: 0 16px;
  border-radius: 4px;
  font-size: 12px !important;
  font-weight: 600;
  cursor: pointer;
  background-color: transparent;
  transition: all 0.2s;
  height: 26px !important;
  display: flex;
  align-items: center;
  justify-content: center;
  line-height: 1;
}
.modal-overlay :deep(.modal-header .modal-action-btn) {
  height: 20px !important;
  padding: 0 10px;
  font-size: 11px !important;
}
.modal-overlay :deep(.modal-action-btn:disabled) {
  opacity: 0.5;
  cursor: not-allowed;
  background-color: transparent !important;
  color: var(--text-tertiary) !important;
  border-color: var(--border-color) !important;
}
.modal-overlay :deep(.modal-action-btn.cancel) {
  border: 1px solid var(--accent-red);
  color: var(--accent-red);
}
.modal-overlay :deep(.modal-action-btn.cancel:hover) {
  background-color: var(--accent-red);
  color: white;
}
.modal-overlay :deep(.modal-action-btn.save) {
  border: 1px solid var(--accent-gold);
  color: var(--accent-gold);
}
.modal-overlay :deep(.modal-action-btn.save:hover) {
  background-color: rgba(252, 213, 53, 0.1);
}
.modal-overlay :deep(.modal-body) {
  padding: 16px 16px 8px 16px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.modal-overlay :deep(.compact-info-bar) {
  display: flex;
  align-items: center;
  gap: 12px;
  background-color: transparent;
  padding: 0;
  font-size: 11px;
  margin-bottom: 4px;
}
.modal-overlay :deep(.info-group) {
  display: flex;
  align-items: baseline;
  gap: 4px;
}
.modal-overlay :deep(.label) {
  color: var(--text-secondary);
  font-size: 11px;
}
.modal-overlay :deep(.value) {
  font-weight: 600;
  font-family: var(--font-code-example);
  color: var(--text-primary);
  font-size: 12px;
}
.modal-overlay :deep(.main-val) {
  color: var(--accent-gold);
}
.modal-overlay :deep(.text-red) {
  color: var(--accent-red);
}
.modal-overlay :deep(.spacer) {
  flex: 1;
}
.modal-overlay :deep(.transfer-icon-btn) {
  color: var(--accent-gold);
  cursor: pointer;
  display: flex;
  align-items: center;
}
.modal-overlay :deep(.transfer-icon-btn:hover) {
  opacity: 0.8;
}
.modal-overlay :deep(.slots-editor-list) {
  display: flex;
  flex-direction: column;
  max-height: 400px;
  overflow-y: auto;
}
.modal-overlay :deep(.editor-header-row),
.modal-overlay :deep(.editor-slot-row) {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 0;
}
.modal-overlay :deep(.editor-header-row) {
  font-size: 11px;
  color: var(--text-tertiary);
  border-bottom: 1px solid var(--border-color);
  padding-bottom: 4px;
  margin-bottom: 4px;
}
.modal-overlay :deep(.editor-slot-row) {
  border-bottom: 1px solid var(--bg-input);
}
.modal-overlay :deep(.col-index) {
  flex: 0 0 24px;
  text-align: center;
  font-size: 12px;
  color: var(--text-secondary);
}
.modal-overlay :deep(.col-price),
.modal-overlay :deep(.col-quota) {
  flex: 1;
}
.modal-overlay :deep(.col-lock) {
  flex: 0 0 24px;
  display: flex;
  justify-content: center;
}
.modal-overlay :deep(.quota-container) {
  position: relative;
}
.modal-overlay :deep(.editor-slot-row input) {
  width: 100%;
  background-color: var(--bg-input);
  border: 1px solid var(--border-color);
  border-radius: 4px;
  height: 28px;
  padding: 0 8px;
  color: var(--text-primary);
  font-size: 12px;
  font-family: var(--font-code-example);
}
.modal-overlay :deep(.editor-slot-row input:focus) {
  border-color: var(--accent-gold);
}
.modal-overlay :deep(.editor-slot-row input.input-error) {
  border-color: var(--accent-red);
  color: var(--accent-red);
}
.modal-overlay :deep(.error-icon-wrapper) {
  position: absolute;
  right: 6px;
  top: 50%;
  transform: translateY(-50%);
  color: var(--accent-red);
  cursor: help;
  display: flex;
}
.modal-overlay :deep(.error-tooltip) {
  position: absolute;
  right: 100%;
  top: 50%;
  transform: translateY(-50%);
  margin-right: 8px;
  width: 220px;
  background-color: var(--tooltip-bg);
  color: var(--tooltip-text-primary);
  padding: 6px 10px;
  border-radius: 4px;
  font-size: 11px;
  pointer-events: none;
  opacity: 0;
  visibility: hidden;
  transition: all 0.2s;
  border: 1px solid var(--tooltip-border);
  z-index: 10;
  text-align: left;
  line-height: 1.4;
}
.modal-overlay :deep(.error-icon-wrapper:hover .error-tooltip) {
  opacity: 1;
  visibility: visible;
}
.modal-overlay :deep(.lock-icon) {
  width: 24px;
  height: 24px;
  background: none;
  border: none;
  color: var(--text-tertiary);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
}
.modal-overlay :deep(.lock-icon.locked) {
  color: var(--accent-gold);
}
.modal-overlay :deep(.lock-icon svg) {
  width: 14px;
  height: 14px;
}
.modal-overlay :deep(.setting-divider) {
  border-top: 1px solid var(--border-color);
  margin: 8px 0;
}
.modal-overlay :deep(.setting-block) {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.modal-overlay :deep(.primary-btn:disabled) {
  opacity: 0.5;
  cursor: not-allowed;
  background-color: var(--bg-segment);
  border-color: var(--border-color);
  color: var(--text-tertiary);
}
.modal-overlay :deep(.sb-header) {
  display: flex;
  align-items: center;
  margin-bottom: 4px;
}
.modal-overlay :deep(.setting-label) {
  font-size: 13px;
  color: var(--text-primary);
  font-weight: 500;
}
.modal-overlay :deep(.switch-row) {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-top: 0;
  padding: 0 4px;
}
.modal-overlay :deep(.switch-item) {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.modal-overlay :deep(.sw-label) {
  font-size: 12px;
  color: var(--text-secondary);
}
.modal-overlay :deep(.info-icon-wrapper) {
  position: relative;
  display: flex;
  align-items: center;
  cursor: help;
  margin-left: 6px;
}
.modal-overlay :deep(.info-icon) {
  width: 14px;
  height: 14px;
  color: var(--text-tertiary);
  transition: color 0.2s;
}
.modal-overlay :deep(.info-icon-wrapper:hover .info-icon) {
  color: var(--text-secondary);
}
.modal-overlay :deep(.huge-tooltip) {
  width: 320px !important;
  left: auto !important;
  right: -10px !important;
  transform: translateY(8px) !important;
}
.modal-overlay :deep(.info-tooltip) {
  position: absolute;
  top: 100%;
  background-color: var(--tooltip-bg);
  border: 1px solid var(--tooltip-border);
  border-radius: 4px;
  padding: 12px;
  z-index: 100;
  box-shadow: 0 4px 10px rgba(0, 0, 0, 0.2);
  display: none;
  text-align: left;
}
.modal-overlay :deep(.info-icon-wrapper:hover .info-tooltip) {
  display: block;
}
.modal-overlay :deep(.tt-title) {
  font-size: 12px;
  font-weight: 600;
  color: var(--tooltip-text-primary);
  margin-bottom: 6px;
}
.modal-overlay :deep(.tt-desc) {
  font-size: 11px;
  color: var(--tooltip-text-secondary);
  line-height: 1.4;
  margin-bottom: 8px;
}
.modal-overlay :deep(.tt-table) {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.modal-overlay :deep(.tt-row) {
  display: grid;
  grid-template-columns: 70px 40px 1fr;
  gap: 8px;
  font-size: 11px;
  align-items: start;
  line-height: 1.3;
}
.modal-overlay :deep(.tt-row.header) {
  color: var(--tooltip-text-tertiary);
  font-weight: bold;
  border-bottom: 1px solid var(--tooltip-border);
  padding-bottom: 4px;
  margin-bottom: 2px;
}
.modal-overlay :deep(.tt-row span) {
  color: var(--tooltip-text-secondary);
}
.modal-overlay :deep(.green) {
  color: var(--accent-green) !important;
}
.modal-overlay :deep(.red) {
  color: var(--accent-red) !important;
}
.modal-overlay :deep(.tt-divider-small) {
  height: 1px;
  background-color: var(--tooltip-border);
  opacity: 0.3;
  margin: 2px 0;
}
.modal-overlay :deep(.transfer-wrapper) {
  position: relative;
  display: flex;
  align-items: center;
}
.modal-overlay :deep(.alias-popup) {
  position: absolute;
  top: 130%;
  right: 0;
  background-color: #2b3139;
  border: 1px solid var(--border-color);
  padding: 4px;
  border-radius: 4px;
  display: flex;
  align-items: center;
  gap: 4px;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.3);
  z-index: 100;
  min-width: 140px;
}
.modal-overlay :deep(.alias-popup::after) {
  content: '';
  position: absolute;
  bottom: 100%;
  right: 6px;
  border-width: 5px;
  border-style: solid;
  border-color: transparent transparent #2b3139 transparent;
}
.modal-overlay :deep(.alias-input) {
  background-color: #1e2329;
  border: 1px solid #474d57;
  color: var(--text-primary);
  font-size: 12px;
  padding: 2px 6px;
  border-radius: 2px;
  outline: none;
  width: 100px;
}
.modal-overlay :deep(.radio-options-group) {
  display: flex;
  flex-direction: row;
  gap: 20px;
  padding: 0 4px;
  align-items: center;
}
.modal-overlay :deep(.radio-options-group label) {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: var(--text-secondary);
  cursor: pointer;
  margin-bottom: 0;
  user-select: none;
}
.modal-overlay :deep(.radio-options-group input[type='radio']) {
  width: 14px;
  height: 14px;
  border-radius: 50%;
  border: 1px solid var(--border-color);
  background-color: var(--bg-input);
  appearance: none;
  -webkit-appearance: none;
  cursor: pointer;
  position: relative;
  flex-shrink: 0;
}
.modal-overlay :deep(.radio-options-group input[type='radio']:checked) {
  border-color: var(--accent-gold);
  background-color: var(--accent-gold);
}
.modal-overlay :deep(.radio-options-group input[type='radio']:checked::after) {
  content: '';
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background-color: var(--bg-card);
}
.modal-overlay :deep(.formula-input-wrapper) {
  position: relative;
  height: auto;
  min-height: 40px;
  display: flex;
  flex-direction: column;
  padding: 8px 12px;
  align-items: stretch;
  flex-direction: column;
  padding: 8px 12px;
  align-items: stretch;
  padding-right: 60px; /* [修改] 为右侧按钮留出空间 */
}
.modal-overlay :deep(.input-with-suffix) {
  position: relative;
  display: flex;
  align-items: center;
}
.modal-overlay :deep(.ratio-input) {
  width: 100%;
  background-color: var(--bg-input);
  border: 1px solid var(--border-color);
  border-radius: 4px;
  height: 28px;
  padding: 0 24px 0 8px;
  color: var(--text-primary);
  font-size: 13px; /* Slightly larger for readability */
  font-family: var(--font-code-example);
}
.modal-overlay :deep(.ratio-input:focus) {
  border-color: var(--accent-gold);
}
.modal-overlay :deep(.suffix) {
  position: absolute;
  right: 8px;
  color: var(--text-tertiary);
  font-size: 12px;
  pointer-events: none;
}
.modal-overlay :deep(.formula-input-wrapper input) {
  border: none;
  outline: none;
  background: transparent;
  width: 100%;
  color: var(--text-primary);
  font-size: 13px;
  font-family: var(--font-code-example);
  padding: 0;
  height: auto;
  min-height: 24px;
  white-space: pre-wrap;
  word-break: break-all;
}
.modal-overlay :deep(.formula-input-wrapper input.input-error) {
  color: var(--accent-red);
}
.modal-overlay :deep(.formula-status) {
  font-size: 11px;
  color: var(--text-secondary);
  margin-top: 4px;
  text-align: left;
}
.modal-overlay :deep(.formula-status.error) {
  color: var(--accent-red);
}
.modal-overlay :deep(.formula-interpretation) {
  font-size: 11px;
  color: var(--text-tertiary);
  margin-top: 4px;
  padding: 4px 8px;
  background-color: var(--bg-body);
  border: 1px solid var(--border-color);
  border-radius: 4px;
  white-space: pre-wrap;
  word-break: break-all;
}
.modal-overlay :deep(.formula-interpretation.error-text) {
  color: var(--accent-red);
  border-color: var(--accent-red);
}
.modal-overlay :deep(.formula-interpretation.confirmed-text) {
  color: var(--accent-green);
  border-color: var(--accent-green);
}
.modal-overlay :deep(.condition-btn) {
  height: 40px;
  width: 48px;
  border: 1px solid var(--border-color);
  background: var(--bg-input);
  color: var(--text-primary);
  border-radius: 4px;
  cursor: pointer;
  font-weight: bold;
  font-size: 16px;
  transition: all 0.2s;
  flex-shrink: 0;
  display: flex;
  justify-content: center;
  align-items: center;
  padding-bottom: 5px;
}
.modal-overlay :deep(.condition-btn:hover) {
  border-color: var(--accent-gold);
  color: var(--accent-gold);
}
.modal-overlay :deep(.split-inputs-row) {
  display: flex;
  gap: 8px;
  width: 100%;
  align-items: center;
}
.modal-overlay :deep(.read-only-symbol) {
  font-size: 16px;
  font-weight: bold;
  color: var(--text-secondary);
  width: 20px;
  text-align: center;
  user-select: none;
  flex-shrink: 0;
}
.modal-overlay :deep(.half-col) {
  flex: 1;
  min-width: 0;
}
.modal-overlay :deep(.flex-row) {
  display: flex;
  align-items: center;
  gap: 8px;
}
.modal-overlay :deep(.pnl-input-wrapper) {
  flex: 1;
  height: 32px;
  min-width: 0; /* 关键：防止 flex 子项溢出 */
  display: flex;
  align-items: center;
  border-top-right-radius: 4px; /* 强制圆角 */
  border-bottom-right-radius: 4px;
}
.modal-overlay :deep(.text-display) {
  display: flex;
  align-items: center;
  justify-content: flex-start; /* 靠左对齐，紧挨着输入框区域 */
  height: 32px;
  border-left: none;
  padding-left: 0px;
  margin-left: 12px;
}
.modal-overlay :deep(.pnl-desc) {
  font-size: 11px; /* 字体稍小 */
  color: var(--text-secondary); /* 默认白色/浅灰 */
  line-height: 1.3;
}
.modal-overlay :deep(.green-text) {
  color: var(--accent-green);
}
.modal-overlay :deep(.red-text) {
  color: var(--accent-red);
}
/* [修改] 内嵌确认按钮样式 */
.modal-overlay :deep(.inline-confirm-btn) {
  position: absolute;
  top: 50%; /* 垂直居中 */
  transform: translateY(-50%); /* 修正偏移 */
  right: 6px;
  height: 24px; /* 稍微改小一点适应输入框 */
  padding: 0 10px;
  background-color: var(--bg-segment);
  border: 1px solid var(--border-color);
  border-radius: 4px;
  color: var(--text-secondary);
  font-size: 11px;
  cursor: pointer;
  transition: all 0.2s;
  font-weight: 600;
  display: flex;
  align-items: center;
}
.modal-overlay :deep(.inline-confirm-btn:hover) {
  background-color: var(--bg-input);
  color: var(--accent-gold);
  border-color: var(--accent-gold);
}
.modal-overlay :deep(.select-lock-container) {
  position: relative;
  border: none;
  padding: 0;
}
.modal-overlay :deep(.lock-indicator) {
  position: absolute;
  left: 8px;
  top: 50%;
  transform: translateY(-50%);
  color: var(--text-tertiary);
  pointer-events: none;
}
.modal-overlay :deep(.select-chevron) {
  position: absolute;
  right: 10px;
  top: 50%;
  transform: translateY(-50%);
  color: var(--text-tertiary);
  pointer-events: none;
  display: flex;
  align-items: center;
}
/* [新增] 左右合并布局样式 */
.modal-overlay :deep(.merged-row) {
  display: flex;
  align-items: stretch;
  gap: 16px;
  background-color: transparent;
  padding: 4px 0;
}
.modal-overlay :deep(.merged-col) {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
}
/* 强制对齐标题高度并统一字号 */
.modal-overlay :deep(.merged-col .sb-header) {
  height: 24px;
  align-items: center;
  margin-bottom: 6px;
}
.modal-overlay :deep(.merged-col .sb-header .setting-label) {
  font-size: 13px; /* 显式统一字号 */
  color: var(--text-secondary);
}
.modal-overlay :deep(.vertical-divider) {
  width: 1px;
  background-color: var(--border-color);
  margin: 4px 0;
}
/* Handoff/GC 设置页共享：紧凑布局 */
.modal-overlay :deep(.plan-settings-compact-body) {
  display: flex;
  flex-direction: column;
  gap: 1px;
  margin-top: -8px;
}
.modal-overlay :deep(.plan-settings-compact-block) {
  gap: 2px;
}
.modal-overlay :deep(.plan-settings-compact-body .merged-row) {
  padding: 1px 0;
}
.modal-overlay :deep(.plan-settings-compact-hint) {
  color: var(--text-tertiary) !important;
  font-size: 11px;
  line-height: 1.2;
  margin-top: 1px;
  font-weight: 400;
}
.modal-overlay :deep(.plan-settings-compact-body .modal-footer) {
  padding-top: 4px;
}
.modal-overlay :deep(.tall-input-wrapper) {
  flex: 1; /* 撑满剩余高度 */
  display: flex;
  align-items: center; /* 垂直居中输入框 */
  position: relative;
  justify-content: center; /* 水平居中 */
}
.modal-overlay :deep(.tall-input) {
  height: 30px !important;
  width: 100%;
  font-size: 15px !important;
  font-weight: 600;
  padding: 0 32px 0 12px !important; /* 只保留左右 padding */
  text-align: center;
  line-height: normal !important; /* 也是关键，设为 normal 让浏览器自动计算 */
  display: flex; /* 让 placeholder 和文字垂直居中的一种 hack，但在 input 上未必生效，主要靠 flex 父级 */
  align-items: center;
}
.modal-overlay :deep(.large-suffix) {
  font-size: 13px !important; /* 字体微调 */
  right: 12px !important;
  top: 50%;
  transform: translateY(-50%);
  color: var(--text-tertiary);
  pointer-events: none;
  position: absolute;
}
.modal-overlay :deep(.switch-col-stack) {
  display: flex;
  flex-direction: column;
  justify-content: center; /* 居中分布 */
  flex: 1;
  gap: 8px; /* 间距 */
}
.modal-overlay :deep(.switch-item.compact) {
  min-height: 24px;
}
.modal-overlay :deep(.compact-switch) {
  transform: scale(0.9); /* 稍微缩小一点适应紧凑布局 */
  transform-origin: right center;
}
</style>
