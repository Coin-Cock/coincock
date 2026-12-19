<script setup>
import { computed, ref, watch } from 'vue'
import { onPageRefreshMounted as onMounted, usePageRefreshStatus } from '@/composables/app/usePageRefresh'
import { tGlobal } from '@/i18n'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import {
  createLooseVerticalDragWindowController,
  resolveLooseVerticalDropTarget,
} from '@/composables/shared/useLooseVerticalDragDrop'
import { useViewportDragAutoScroll } from '@/composables/shared/useViewportDragAutoScroll'
import { formatDateTimeInAppTimeZone } from '@/utils/appDateTime'
import {
  HYPERLIQUID_HIP3_SUBNET_ORDER_KEY,
  HYPERLIQUID_MAINNET_NETWORK,
  HYPERLIQUID_TESTNET_NETWORK,
  buildHyperliquidHip3Subnets,
  compareHyperliquidHip3SubnetByDefaultOrder,
  ensureHyperliquidHip3CatalogBootstrapped,
  getHyperliquidHip3NetworkSnapshot,
  hasCustomizedHyperliquidHip3SubnetOrder,
  persistHyperliquidHip3VisibleNetwork,
  readHyperliquidHip3SubnetOrder,
  readHyperliquidHip3VisibleNetwork,
  refreshHyperliquidHip3Catalog,
  sortHyperliquidHip3Subnets,
  updateHyperliquidHip3CatalogSettings,
  useHyperliquidHip3Catalog,
} from '@/composables/tools/useHyperliquidHip3Catalog'

const HYPERLIQUID_HIP3_REFRESH_INTERVAL_DEFAULT_DAYS = 1
const HYPERLIQUID_HIP3_SUBNET_EXPANDED_KEY = 'trade_hyperliquid_hip3_subnet_expanded_v1'

const { catalogSnapshot, isRefreshing, refreshError } = useHyperliquidHip3Catalog()
const isPageRefreshing = usePageRefreshStatus()

const draggedSubnetKey = ref('')
const dropSubnetKey = ref('')
const dropPosition = ref('after')
const subnetListRef = ref(null)
const subnetOrder = ref(readHyperliquidHip3SubnetOrder())
const expandedSubnetMap = ref(readExpandedSubnetMap())
const selectedNetwork = ref(readHyperliquidHip3VisibleNetwork())
const refreshIntervalDraft = ref('')
const refreshIntervalSaving = ref(false)
const refreshIntervalFocused = ref(false)
const localErrorText = ref('')
const {
  startViewportDragAutoScroll,
  updateViewportDragAutoScroll,
  stopViewportDragAutoScroll,
} = useViewportDragAutoScroll()
const subnetDragWindowController = createLooseVerticalDragWindowController({
  isActive: () => Boolean(draggedSubnetKey.value),
  onDragOver: handleSubnetWindowDragOver,
  onDrop: handleSubnetWindowDrop,
  onDragEnd: () => clearDragState(),
})

const activeNetworkSnapshot = computed(
  () => getHyperliquidHip3NetworkSnapshot(catalogSnapshot.value, selectedNetwork.value) || null,
)
const errorText = computed(() => localErrorText.value || refreshError.value || '')
const totalCount = computed(() => Number(activeNetworkSnapshot.value?.count || 0))
const runtimeRefreshIntervalDays = computed(() => {
  const numeric = Number.parseInt(catalogSnapshot.value?.refresh_interval_days, 10)
  return Number.isFinite(numeric) && numeric > 0 ? numeric : HYPERLIQUID_HIP3_REFRESH_INTERVAL_DEFAULT_DAYS
})
const hip3RefreshIntervalPlaceholder = String(HYPERLIQUID_HIP3_REFRESH_INTERVAL_DEFAULT_DAYS)
const rawSubnets = computed(() => buildHyperliquidHip3Subnets(catalogSnapshot.value))
const defaultOrderedSubnets = computed(() =>
  [...rawSubnets.value].sort(compareHyperliquidHip3SubnetByDefaultOrder),
)
const visibleSubnets = computed(() =>
  sortHyperliquidHip3Subnets(rawSubnets.value, subnetOrder.value).filter(
    (item) => String(item.network || '').trim() === selectedNetwork.value,
  ),
)

