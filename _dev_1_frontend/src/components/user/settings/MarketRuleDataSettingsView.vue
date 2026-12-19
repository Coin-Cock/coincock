<script setup>
import { computed, onBeforeUnmount, onDeactivated, ref, watch } from 'vue'
import { onPageRefreshMounted as onMounted, onPageRefreshActivated as onActivated } from '@/composables/app/usePageRefresh'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import RefreshBtn from '@/components/shared/RefreshBtn.vue'
import TrashButton from '@/components/shared/TrashButton.vue'
import api from '@/services/api/client'
import { tGlobal } from '@/i18n'
import { useMarketRuleDataRuntimeStore } from '@/composables/market/useMarketRuleDataRuntimeStore'
import { createLooseVerticalDragWindowController, resolveLooseVerticalDropTarget } from '@/composables/shared/useLooseVerticalDragDrop'
import { useViewportDragAutoScroll } from '@/composables/shared/useViewportDragAutoScroll'

const { settingsSnapshot, settingsLoading, runtimeSummary, runtimeLoading, errorText: storeError,
  retainRuntimePolling, releaseRuntimePolling, updateSettings, loadRuntimeSummary } = useMarketRuleDataRuntimeStore()
const SUBSCRIPTION_ORDER_STORAGE_KEY = 'trade_settings_market_rule_order'
const SUBSCRIPTION_EXPANDED_STORAGE_KEY = 'trade_settings_market_rule_expanded'
const TASK_ALIAS_STORAGE_KEY = 'task_aliases'
const PLAN_ALIAS_STORAGE_KEY = 'plan_aliases'
const expandedFeedMap = ref(readExpandedFeedMap())
const taskAliasMap = ref({})
const planAliasMap = ref({})
const feedOrderIds = ref(readFeedOrderIds())
const draggingFeedId = ref('')
const dragOverFeedId = ref('')
const dragOverPlacement = ref('before')
const feedListRef = ref(null)
const attached = ref(false)
const localError = ref('')
const actioning = ref('')
const retentionDraft = ref('')
const intervalDraft = ref('')
const savingNumber = ref('')
const errorText = computed(() => localError.value || storeError.value)
const subscriptionEnabled = computed(() => Boolean(settingsSnapshot.value.enabled))
const runtimeLoaded = computed(() => Boolean(runtimeSummary.value.updated_at))
const enableOptions = [
  { id: 'enabled', value: true, labelKey: 'ui.app.text.settings_subscription_data_enabled_option' },
  { id: 'disabled', value: false, labelKey: 'ui.app.text.settings_subscription_data_disabled_option' },
]
const orderedSubscriptionItems = computed(() => {
  const order = new Map(feedOrderIds.value.map((id, index) => [id, index]))
  return [...runtimeSummary.value.items].sort((a, b) =>
    (order.get(a.feed_id) ?? Number.MAX_SAFE_INTEGER) - (order.get(b.feed_id) ?? Number.MAX_SAFE_INTEGER))
})
const { startViewportDragAutoScroll, updateViewportDragAutoScroll, stopViewportDragAutoScroll } = useViewportDragAutoScroll()
let dragGhostEl = null
const feedDragWindowController = createLooseVerticalDragWindowController({
  isActive: () => Boolean(draggingFeedId.value), onDragOver: handleFeedWindowDragOver,
  onDrop: handleFeedWindowDrop, onDragEnd: () => clearDragState(),
})
const handleEnabledChange = async (enabled) => {
  try { await updateSettings({ enabled }) } catch { /* 错误由共享设置状态展示。 */ }
}
const numberDirty = (key, draft, defaultValue) => Number(draft === '' ? defaultValue : draft) !== Number(settingsSnapshot.value[key])
const saveNumber = async (key, draft, defaultValue) => {
  if (savingNumber.value) return
  const value = draft === '' ? defaultValue : Number(draft)
  if (!Number.isFinite(value) || value <= 0 || value > 36500) {
    localError.value = tGlobal('ui.app.text.market_rule_data_invalid_interval')
    return
  }
  localError.value = ''
  savingNumber.value = key
  try {
    await updateSettings({ [key]: value })
  } catch {
    // 错误由共享设置状态展示。
  } finally {
    savingNumber.value = ''
  }
}
const runAction = async (action, item = null) => {
  if (actioning.value) return
  if (action.startsWith('delete') && !window.confirm(tGlobal(
    item ? 'ui.app.text.market_rule_data_delete_confirm' : 'ui.app.text.market_rule_data_delete_all_confirm',
    { symbol: item?.symbol || '' },
  ))) return
  actioning.value = item?.feed_id || action
  localError.value = ''
  try {
    const { data } = await api.post('/market-rule-data/' + action, item ? { rule_id: item.feed_id } : {}, { timeout: 120000 })
    if (data.failed_count) localError.value = tGlobal('ui.app.text.market_rule_data_partial_failed', { count: data.failed_count })
    await loadRuntimeSummary()
  } catch {
    localError.value = tGlobal('ui.app.text.market_rule_data_action_failed')
  } finally {
    actioning.value = ''
  }
}
const ruleFields = [
  'tick_size',
  'step_size',
  'min_size',
  'min_notional',
  'contract_size',
]
const formatTime = (timestamp) => timestamp ? new Date(timestamp * 1000).toLocaleString() : '--'
const REFERENCE_STRATEGY_LABEL_MAP = Object.freeze({
  ALERT: 'Alert',
  BE: 'BreakEven',
  CHASE: 'Chase',
  COND: 'Cond',
  FLIP: 'Flip',
  LIMIT: 'Limit',
  LIMIT_EX: 'LimitInExchange',
  MANUAL: 'Manual',
  SIGNAL: 'Signal',
  STRANGLE: 'Strangle',
  TRAIL: 'Trail',
  TWAP: 'Twap',
  TWBP: 'Twbp',
  WICK: 'Wick',
  SCALED: 'Scaled',
  CPM: 'CPM',
  CF01: 'CFswing01',
  CF02: 'CFswing02',
  HANDOFF: 'Handoff',
  GC: 'GC',
  GRID01: 'Grid01',
  GRID02: 'Grid02',
  PLAN: 'Plan',
  TASK: 'Task',
})
const marketTagLabel = (type) => tGlobal(type === 'PM'
  ? 'ui.app.text.market_rule_data_prediction_market'
  : type === 'SPOT' ? 'ui.app.text.market_rule_data_spot' : 'ui.app.text.market_rule_data_perp')