const hasCustomizedSubnetOrder = computed(() => {
  return hasCustomizedHyperliquidHip3SubnetOrder(rawSubnets.value, subnetOrder.value)
})

const normalizeRefreshIntervalText = (raw) => {
  const digits = String(raw ?? '').replace(/[^\d]/g, '')
  if (!digits) return ''
  const parsed = Number.parseInt(digits, 10)
  return Number.isFinite(parsed) && parsed > 0 ? String(parsed) : ''
}

const parsedRefreshIntervalDays = computed(() => {
  const parsed = Number.parseInt(refreshIntervalDraft.value, 10)
  return Number.isFinite(parsed) && parsed > 0 ? parsed : null
})
const formatHip3RefreshIntervalDraftValue = (rawValue) => {
  const parsed = Number.parseInt(rawValue, 10)
  const normalized =
    Number.isFinite(parsed) && parsed > 0
      ? parsed
      : HYPERLIQUID_HIP3_REFRESH_INTERVAL_DEFAULT_DAYS
  return normalized === HYPERLIQUID_HIP3_REFRESH_INTERVAL_DEFAULT_DAYS ? '' : String(normalized)
}

const isRefreshIntervalDirty = computed(() => {
  if (!refreshIntervalDraft.value) return false
  return String(parsedRefreshIntervalDays.value || '') !== String(runtimeRefreshIntervalDays.value)
})

const canSaveRefreshInterval = computed(() => {
  return Boolean(
    !refreshIntervalSaving.value &&
      parsedRefreshIntervalDays.value &&
      parsedRefreshIntervalDays.value === Number(parsedRefreshIntervalDays.value) &&
      parsedRefreshIntervalDays.value > 0 &&
      isRefreshIntervalDirty.value,
  )
})

function persistSubnetOrder(nextOrder) {
  if (typeof localStorage === 'undefined') return
  try {
    localStorage.setItem(HYPERLIQUID_HIP3_SUBNET_ORDER_KEY, JSON.stringify(nextOrder))
  } catch {
    // ignore
  }
}

function clearPersistedSubnetOrder() {
  if (typeof localStorage === 'undefined') return
  try {
    localStorage.removeItem(HYPERLIQUID_HIP3_SUBNET_ORDER_KEY)
  } catch {
    // ignore
  }
}

function updateSubnetOrder(nextOrder) {
  subnetOrder.value = Array.isArray(nextOrder) ? [...nextOrder] : []
  persistSubnetOrder(subnetOrder.value)
}

function readExpandedSubnetMap() {
  if (typeof localStorage === 'undefined') return {}
  try {
    const raw = localStorage.getItem(HYPERLIQUID_HIP3_SUBNET_EXPANDED_KEY)
    const parsed = JSON.parse(raw || '{}')
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) return {}
    return Object.fromEntries(
      Object.entries(parsed).map(([key, value]) => [String(key), Boolean(value)]),
    )
  } catch {
    return {}
  }
}

function persistExpandedSubnetMap(value) {
  if (typeof localStorage === 'undefined') return
  try {
    localStorage.setItem(HYPERLIQUID_HIP3_SUBNET_EXPANDED_KEY, JSON.stringify(value || {}))
  } catch {
    // ignore
  }
}

function syncExpandedSubnets(items) {
  const currentKeys = Array.isArray(items)
    ? items.map((item) => String(item?.order_key || '').trim()).filter(Boolean)
    : []
  if (!currentKeys.length) return

  const nextMap = {}
  for (const subnetKey of currentKeys) {
    if (Object.prototype.hasOwnProperty.call(expandedSubnetMap.value, subnetKey)) {
      nextMap[subnetKey] = Boolean(expandedSubnetMap.value[subnetKey])
      continue
    }
    nextMap[subnetKey] = true
  }

  for (const [subnetKey, expanded] of Object.entries(expandedSubnetMap.value)) {
    const normalizedSubnetKey = String(subnetKey || '').trim()
    if (!normalizedSubnetKey || Object.prototype.hasOwnProperty.call(nextMap, normalizedSubnetKey)) {
      continue
    }
    nextMap[normalizedSubnetKey] = Boolean(expanded)
  }

  if (JSON.stringify(expandedSubnetMap.value) === JSON.stringify(nextMap)) return
  expandedSubnetMap.value = nextMap
  persistExpandedSubnetMap(nextMap)
}