const marketSymbolLabel = (item) => item.market_type === 'FUTURES'
  ? item.symbol.replace('/', '-')
  : item.symbol
const formatExchangeLabel = (exchange) => ({ binance: 'Binance', gateio: 'Gate.io', okx: 'OKX',
  bybit: 'Bybit', bitget: 'Bitget', hyperliquid: 'Hyperliquid', polymarket: 'Polymarket' })[exchange] || exchange
const formatReferenceMainTitle = (reference) => {
  if (reference.page) return tGlobal('ui.app.text.market_rule_data_frontend_page')
  const strategyToken = String(reference.strategy_label || '').trim().toUpperCase()
  const strategyLabel = REFERENCE_STRATEGY_LABEL_MAP[strategyToken] || strategyToken || 'Task'
  const taskId = String(reference.task_id || '').trim()
  const planId = String(reference.plan_id || '').trim()
  if (planId && taskId === planId) return `${strategyLabel}-${planId}`
  return `${strategyLabel}-${taskId || '--'}`
}
const formatReferenceAlias = (reference) => {
  if (reference.page) return ''
  const taskId = String(reference.task_id || '').trim()
  const planId = String(reference.plan_id || '').trim()
  if (planId && taskId === planId) {
    const alias = String(planAliasMap.value[planId] || '').trim()
    if (alias) return alias
  }
  const alias = String(taskAliasMap.value[taskId] || '').trim()
  return alias || tGlobal('ui.app.text.market_rule_data_reference_detail', {
    strategy: reference.strategy_label, status: reference.status,
  })
}
const isFeedExpanded = (id) => Boolean(expandedFeedMap.value[id])
const toggleFeedExpanded = (id) => {
  expandedFeedMap.value = { ...expandedFeedMap.value, [id]: !isFeedExpanded(id) }
  persistExpandedFeedMap(expandedFeedMap.value)
}
const attach = async () => {
  if (attached.value) return
  attached.value = true
  syncAliasMaps()
  await retainRuntimePolling()
}
const detach = () => {
  clearDragState()
  if (!attached.value) return
  attached.value = false
  releaseRuntimePolling()
}
watch(() => settingsSnapshot.value.unused_retention_days, (value) => {
  retentionDraft.value = value === 7 ? '' : String(value)
}, { immediate: true })
watch(() => settingsSnapshot.value.update_interval_hours, (value) => {
  intervalDraft.value = value === 24 ? '' : String(value)
}, { immediate: true })
onMounted(attach)
onActivated(attach)
onDeactivated(detach)
onBeforeUnmount(detach)