const isSubnetExpanded = (subnetKey) => expandedSubnetMap.value[String(subnetKey || '').trim()] !== false

function toggleSubnetExpanded(subnetKey) {
  const key = String(subnetKey || '').trim()
  if (!key) return
  const nextMap = {
    ...expandedSubnetMap.value,
    [key]: !isSubnetExpanded(key),
  }
  expandedSubnetMap.value = nextMap
  persistExpandedSubnetMap(nextMap)
}

function formatTime(value) {
  return formatDateTimeInAppTimeZone(value, { fallback: '--' })
}

function getNetworkLabel(networkKey) {
  return String(networkKey || '').trim() === 'testnet'
    ? tGlobal('ui.app.text.utility_tool_hyperliquid_hip3_source_testnet')
    : tGlobal('ui.app.text.utility_tool_hyperliquid_hip3_source_mainnet')
}

function updateSelectedNetwork(nextNetwork) {
  selectedNetwork.value = persistHyperliquidHip3VisibleNetwork(nextNetwork)
}

function syncRefreshIntervalDraft() {
  if (refreshIntervalSaving.value) return
  if (refreshIntervalFocused.value) return
  if (isRefreshIntervalDirty.value) return
  refreshIntervalDraft.value = formatHip3RefreshIntervalDraftValue(runtimeRefreshIntervalDays.value)
}

function handleRefreshIntervalInput(event) {
  refreshIntervalDraft.value = normalizeRefreshIntervalText(event?.target?.value)
}

function handleRefreshIntervalFocus() {
  refreshIntervalFocused.value = true
}

function handleRefreshIntervalBlur() {
  refreshIntervalFocused.value = false
}

function clearDragState() {
  draggedSubnetKey.value = ''
  dropSubnetKey.value = ''
  dropPosition.value = 'after'
  subnetDragWindowController.stop()
  stopViewportDragAutoScroll()
}

function handleDragStart(subnetKey, event) {
  draggedSubnetKey.value = subnetKey
  dropSubnetKey.value = subnetKey
  dropPosition.value = 'after'
  subnetDragWindowController.start()
  startViewportDragAutoScroll(event)
  if (event?.dataTransfer) {
    event.dataTransfer.effectAllowed = 'move'
    event.dataTransfer.dropEffect = 'move'
    event.dataTransfer.setData('text/plain', subnetKey)
  }
}

function handleDragOver(subnetKey, event) {
  if (!draggedSubnetKey.value) return
  updateViewportDragAutoScroll(event)
  event.preventDefault()
  if (event?.dataTransfer) {
    event.dataTransfer.dropEffect = 'move'
  }

  updateSubnetDropTarget(event.clientY, subnetKey)
}

function handleDrop(subnetKey, event) {
  if (!draggedSubnetKey.value) return
  event.preventDefault()

  const sourceKey = draggedSubnetKey.value
  const targetKey = subnetKey && subnetKey !== sourceKey ? subnetKey : dropSubnetKey.value
  if (!sourceKey || sourceKey === targetKey) {
    clearDragState()
    return
  }

  const currentOrder = visibleSubnets.value.map((item) => item.order_key)
  const sourceIndex = currentOrder.indexOf(sourceKey)
  if (sourceIndex < 0) {
    clearDragState()
    return
  }

  const nextOrder = [...currentOrder]
  nextOrder.splice(sourceIndex, 1)

  let targetIndex = nextOrder.indexOf(targetKey)
  if (targetIndex < 0) {
    clearDragState()
    return
  }
  if (dropPosition.value === 'after') {
    targetIndex += 1
  }

  nextOrder.splice(targetIndex, 0, sourceKey)
  updateSubnetOrder(nextOrder)
  clearDragState()
}

function resolveSubnetDropTarget(clientY) {
  return resolveLooseVerticalDropTarget({
    containerEl: subnetListRef.value,
    itemSelector: '[data-subnet-key]',
    sourceId: draggedSubnetKey.value,
    clientY,
    getItemId: (element) => element?.dataset?.subnetKey,
  })
}

function updateSubnetDropTarget(clientY, fallbackSubnetKey = '') {
  const match = resolveSubnetDropTarget(clientY)
  if (match) {
    dropSubnetKey.value = match.targetId
    dropPosition.value = match.placement
    return true
  }
  const normalizedFallback = String(fallbackSubnetKey || '').trim()
  if (normalizedFallback && normalizedFallback !== draggedSubnetKey.value) {
    dropSubnetKey.value = normalizedFallback
    return true
  }
  return false
}

function handleSubnetWindowDragOver(event) {
  updateViewportDragAutoScroll(event)
  return updateSubnetDropTarget(Number(event?.clientY))
}

function handleSubnetWindowDrop(event) {
  if (!dropSubnetKey.value || dropSubnetKey.value === draggedSubnetKey.value) {
    updateSubnetDropTarget(Number(event?.clientY))
  }
  if (!dropSubnetKey.value || dropSubnetKey.value === draggedSubnetKey.value) return false
  handleDrop(dropSubnetKey.value, event)
  return true
}

function handleDragEnd() {
  clearDragState()
}

const handleRefresh = async () => {
  localErrorText.value = ''
  try {
    await refreshHyperliquidHip3Catalog()
  } catch {
    // 工具页直接展示错误摘要，不额外弹窗
  }
}

const saveRefreshInterval = async () => {
  if (!canSaveRefreshInterval.value) return
  refreshIntervalSaving.value = true
  localErrorText.value = ''
  const submittedDraft = refreshIntervalDraft.value
  try {
    const snapshot = await updateHyperliquidHip3CatalogSettings({
      refreshIntervalDays: parsedRefreshIntervalDays.value,
    })
    const nextDays = Number.parseInt(snapshot?.refresh_interval_days, 10)
    if (refreshIntervalDraft.value === submittedDraft) {
      refreshIntervalDraft.value = formatHip3RefreshIntervalDraftValue(
        Number.isFinite(nextDays) && nextDays > 0
          ? nextDays
          : parsedRefreshIntervalDays.value,
      )
    }
  } catch (error) {
    if (refreshIntervalDraft.value === submittedDraft) {
      localErrorText.value = tGlobal('ui.app.text.utility_tool_hyperliquid_hip3_interval_save_failed_param0', {
        p0: error?.response?.data?.detail || error?.message || '-',
      })
    }
  } finally {
    refreshIntervalSaving.value = false
  }
}

watch(
  defaultOrderedSubnets,
  (nextSubnets) => {
    syncExpandedSubnets(nextSubnets)
    if (!hasCustomizedSubnetOrder.value) {
      if (subnetOrder.value.length) {
        subnetOrder.value = []
        clearPersistedSubnetOrder()
      }
      return
    }

    const nextKeys = nextSubnets.map((item) => item.order_key)
    const mergedOrder = subnetOrder.value.filter((key) => nextKeys.includes(key))
    nextKeys.forEach((key) => {
      if (!mergedOrder.includes(key)) mergedOrder.push(key)
    })

    if (JSON.stringify(mergedOrder) !== JSON.stringify(subnetOrder.value)) {
      updateSubnetOrder(mergedOrder)
    }
  },
  { immediate: true },
)

watch(
  runtimeRefreshIntervalDays,
  () => {
    syncRefreshIntervalDraft()
  },
  { immediate: true },
)

onMounted(() => {
  return ensureHyperliquidHip3CatalogBootstrapped({ reload: isPageRefreshing() })
})
</script>