const readAliasMap = (storageKey) => {
  try {
    const raw = localStorage.getItem(storageKey)
    const parsed = JSON.parse(raw || '{}')
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) return {}
    return parsed
  } catch {
    return {}
  }
}

const syncAliasMaps = () => {
  taskAliasMap.value = readAliasMap(TASK_ALIAS_STORAGE_KEY)
  planAliasMap.value = readAliasMap(PLAN_ALIAS_STORAGE_KEY)
}

function readFeedOrderIds() {
  try {
    const raw = localStorage.getItem(SUBSCRIPTION_ORDER_STORAGE_KEY)
    const parsed = JSON.parse(raw || '[]')
    if (!Array.isArray(parsed)) return []
    return parsed.map((item) => String(item || '').trim()).filter(Boolean)
  } catch {
    return []
  }
}

const persistFeedOrderIds = (value) => {
  try {
    localStorage.setItem(
      SUBSCRIPTION_ORDER_STORAGE_KEY,
      JSON.stringify(Array.isArray(value) ? value : []),
    )
  } catch {
    // ignore localStorage persistence failures
  }
}

function readExpandedFeedMap() {
  try {
    const raw = localStorage.getItem(SUBSCRIPTION_EXPANDED_STORAGE_KEY)
    const parsed = JSON.parse(raw || '{}')
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) return {}
    return Object.fromEntries(
      Object.entries(parsed).map(([key, value]) => [String(key), Boolean(value)]),
    )
  } catch {
    return {}
  }
}

const persistExpandedFeedMap = (value) => {
  try {
    localStorage.setItem(SUBSCRIPTION_EXPANDED_STORAGE_KEY, JSON.stringify(value || {}))
  } catch {
    // ignore localStorage persistence failures
  }
}

const syncFeedOrder = (items) => {
  const currentIds = Array.isArray(items)
    ? items.map((item) => String(item?.feed_id || '').trim()).filter(Boolean)
    : []
  const shouldPruneMissingFeedCache =
    runtimeLoaded.value
  const nextOrder = []
  for (const feedId of feedOrderIds.value) {
    const normalizedFeedId = String(feedId || '').trim()
    if (!normalizedFeedId || nextOrder.includes(normalizedFeedId)) continue
    if (shouldPruneMissingFeedCache && !currentIds.includes(normalizedFeedId)) continue
    nextOrder.push(normalizedFeedId)
  }
  for (const feedId of currentIds) {
    if (!nextOrder.includes(feedId)) nextOrder.push(feedId)
  }
  const currentText = JSON.stringify(feedOrderIds.value)
  const nextText = JSON.stringify(nextOrder)
  if (currentText === nextText) return
  feedOrderIds.value = nextOrder
  persistFeedOrderIds(nextOrder)
}