<template>
  <section class="trade-panel hip3-tool">
    <div class="hip3-tool__header">
      <div>
        <div class="hip3-tool__title">
          <span>{{ $t('ui.app.text.utility_tool_hyperliquid_hip3_title') }}</span>
          <InfoIcon
            :title="$t('ui.app.text.utility_tool_hyperliquid_hip3_tooltip_title')"
            width="360px"
          >
            <div class="tt-desc premium-setting-tooltip-text">
              {{ $t('ui.app.text.utility_tool_hyperliquid_hip3_tooltip_desc') }}
            </div>
            <div class="tt-divider-small"></div>

            <div class="tt-item premium-setting-tooltip-text">
              {{ $t('ui.app.text.utility_tool_hyperliquid_hip3_tooltip_submit_title') }}<br />
              {{ $t('ui.app.text.utility_tool_hyperliquid_hip3_tooltip_submit_desc') }}
            </div>
            <div class="tt-divider-small"></div>
            <div class="tt-desc premium-setting-tooltip-text">
              {{ $t('ui.app.text.utility_tool_hyperliquid_hip3_intro') }}
            </div>
            <div class="tt-note premium-setting-tooltip-text">
              {{ $t('ui.app.text.utility_tool_hyperliquid_hip3_intro_note') }}
            </div>
          </InfoIcon>
        </div>
      </div>
    </div>

    <div class="hip3-tool__toolbar">
      <div class="hip3-tool__network-toggle" role="radiogroup">
        <input
          id="hip3-network-mainnet"
          type="radio"
          name="hip3Network"
          :value="HYPERLIQUID_MAINNET_NETWORK"
          :checked="selectedNetwork === HYPERLIQUID_MAINNET_NETWORK"
          @change="updateSelectedNetwork(HYPERLIQUID_MAINNET_NETWORK)"
        />
        <label class="hip3-tool__network-option" for="hip3-network-mainnet">
          {{ $t('ui.app.text.utility_tool_hyperliquid_hip3_network_mainnet') }}
        </label>

        <input
          id="hip3-network-testnet"
          type="radio"
          name="hip3Network"
          :value="HYPERLIQUID_TESTNET_NETWORK"
          :checked="selectedNetwork === HYPERLIQUID_TESTNET_NETWORK"
          @change="updateSelectedNetwork(HYPERLIQUID_TESTNET_NETWORK)"
        />
        <label class="hip3-tool__network-option" for="hip3-network-testnet">
          {{ $t('ui.app.text.utility_tool_hyperliquid_hip3_network_testnet') }}
        </label>
      </div>

      <div class="hip3-tool__summary-controls">
        <span class="hip3-tool__summary-control-label">
          {{ $t('ui.app.text.settings_position_data_refresh_interval_label') }}
        </span>
        <div class="input-wrapper hip3-tool__summary-input suffix-input settings-inline-input-shell">
          <input
            :value="refreshIntervalDraft"
            type="text"
            class="no-border"
            inputmode="numeric"
            spellcheck="false"
            :placeholder="hip3RefreshIntervalPlaceholder"
            @input="handleRefreshIntervalInput"
            @focus="handleRefreshIntervalFocus"
            @blur="handleRefreshIntervalBlur"
            @keydown.enter.prevent="saveRefreshInterval"
          />
          <span class="suffix settings-inline-input-shell__suffix hip3-tool__summary-input-suffix">
            {{ $t('ui.app.text.utility_tool_hyperliquid_hip3_refresh_interval_suffix') }}
          </span>
        </div>
        <button
          type="button"
          class="hip3-tool__summary-save-btn"
          :disabled="!canSaveRefreshInterval"
          :data-settings-dirty="isRefreshIntervalDirty && !refreshIntervalSaving || undefined"
          @click="saveRefreshInterval"
        >
          {{ $t('ui.app.text.settings_position_data_save_button') }}
        </button>
        <button
          type="button"
          class="hip3-tool__refresh-btn"
          :disabled="isRefreshing"
          @click="handleRefresh"
        >
          {{
            isRefreshing
              ? $t('ui.app.text.utility_tool_hyperliquid_hip3_refreshing')
              : $t('ui.app.text.utility_tool_hyperliquid_hip3_refresh')
          }}
        </button>
      </div>
    </div>

    <div v-if="errorText" class="hip3-tool__error">
      {{ errorText }}
    </div>

    <div class="hip3-tool__detail-region">
      <div v-if="visibleSubnets.length" ref="subnetListRef" class="hip3-tool__subnet-list">
        <section
          v-for="subnet in visibleSubnets"
          :key="subnet.order_key"
          :data-subnet-key="subnet.order_key"
          class="hip3-tool__subnet"
          :class="{
            'is-collapsed': !isSubnetExpanded(subnet.order_key),
            'is-dragging': draggedSubnetKey === subnet.order_key,
            'has-drop-indicator-before':
              dropSubnetKey === subnet.order_key && dropPosition === 'before',
            'has-drop-indicator-after':
              dropSubnetKey === subnet.order_key && dropPosition === 'after',
          }"
          draggable="true"
          @dragstart="handleDragStart(subnet.order_key, $event)"
          @dragover="handleDragOver(subnet.order_key, $event)"
          @drop="handleDrop(subnet.order_key, $event)"
          @dragend="handleDragEnd"
        >
          <header class="hip3-tool__subnet-header">
            <div class="hip3-tool__subnet-title-wrap">
              <div class="hip3-tool__subnet-title-row">
                <h3 class="hip3-tool__subnet-title">{{ subnet.label }}</h3>
                <span class="settings-context-chip">{{ getNetworkLabel(subnet.network) }}</span>
                <span v-if="subnet.network_stale" class="hip3-tool__stale-chip">
                  {{ $t('ui.app.text.utility_tool_hyperliquid_hip3_stale') }}
                </span>
              </div>
            </div>

            <div class="hip3-tool__subnet-meta">
              <div class="hip3-tool__subnet-count">{{ subnet.count }}</div>
              <button
                type="button"
                class="hip3-tool__subnet-toggle-btn"
                draggable="false"
                :title="
                  isSubnetExpanded(subnet.order_key)
                    ? $t('ui.app.text.settings_position_data_collapse')
                    : $t('ui.app.text.settings_position_data_expand')
                "
                :aria-label="
                  isSubnetExpanded(subnet.order_key)
                    ? $t('ui.app.text.settings_position_data_collapse')
                    : $t('ui.app.text.settings_position_data_expand')
                "
                @click.stop="toggleSubnetExpanded(subnet.order_key)"
              >
                <svg
                  viewBox="0 0 24 24"
                  fill="none"
                  class="hip3-tool__subnet-chevron"
                  :class="{ 'is-collapsed': !isSubnetExpanded(subnet.order_key) }"
                >
                  <path
                    d="M6 9l6 6 6-6"
                    stroke="currentColor"
                    stroke-width="2"
                    stroke-linecap="round"
                    stroke-linejoin="round"
                  />
                </svg>
              </button>
            </div>
          </header>

          <div v-if="isSubnetExpanded(subnet.order_key) && subnet.pairs.length" class="hip3-tool__pairs">
            <span
              v-for="pair in subnet.pairs"
              :key="`${subnet.order_key}:${pair}`"
              class="hip3-tool__pair account-radio-label settings-panel-preferences__chip-label"
            >
              {{ pair }}
            </span>
          </div>
        </section>
      </div>

      <div v-else class="hip3-tool__empty">
        {{ $t('ui.app.text.utility_tool_hyperliquid_hip3_empty') }}
      </div>

      <div class="hip3-tool__summary-text hip3-tool__summary-text--footer">
        <span
          >{{ $t('ui.app.text.utility_tool_hyperliquid_hip3_count') }}:
          <strong>{{ totalCount }}</strong></span
        >
        <span class="hip3-tool__summary-dot">·</span>
        <span
          >{{ $t('ui.app.text.utility_tool_hyperliquid_hip3_last_updated') }}:
          <strong>{{ formatTime(activeNetworkSnapshot?.updated_at) }}</strong></span
        >
      </div>
    </div>
  </section>