const syncExpandedFeeds = (items) => {
  const currentIds = Array.isArray(items)
    ? items.map((item) => String(item?.feed_id || '').trim()).filter(Boolean)
    : []
  const shouldPruneMissingFeedCache =
    runtimeLoaded.value

  const nextMap = {}
  for (const feedId of currentIds) {
    if (Object.prototype.hasOwnProperty.call(expandedFeedMap.value, feedId)) {
      nextMap[feedId] = Boolean(expandedFeedMap.value[feedId])
      continue
    }
    nextMap[feedId] = false
  }

  if (!shouldPruneMissingFeedCache) {
    for (const [feedId, expanded] of Object.entries(expandedFeedMap.value)) {
      const normalizedFeedId = String(feedId || '').trim()
      if (!normalizedFeedId || Object.prototype.hasOwnProperty.call(nextMap, normalizedFeedId)) {
        continue
      }
      nextMap[normalizedFeedId] = Boolean(expanded)
    }
  }

  if (JSON.stringify(expandedFeedMap.value) === JSON.stringify(nextMap)) return
  expandedFeedMap.value = nextMap
  persistExpandedFeedMap(nextMap)
}

const clearDragGhost = () => {
  if (!dragGhostEl) return
  dragGhostEl.remove()
  dragGhostEl = null
}

const clearDragState = () => {
  draggingFeedId.value = ''
  dragOverFeedId.value = ''
  dragOverPlacement.value = 'before'
  feedDragWindowController.stop()
  stopViewportDragAutoScroll()
  clearDragGhost()
}

const createDragGhost = (sourceEl, anchor = null) => {
  clearDragGhost()
  const rect = sourceEl.getBoundingClientRect()
  const ghost = sourceEl.cloneNode(true)
  ghost.classList.add('market-rule-data-drag-ghost')
  ghost.style.position = 'fixed'
  ghost.style.top = '-9999px'
  ghost.style.left = '-9999px'
  ghost.style.width = `${Math.round(rect.width)}px`
  ghost.style.height = `${Math.round(rect.height)}px`
  ghost.style.pointerEvents = 'none'
  ghost.style.zIndex = '99999'
  document.body.appendChild(ghost)
  dragGhostEl = ghost
  const anchorX =
    Number.isFinite(anchor?.x) && anchor.x >= 0 ? Math.min(anchor.x, rect.width) : rect.width / 2
  const anchorY =
    Number.isFinite(anchor?.y) && anchor.y >= 0 ? Math.min(anchor.y, rect.height) : rect.height / 2
  return { ghost, rect, anchorX, anchorY }
}

const reorderFeedItems = (sourceFeedId, targetFeedId, placement = 'before') => {
  const sourceId = String(sourceFeedId || '').trim()
  const targetId = String(targetFeedId || '').trim()
  if (!sourceId || !targetId || sourceId === targetId) return

  const nextOrder = [...feedOrderIds.value]
  const fromIndex = nextOrder.indexOf(sourceId)
  if (fromIndex < 0) return

  const [movedId] = nextOrder.splice(fromIndex, 1)
  const targetIndex = nextOrder.indexOf(targetId)
  if (targetIndex < 0) return
  const insertIndex = placement === 'after' ? targetIndex + 1 : targetIndex
  nextOrder.splice(insertIndex, 0, movedId)
  feedOrderIds.value = nextOrder
  persistFeedOrderIds(nextOrder)
}

const handleFeedDragStart = (feedId, event) => {
  const key = String(feedId || '').trim()
  if (!key) return
  draggingFeedId.value = key
  dragOverFeedId.value = ''
  dragOverPlacement.value = 'before'
  feedDragWindowController.start()
  startViewportDragAutoScroll(event)
  if (event?.dataTransfer) {
    event.dataTransfer.effectAllowed = 'move'
    event.dataTransfer.dropEffect = 'move'
    event.dataTransfer.setData('text/plain', key)
    const sourceEl = event.currentTarget
    if (sourceEl instanceof HTMLElement) {
      const rect = sourceEl.getBoundingClientRect()
      const { ghost, anchorX, anchorY } = createDragGhost(sourceEl, {
        x: Number(event?.clientX) - rect.left,
        y: Number(event?.clientY) - rect.top,
      })
      event.dataTransfer.setDragImage(ghost, anchorX, anchorY)
    }
  }
}