</template>

<style scoped>
.hip3-tool {
  --hip3-pair-text-color: color-mix(in srgb, var(--text-secondary) 82%, var(--text-primary));
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 14px;
}

:global([data-theme='dark']) .hip3-tool,
:global([data-theme='hyperliquid']) .hip3-tool {
  --hip3-pair-text-color: #fff;
}

.hip3-tool__header {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  align-items: flex-start;
}

.hip3-tool__title {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 18px;
  font-weight: 700;
  color: var(--text-primary);
}

.hip3-tool__title :deep(.info-tooltip) {
  left: 0;
  transform: none;
  max-width: min(360px, calc(100vw - 48px));
}

.hip3-tool__title :deep(.info-tooltip)::after {
  left: 9px;
  margin-left: 0;
}

.hip3-tool__toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
}

.hip3-tool__summary-controls {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  justify-content: flex-end;
  margin-left: auto;
}

.hip3-tool__summary-control-label {
  flex: 0 0 auto;
  display: inline-flex;
  align-items: center;
  min-height: 24px;
  font-size: 12px;
  line-height: 1.2;
  color: var(--text-secondary);
  white-space: nowrap;
}

.hip3-tool__summary-input {
  width: 108px;
  min-width: 108px;
  height: auto;
  min-height: 0;
  padding: 3px 12px;
}