const resolveFeedDropTarget = (containerEl, clientY) => {
  return resolveLooseVerticalDropTarget({
    containerEl,
    itemSelector: '[data-feed-id]',
    sourceId: draggingFeedId.value,
    clientY,
    getItemId: (element) => element?.dataset?.feedId,
  })
}

const updateFeedDropTarget = (clientY) => {
  const match = resolveFeedDropTarget(feedListRef.value, clientY)
  if (!match) return false
  dragOverFeedId.value = match.targetId
  dragOverPlacement.value = match.placement
  return true
}

const handleFeedsDragOver = (event) => {
  if (!draggingFeedId.value) return
  updateViewportDragAutoScroll(event)
  if (!updateFeedDropTarget(event.clientY)) return
  event.preventDefault()
  if (event?.dataTransfer) event.dataTransfer.dropEffect = 'move'
}

const handleFeedsDrop = (event) => {
  const sourceId =
    draggingFeedId.value ||
    String(event?.dataTransfer?.getData('text/plain') || '').trim()
  if (!sourceId) return

  const match = resolveFeedDropTarget(feedListRef.value, event.clientY)
  if (!match?.targetId) {
    clearDragState()
    return
  }

  event.preventDefault()
  reorderFeedItems(sourceId, match.targetId, match.placement)
  clearDragState()
}

function handleFeedWindowDragOver(event) {
  updateViewportDragAutoScroll(event)
  return updateFeedDropTarget(Number(event?.clientY))
}

function handleFeedWindowDrop(event) {
  if (!dragOverFeedId.value) updateFeedDropTarget(Number(event?.clientY))
  if (!dragOverFeedId.value) return false
  handleFeedsDrop(event)
  return true
}

const handleFeedDragEnd = () => {
  clearDragState()
}

watch(orderedSubscriptionItems, (items) => {
  syncFeedOrder(items)
  syncExpandedFeeds(items)
}, { immediate: true })

</script>

<template>
  <div class="subscription-data">
    <section class="trade-panel subscription-data__summary">
      <div class="premium-setting-header">
        <div class="premium-setting-title-row">
          <h3 class="premium-setting-title">{{ $t('ui.app.text.market_rule_data_title') }}</h3>
          <InfoIcon width="420px" align="right">
            <div class="tt-desc premium-setting-tooltip-text">{{ $t('ui.app.text.market_rule_data_description') }}</div>
          </InfoIcon>
        </div>
      </div>
      <div class="subscription-data__switch-block">
        <div class="subscription-data__mode-toggle" role="radiogroup">
          <template v-for="option in enableOptions" :key="option.id">
            <input :id="`market-rule-enabled-${option.id}`" class="subscription-data__mode-toggle-input"
              type="radio" name="market-rule-enabled" :checked="subscriptionEnabled === option.value"
              :disabled="settingsLoading" @change="handleEnabledChange(option.value)" />
            <label :for="`market-rule-enabled-${option.id}`" class="subscription-data__mode-toggle-option"
              :class="`subscription-data__mode-toggle-option--${option.id}`">{{ $t(option.labelKey) }}</label>
          </template>
        </div>
        <div class="subscription-data__control-group">
          <span class="subscription-data__summary-label-with-info">
            <span class="subscription-data__summary-control-label">{{ $t('ui.app.text.market_rule_data_retention') }}</span>
            <InfoIcon width="360px" align="right"><div class="tt-desc premium-setting-tooltip-text">{{ $t('ui.app.text.market_rule_data_retention_tooltip') }}</div></InfoIcon>
          </span>
          <div class="input-wrapper suffix-input settings-inline-input-shell subscription-data__summary-input">
            <input v-model="retentionDraft" type="text" class="no-border" inputmode="decimal" placeholder="7"
              @keydown.enter.prevent="saveNumber('unused_retention_days', retentionDraft, 7)" />
            <span class="suffix settings-inline-input-shell__suffix">{{ $t('ui.app.text.market_rule_data_days') }}</span>
          </div>
          <button class="subscription-data__summary-save-btn" :disabled="settingsLoading || Boolean(savingNumber) || !numberDirty('unused_retention_days', retentionDraft, 7)"
            :data-settings-dirty="savingNumber !== 'unused_retention_days' && numberDirty('unused_retention_days', retentionDraft, 7) || undefined"
            @click="saveNumber('unused_retention_days', retentionDraft, 7)">{{ $t('ui.app.text.settings_position_data_save_button') }}</button>
        </div>
      </div>
      <div class="subscription-data__secondary-row">
        <div class="market-rule-actions">
          <button class="subscription-data__summary-save-btn" :disabled="Boolean(actioning)" @click="runAction('refresh-all')">
            {{ $t('ui.app.text.market_rule_data_refresh_all') }}
          </button>
          <button class="subscription-data__summary-save-btn" :disabled="Boolean(actioning)" @click="runAction('delete-all')">
            {{ $t('ui.app.text.market_rule_data_delete_all') }}
          </button>
        </div>
        <div class="subscription-data__control-group subscription-data__control-group--ttl">
          <span class="subscription-data__summary-control-label">{{ $t('ui.app.text.market_rule_data_interval') }}</span>
          <div class="input-wrapper suffix-input settings-inline-input-shell subscription-data__summary-input">
            <input v-model="intervalDraft" type="text" class="no-border" inputmode="decimal" placeholder="24"
              @keydown.enter.prevent="saveNumber('update_interval_hours', intervalDraft, 24)" />
            <span class="suffix settings-inline-input-shell__suffix">{{ $t('ui.app.text.market_rule_data_hours') }}</span>
          </div>
          <button class="subscription-data__summary-save-btn" :disabled="settingsLoading || Boolean(savingNumber) || !numberDirty('update_interval_hours', intervalDraft, 24)"
            :data-settings-dirty="savingNumber !== 'update_interval_hours' && numberDirty('update_interval_hours', intervalDraft, 24) || undefined"
            @click="saveNumber('update_interval_hours', intervalDraft, 24)">{{ $t('ui.app.text.settings_position_data_save_button') }}</button>
        </div>
      </div>
      <div v-if="errorText" class="subscription-data__error">{{ errorText }}</div>
    </section>
    <section v-if="subscriptionEnabled && !orderedSubscriptionItems.length" class="trade-panel subscription-data__empty-panel">
      {{ $t(runtimeLoading ? 'ui.app.text.market_rule_data_loading' : 'ui.app.text.market_rule_data_empty') }}
    </section>
    <div v-if="subscriptionEnabled && orderedSubscriptionItems.length" ref="feedListRef" class="subscription-data__list"
      @dragover="handleFeedsDragOver" @drop="handleFeedsDrop">
      <section v-for="item in orderedSubscriptionItems" :key="item.feed_id" :data-feed-id="item.feed_id"
        class="trade-panel subscription-data__card" :class="{
          'is-collapsed': !isFeedExpanded(item.feed_id), 'is-dragging': draggingFeedId === item.feed_id,
          'has-drop-indicator-before': dragOverFeedId === item.feed_id && dragOverPlacement === 'before',
          'has-drop-indicator-after': dragOverFeedId === item.feed_id && dragOverPlacement === 'after',
        }">
        <div class="subscription-data__card-header">
          <div class="subscription-data__card-toggle" role="button" tabindex="0" draggable="true"
            :aria-expanded="isFeedExpanded(item.feed_id)" @click="toggleFeedExpanded(item.feed_id)"
            @keydown.enter.self.prevent="toggleFeedExpanded(item.feed_id)" @keydown.space.self.prevent="toggleFeedExpanded(item.feed_id)"
            @dragstart="handleFeedDragStart(item.feed_id, $event)" @dragend="handleFeedDragEnd">
            <div class="subscription-data__card-title-wrap">
              <div class="subscription-data__card-title-row">
                <div class="market-rule-title-actions">
                  <h3 class="subscription-data__card-title">{{ marketSymbolLabel(item) }}</h3>
                  <span class="subscription-data__card-feed-id">{{ item.rule_id }}</span>
                  <span class="market-rule-item-actions" @click.stop>
                    <RefreshBtn inline :loading="actioning === item.feed_id" :title="$t('ui.app.text.market_rule_data_refresh')"
                      @click="runAction('refresh', item)" />
                    <TrashButton :disabled="Boolean(actioning)" :title="$t('ui.app.text.market_rule_data_delete')"
                      :aria-label="$t('ui.app.text.market_rule_data_delete')" @click="runAction('delete', item)" />
                  </span>
                </div>
                <span class="settings-context-chip subscription-data__context-chip">{{ marketTagLabel(item.market_type) }}</span>
                <span class="settings-context-chip subscription-data__context-chip">{{ formatExchangeLabel(item.exchange) }}</span>
              </div>
            </div>
            <div class="subscription-data__card-toolbar">
              <span class="subscription-data__header-meta-item">
                {{ $t('ui.app.text.settings_subscription_data_reference_total_label') }} : {{ item.ref_count }}
              </span>
              <svg viewBox="0 0 24 24" fill="none" class="subscription-data__card-chevron" :class="{ 'is-collapsed': !isFeedExpanded(item.feed_id) }">
                <path d="M6 9l6 6 6-6" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" />
              </svg>
            </div>
          </div>
        </div>
        <div v-if="isFeedExpanded(item.feed_id)" class="subscription-data__reference-list">
          <div class="tt-example-block market-rule-fields">
            <template v-for="field in ruleFields.filter((field) => item.rules[field] !== undefined)" :key="field">
              <span>{{ field }} : {{ item.rules[field] }}</span>{{ ' ' }}
            </template>
          </div>
          <div v-if="item.update_failed" class="subscription-data__error">{{ $t('ui.app.text.market_rule_data_update_failed') }}</div>
          <article v-for="reference in item.references" :key="reference.owner_key" class="subscription-data__reference-item">
            <div class="subscription-data__reference-top">
              <div class="subscription-data__reference-title">
                <span>{{ formatReferenceMainTitle(reference) }}</span>
                <span v-if="formatReferenceAlias(reference)" class="subscription-data__reference-alias">{{ `" ${formatReferenceAlias(reference)} "` }}</span>
              </div>
            </div>
          </article>
          <div v-if="!item.references.length" class="subscription-data__reference-empty">{{ $t('ui.app.text.settings_subscription_data_reference_empty') }}</div>
          <div class="market-rule-updated-at">{{ $t('ui.app.text.market_rule_data_updated_at') }} : {{ formatTime(item.updated_at) }}</div>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped src="@/assets/styles/marketRuleDataSettings.css"></style>