.hip3-tool__summary-input :deep(input) {
  text-align: right;
  font-size: 12px;
  height: auto;
  line-height: 1.2;
}

.hip3-tool__summary-input-suffix {
  display: inline-flex;
  align-items: center;
  height: 100%;
  font-size: 11px;
  color: var(--text-secondary);
  margin-left: 4px;
  flex-shrink: 0;
}

.hip3-tool__summary-save-btn {
  flex: 0 0 auto;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 0;
  padding: 3px 12px;
  border-radius: 6px;
  border: 1px solid var(--border-color);
  background: var(--bg-card);
  color: var(--text-primary);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition:
    border-color 0.2s ease,
    color 0.2s ease,
    background-color 0.2s ease;
}

.hip3-tool__summary-save-btn:hover:not(:disabled) {
  border-color: var(--accent-gold);
  color: var(--accent-gold);
}

.hip3-tool__summary-save-btn:disabled {
  opacity: 0.55;
  color: var(--text-tertiary);
  cursor: not-allowed;
}

.hip3-tool__summary-text {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  min-height: 24px;
  font-size: 11px;
  color: var(--text-secondary);
  line-height: 1.2;
}

.hip3-tool__summary-text strong {
  color: var(--text-primary);
  font-size: 11px;
  font-weight: 700;
  margin-left: 2px;
}

.hip3-tool__summary-dot {
  opacity: 0.4;
  font-weight: bold;
}

.hip3-tool__summary-text--footer {
  width: 100%;
  justify-content: flex-end;
  margin-top: 2px;
  text-align: right;
}

.hip3-tool__network-toggle {
  box-sizing: border-box;
  position: relative;
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  min-width: 120px;
  min-height: 0;
  border: 1px solid var(--border-color);
  border-radius: 6px;
  background: color-mix(in srgb, var(--bg-input) 80%, transparent);
  padding: 1px;
}

.hip3-tool__network-toggle input {
  position: absolute;
  opacity: 0;
  pointer-events: none;
}

.hip3-tool__network-option {
  box-sizing: border-box;
  flex: 1 1 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  white-space: nowrap;
  min-height: 0;
  margin: 0;
  padding: 3px 10px;
  border-radius: 5px;
  font-size: 11px;
  font-weight: 500;
  line-height: 1.2;
  color: var(--text-secondary);
  cursor: pointer;
  user-select: none;
  transition: all 0.2s ease;
}

.hip3-tool__network-option:hover {
  color: var(--text-primary);
}

.hip3-tool__network-toggle input:checked + .hip3-tool__network-option {
  color: var(--text-primary);
  font-weight: 600;
  background: color-mix(in srgb, var(--text-primary) 12%, var(--bg-card));
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.3), 0 0 0 1px color-mix(in srgb, var(--border-color) 15%, transparent);
}

.hip3-tool__refresh-btn {
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 0;
  padding: 3px 10px;
  line-height: 1.2;
  font-size: 11px;
  font-weight: 600;
  color: var(--accent-gold);
  background: transparent;
  border: 1px solid var(--accent-gold);
  border-radius: 6px;
  cursor: pointer;
  box-shadow: 0 0 6px color-mix(in srgb, var(--accent-gold) 30%, transparent);
  transition: all 0.2s ease;
}

.hip3-tool__refresh-btn:hover:not(:disabled) {
  filter: brightness(1.15);
  background: color-mix(in srgb, var(--accent-gold) 10%, transparent);
  transform: translateY(-1px);
}

.hip3-tool__refresh-btn:active:not(:disabled) {
  transform: translateY(0);
}

.hip3-tool__refresh-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
  filter: grayscale(1);
  box-shadow: none;
}

.hip3-tool__error {
  padding: 10px 12px;
  border: 1px solid rgba(220, 106, 106, 0.35);
  border-radius: 10px;
  background: rgba(220, 106, 106, 0.08);
  color: #ffb0b0;
  font-size: 12px;
  line-height: 1.6;
}

.hip3-tool__detail-region {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.hip3-tool__subnet-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.hip3-tool__subnet {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 8px 12px 12px;
  border: 1px solid var(--border-color);
  border-radius: 12px;
  background: color-mix(in srgb, var(--bg-card) 84%, transparent);
  cursor: grab;
  transition:
    border-color 0.2s ease,
    box-shadow 0.2s ease,
    transform 0.2s ease,
    opacity 0.2s ease;
}

.hip3-tool__subnet:hover {
  border-color: color-mix(in srgb, var(--accent-gold) 34%, var(--border-color));
}

.hip3-tool__subnet.is-dragging {
  opacity: 0.62;
  transform: scale(0.995);
  cursor: grabbing;
}

.hip3-tool__subnet.is-collapsed {
  gap: 0;
}

.hip3-tool__subnet.has-drop-indicator-before::after,
.hip3-tool__subnet.has-drop-indicator-after::after {
  content: '';
  position: absolute;
  left: 14px;
  right: 14px;
  height: 2px;
  border-radius: 999px;
  background: var(--drag-drop-indicator-color);
  box-shadow: var(--drag-drop-indicator-shadow);
}

.hip3-tool__subnet.has-drop-indicator-before::after {
  top: -1px;
}

.hip3-tool__subnet.has-drop-indicator-after::after {
  bottom: -1px;
}

.hip3-tool__subnet-header {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  align-items: center;
}

.hip3-tool__subnet-title-wrap {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
}

.hip3-tool__subnet-title-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.hip3-tool__subnet-title {
  margin: 0;
  font-size: 15px;
  color: var(--text-primary);
}

.hip3-tool__subnet-title-row .settings-context-chip {
  border-color: color-mix(in srgb, var(--accent-blue-base) 38%, var(--border-color));
  background: color-mix(in srgb, var(--accent-blue-base) 10%, transparent);
  color: color-mix(in srgb, var(--accent-blue-base) 72%, var(--text-primary));
}

.hip3-tool__stale-chip {
  display: inline-flex;
  align-items: center;
  min-height: 22px;
  padding: 0 8px;
  border-radius: 999px;
  background: rgba(246, 191, 38, 0.12);
  color: #f6bf26;
  font-size: 10px;
  font-weight: 700;
}

.hip3-tool__subnet-meta {
  display: flex;
  flex-direction: row;
  align-items: center;
  justify-content: flex-end;
  gap: 6px;
  flex-shrink: 0;
}

.hip3-tool__subnet-count {
  font-size: 14px;
  font-weight: 700;
  color: var(--text-primary);
}

.hip3-tool__subnet-toggle-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  padding: 0;
  border: none;
  border-radius: 6px;
  background: none;
  color: var(--text-secondary);
  cursor: pointer;
  transition:
    color 0.2s ease,
    transform 0.2s ease;
}

.hip3-tool__subnet-toggle-btn:hover {
  color: var(--accent-gold);
  transform: translateY(-1px);
}

.hip3-tool__subnet-chevron {
  width: 14px;
  height: 14px;
  flex: 0 0 auto;
  transition: transform 0.2s ease, color 0.2s ease;
}

.hip3-tool__subnet-chevron.is-collapsed {
  transform: rotate(-90deg);
}

.hip3-tool__pairs {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.hip3-tool__pair {
  display: inline-flex;
  align-items: center;
  cursor: default;
  border-color: color-mix(in srgb, var(--border-color) 82%, var(--text-secondary) 18%);
  background: color-mix(in srgb, var(--bg-input) 92%, var(--bg-card));
  color: var(--hip3-pair-text-color);
}

.hip3-tool__empty {
  padding: 18px 14px;
  border: 1px dashed var(--border-color);
  border-radius: 10px;
  color: var(--text-secondary);
  font-size: 12px;
  text-align: center;
}

@media (max-width: 900px) {
  .hip3-tool__summary-compact {
    flex-direction: column;
    align-items: stretch;
  }

  .hip3-tool__summary-controls {
    flex-wrap: wrap;
    align-items: stretch;
  }

  .hip3-tool__summary-input {
    flex: 1 1 96px;
  }

  .hip3-tool__summary-actions {
    justify-content: space-between;
  }

  .hip3-tool__subnet-header {
    flex-direction: column;
    align-items: stretch;
  }

  .hip3-tool__subnet-meta {
    align-items: flex-start;
  }
}
</style>