<style scoped>
.market-rule-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; }
.market-rule-fields { text-wrap: balance; text-align: justify; text-align-last: justify; word-spacing: 12px; }
.market-rule-fields > span { display: inline-block; white-space: nowrap; word-spacing: normal; }
.market-rule-title-actions { display: flex; align-items: center; gap: 5px; flex: 1 1 auto; min-width: 0; }
.market-rule-title-actions .subscription-data__card-title { flex: 0 1 auto; }
.market-rule-item-actions { display: inline-flex; align-items: center; gap: 5px; flex: 0 0 auto; }
.market-rule-updated-at { text-align: right; color: var(--text-secondary); font-size: 10px; line-height: 1.25; padding-top: 2px; }
.subscription-data__reference-top { min-height: 18px; }
/* 两枚现有图标按实际笔画边界统一为10×10；相邻可见边缘均相隔5px。 */
.market-rule-item-actions :deep(.trash-button),
.market-rule-item-actions :deep(.refresh-btn) { width: 10px; height: 18px; flex: 0 0 10px; justify-content: center; }
.market-rule-item-actions :deep(svg) { flex: 0 0 auto; overflow: visible; position: relative; }
.market-rule-item-actions :deep(.refresh-btn svg) { width: 10.909px; height: 12px; left: -0.455px; top: -0.007px; }
.market-rule-item-actions :deep(.trash-button svg) { width: 13.483px; height: 13.115px; top: -0.137px; }
</style>
