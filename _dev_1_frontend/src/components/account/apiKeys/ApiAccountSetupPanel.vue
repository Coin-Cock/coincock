<script setup>
import { computed, onBeforeUnmount, onMounted, ref, useId, watch } from 'vue'
import { demoTipOpen, setDemoTipPending } from './demoWelcomeTip'
import { tGlobal } from '@/i18n'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import NavigationDialogButton from '@/components/shared/NavigationDialogButton.vue'
import hyperliquidMainWalletAddressImage from '@/assets/images/api-accounts/hyperliquid-main-wallet-address-tooltip.png'
import hyperliquidApiWalletPrivateKeyImage from '@/assets/images/api-accounts/hyperliquid-api-wallet-private-key-tooltip.png'
import { getExchangeLogoMaskStyle } from '@/components/shared/exchangeLogoMasks'
import {
  API_ACCOUNT_EXCHANGE_OPTIONS,
  API_ACCOUNT_FIELD_INFO,
  API_ACCOUNT_NETWORK,
  getApiAccountExchangeOption,
  getApiAccountFields,
  isValidApiAccountId,
  normalizeApiAccountIdInput,
} from '@/components/account/apiKeys/apiAccountDefinitions'
import { getApiAccountModeGuideRows } from './apiAccountModeGuide'

const props = defineProps({
  existingAccountIds: { type: Array, default: () => [] },
  modeGuideOpen: { type: Boolean, default: false },
})

const emit = defineEmits(['add-account', 'open-mode-guide'])
const API_ACCOUNT_SELECTED_EXCHANGE_STORAGE_KEY = 'api_accounts_selected_exchange_id'
const DEMO_HINT_ACKNOWLEDGED_STORAGE_KEY = 'api_accounts_demo_hint_acknowledged'

const isKnownApiAccountExchangeId = (exchangeId) =>
  API_ACCOUNT_EXCHANGE_OPTIONS.some((option) => option.id === exchangeId)

const readStoredSelectedExchangeId = () => {
  if (typeof localStorage === 'undefined') return API_ACCOUNT_EXCHANGE_OPTIONS[0].id
  try {
    const storedExchangeId = String(
      localStorage.getItem(API_ACCOUNT_SELECTED_EXCHANGE_STORAGE_KEY) || '',
    ).trim().toLowerCase()
    return isKnownApiAccountExchangeId(storedExchangeId)
      ? storedExchangeId
      : API_ACCOUNT_EXCHANGE_OPTIONS[0].id
  } catch {
    return API_ACCOUNT_EXCHANGE_OPTIONS[0].id
  }
}

const persistSelectedExchangeId = (exchangeId) => {
  if (typeof localStorage === 'undefined') return
  if (!isKnownApiAccountExchangeId(exchangeId)) return
  try {
    localStorage.setItem(API_ACCOUNT_SELECTED_EXCHANGE_STORAGE_KEY, exchangeId)
  } catch {
    // ignore localStorage persistence failures
  }
}

const readDemoHintAcknowledged = () => {
  try {
    return localStorage.getItem(DEMO_HINT_ACKNOWLEDGED_STORAGE_KEY) === '1'
  } catch {
    return false
  }
}

const selectedExchangeId = ref(readStoredSelectedExchangeId())
const accountId = ref('')
const nickname = ref('')
const demoEnabled = ref(false)
const demoTipId = useId()
const demoHintAcknowledged = ref(readDemoHintAcknowledged())
const formValues = ref({})
const exchangeMenuOpen = ref(false)
const rootRef = ref(null)

const activeExchange = computed(() => getApiAccountExchangeOption(selectedExchangeId.value))
const hasModeGuide = computed(() => Boolean(getApiAccountModeGuideRows(activeExchange.value.id)))
const isGateExchange = computed(() => activeExchange.value.id === 'gate')
const isHyperliquidExchange = computed(() => activeExchange.value.id === 'hyperliquid')
const isPolymarketExchange = computed(() => activeExchange.value.id === 'polymarket')
const activeFields = computed(() => getApiAccountFields(selectedExchangeId.value))

const normalizedExistingIds = computed(
  () => new Set(props.existingAccountIds.map((value) => normalizeApiAccountIdInput(value)).filter(Boolean)),
)
const normalizedAccountId = computed(() => normalizeApiAccountIdInput(accountId.value))
const isAccountIdDuplicate = computed(
  () => Boolean(normalizedAccountId.value) && normalizedExistingIds.value.has(normalizedAccountId.value),
)

const getExchangeLogoStyle = (exchangeId) =>
  getExchangeLogoMaskStyle(exchangeId, '--api-account-exchange-logo-mask') || {}

watch(selectedExchangeId, (exchangeId) => {
  formValues.value = {}
  exchangeMenuOpen.value = false
  persistSelectedExchangeId(exchangeId)
})

const closeExchangeMenu = () => {
  exchangeMenuOpen.value = false
}

const handleOpenModeGuide = () => {
  closeExchangeMenu()
  emit('open-mode-guide', activeExchange.value.id)
}

const handleDemoToggle = () => {
  if (!demoHintAcknowledged.value) {
    if (!window.confirm(tGlobal('ui.app.text.api_accounts_demo_first_click_confirm'))) return
    demoHintAcknowledged.value = true
    try {
      localStorage.setItem(DEMO_HINT_ACKNOWLEDGED_STORAGE_KEY, '1')
    } catch {
      // The acknowledgement still applies while the form is open.
    }
  }
  demoEnabled.value = !demoEnabled.value
}

const handleDemoHintStorage = (event) => {
  if (event.key === DEMO_HINT_ACKNOWLEDGED_STORAGE_KEY && event.newValue === '1') {
    demoHintAcknowledged.value = true
  }
}

const handleDocumentPointerDown = (event) => {
  if (!exchangeMenuOpen.value) return
  if (rootRef.value instanceof HTMLElement && rootRef.value.contains(event.target)) return
  closeExchangeMenu()
}

onMounted(() => {
  document.addEventListener('pointerdown', handleDocumentPointerDown)
  window.addEventListener('storage', handleDemoHintStorage)
})

onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', handleDocumentPointerDown)
  window.removeEventListener('storage', handleDemoHintStorage)
})

const handleAccountIdInput = (event) => {
  accountId.value = normalizeApiAccountIdInput(event?.target?.value)
}

const handleFieldInput = (fieldKey, event) => {
  formValues.value = {
    ...formValues.value,
    [fieldKey]: String(event?.target?.value ?? ''),
  }
}

const handleFieldPaste = async (fieldKey) => {
  if (!navigator?.clipboard?.readText) {
    window.alert(tGlobal('ui.app.text.api_accounts_clipboard_read_failed'))
    return
  }
  try {
    const clipboardText = await navigator.clipboard.readText()
    formValues.value = {
      ...formValues.value,
      [fieldKey]: clipboardText,
    }
  } catch {
    window.alert(tGlobal('ui.app.text.api_accounts_clipboard_read_failed'))
  }
}

const getFieldPlaceholder = (field) =>
  field.required
    ? tGlobal('ui.app.text.api_accounts_required_placeholder')
    : tGlobal('ui.app.text.api_accounts_optional_placeholder')

const normalizeTooltipLineBreaks = (value) => String(value ?? '').replace(/\\n/g, '\n')

const mainWalletAddressTooltipContent = computed(() => ({
  body: normalizeTooltipLineBreaks(tGlobal('ui.app.text.api_accounts_hl_main_wallet_address_tip_body')),
  imageNote: normalizeTooltipLineBreaks(tGlobal('ui.app.text.api_accounts_hl_main_wallet_address_image_note')),
  walletNote: normalizeTooltipLineBreaks(tGlobal('ui.app.text.api_accounts_hl_main_wallet_address_wallet_note')),
}))

const apiWalletPrivateKeyTooltipContent = computed(() => ({
  body: normalizeTooltipLineBreaks(tGlobal('ui.app.text.api_accounts_hl_api_wallet_private_key_tip_body')),
  imageNote: normalizeTooltipLineBreaks(tGlobal('ui.app.text.api_accounts_hl_api_wallet_private_key_image_note')),
}))

const polymarketMainWalletPrivateKeyTooltipContent = computed(() => ({
  body: normalizeTooltipLineBreaks(tGlobal('ui.app.text.api_accounts_poly_main_wallet_private_key_tip_body')),
  noticePrefix: normalizeTooltipLineBreaks(
    tGlobal('ui.app.text.api_accounts_poly_main_wallet_private_key_tip_notice_prefix'),
  ),
  riskLabel: normalizeTooltipLineBreaks(
    tGlobal('ui.app.text.api_accounts_poly_main_wallet_private_key_tip_risk_label'),
  ),
  noticeMiddle: normalizeTooltipLineBreaks(
    tGlobal('ui.app.text.api_accounts_poly_main_wallet_private_key_tip_notice_middle'),
  ),
  riskAction: normalizeTooltipLineBreaks(
    tGlobal('ui.app.text.api_accounts_poly_main_wallet_private_key_tip_risk_action'),
  ),
  measure1: normalizeTooltipLineBreaks(
    tGlobal('ui.app.text.api_accounts_poly_main_wallet_private_key_tip_measure_1'),
  ),
  measure2: normalizeTooltipLineBreaks(
    tGlobal('ui.app.text.api_accounts_poly_main_wallet_private_key_tip_measure_2'),
  ),
  finalNote: normalizeTooltipLineBreaks(
    tGlobal('ui.app.text.api_accounts_poly_main_wallet_private_key_tip_final_note'),
  ),
}))

const isMainWalletAddressInfo = (field) => field.info === API_ACCOUNT_FIELD_INFO.MAIN_WALLET_ADDRESS

const isApiWalletPrivateKeyInfo = (field) => field.info === API_ACCOUNT_FIELD_INFO.API_WALLET_PRIVATE_KEY

const isPolymarketMainWalletPrivateKeyInfo = (field) =>
  field.info === API_ACCOUNT_FIELD_INFO.POLYMARKET_MAIN_WALLET_PRIVATE_KEY

const getFieldInfoWidth = (field) => {
  if (isApiWalletPrivateKeyInfo(field)) return '520px'
  if (isMainWalletAddressInfo(field)) return '360px'
  return '260px'
}

const validateAndBuildAccount = () => {
  const safeAccountId = normalizeApiAccountIdInput(accountId.value)
  accountId.value = safeAccountId

  if (!safeAccountId || !isValidApiAccountId(safeAccountId)) {
    window.alert(tGlobal('ui.app.text.api_accounts_id_required_alert'))
    return null
  }
  if (normalizedExistingIds.value.has(safeAccountId)) {
    window.alert(tGlobal('ui.app.text.api_accounts_id_duplicate_alert'))
    return null
  }

  const missingFields = activeFields.value.filter(
    (field) => field.required && !String(formValues.value[field.key] || '').trim(),
  )
  if (missingFields.length) {
    window.alert(
      tGlobal('ui.app.text.api_accounts_required_missing_alert_param0', {
        p0: missingFields.map((field) => tGlobal(field.labelKey)).join(', '),
      }),
    )
    return null
  }

  const params = {}
  activeFields.value.forEach((field) => {
    const value = String(formValues.value[field.key] || '').trim()
    if (value) params[field.key] = value
  })

  return {
    id: safeAccountId,
    accountId: safeAccountId,
    nickname: nickname.value.trim(),
    exchangeId: activeExchange.value.id,
    exchangeName: activeExchange.value.name,
    network: demoEnabled.value ? API_ACCOUNT_NETWORK.DEMO : API_ACCOUNT_NETWORK.LIVE,
    source: 'managed',
    params,
  }
}

const handleAddAccount = () => {
  const account = validateAndBuildAccount()
  if (!account) return
  if (isGateExchange.value && !window.confirm(tGlobal('ui.app.text.api_accounts_gate_add_confirm'))) {
    return
  }
  emit('add-account', account)
  accountId.value = ''
  nickname.value = ''
  formValues.value = {}
}
</script>

<template>
  <section ref="rootRef" class="trade-panel api-account-setup">
    <div class="api-account-setup__top-row">
      <div class="api-account-setup__exchange-controls">
        <div class="api-account-exchange-select">
          <button
            type="button"
            class="api-account-exchange-select__trigger"
            :aria-label="$t('ui.app.text.api_accounts_exchange_select_aria')"
            :aria-expanded="exchangeMenuOpen"
            @click="exchangeMenuOpen = !exchangeMenuOpen"
          >
            <span
              class="api-account-exchange-logo"
              :class="`is-${activeExchange.id}`"
              :style="getExchangeLogoStyle(activeExchange.id)"
            ></span>
            <span class="api-account-exchange-select__name">{{ activeExchange.name }}</span>
            <span class="api-account-exchange-select__chevron" aria-hidden="true"></span>
          </button>

          <div v-if="exchangeMenuOpen" class="api-account-exchange-select__menu">
            <button
              v-for="option in API_ACCOUNT_EXCHANGE_OPTIONS"
              :key="option.id"
              type="button"
              class="api-account-exchange-select__option"
              v-option-title
              :class="{ 'is-active': option.id === selectedExchangeId }"
              @click="selectedExchangeId = option.id"
            >
              <span
                class="api-account-exchange-logo"
                :class="`is-${option.id}`"
                :style="getExchangeLogoStyle(option.id)"
              ></span>
              <span>{{ option.name }}</span>
            </button>
          </div>
        </div>

        <NavigationDialogButton
          v-if="hasModeGuide"
          trigger-class="api-account-setup__mode-guide"
          :dialog-open="modeGuideOpen"
          :name="$t('ui.api_account_mode_guide.title', { exchange: activeExchange.name })"
          @click="handleOpenModeGuide"
        />
      </div>

      <div
        class="input-wrapper api-account-setup__id-shell"
        :class="{ 'is-duplicate': isAccountIdDuplicate }"
      >
        <input
          class="no-border api-account-setup__id-input"
          :value="accountId"
          type="text"
          autocomplete="off"
          spellcheck="false"
          :placeholder="$t('ui.app.text.api_accounts_id_placeholder')"
          @input="handleAccountIdInput"
        />
        <button
          type="button"
          class="api-account-setup__demo-btn add-slot-hint-anchor"
          :class="{ 'is-active': demoEnabled }"
          :aria-pressed="demoEnabled"
          :aria-describedby="demoTipOpen ? demoTipId : undefined"
          :data-tooltip="$t('ui.app.text.api_accounts_demo_tooltip')"
          @click="handleDemoToggle"
        >
          <span v-if="!demoHintAcknowledged" class="exclamation-icon" aria-hidden="true">!</span>
          {{ $t('ui.app.text.api_accounts_demo_label') }}
        </button>
        <button
          v-if="demoTipOpen"
          :id="demoTipId"
          class="api-account-setup__demo-tip"
          type="button"
          @click="setDemoTipPending(false)"
        >
          <strong>{{ $t('ui.app.text.api_accounts_demo_welcome') }}</strong>
          <i18n-t keypath="ui.app.text.api_accounts_demo_reminder" tag="span" scope="global">
            <template #remember><b>{{ $t('ui.app.text.api_accounts_demo_remember') }}</b></template>
            <template #demo>{{ $t('ui.app.text.api_accounts_demo_label') }}</template>
          </i18n-t>
          <svg viewBox="0 0 16 16" aria-hidden="true">
            <path d="M3 3l10 10M13 3 3 13" stroke="currentColor" stroke-width="1.6" />
          </svg>
        </button>
      </div>

      <button
        type="button"
        class="api-account-setup__add-btn"
        :class="{ 'is-duplicate': isAccountIdDuplicate }"
        @click="handleAddAccount"
      >
        {{ $t('ui.app.text.api_accounts_add_button') }}
      </button>
    </div>

    <div class="api-account-setup__fields">
      <div class="api-account-setup__field-row">
        <label for="api-account-nickname" class="api-account-setup__field-label">
          {{ $t('ui.app.text.api_accounts_alias_label') }}
        </label>
        <div class="input-wrapper settings-inline-input-shell api-account-setup__field-shell">
          <input
            id="api-account-nickname"
            v-model="nickname"
            class="no-border api-account-setup__field-input"
            type="text"
            maxlength="48"
            autocomplete="off"
            spellcheck="false"
            :placeholder="$t('ui.app.text.api_accounts_alias_placeholder')"
          />
        </div>
      </div>

      <!-- 常用必填字段 -->
      <div
        v-for="field in activeFields"
        :key="field.key"
        class="api-account-setup__field-row"
      >
        <label class="api-account-setup__field-label">
          <span>{{ $t(field.labelKey) }}</span>
          <InfoIcon
            v-if="field.info"
            class="api-account-setup__info-icon"
            :width="getFieldInfoWidth(field)"
            tooltip-class="api-account-setup__wallet-address-tooltip"
          >
            <div
              v-if="isMainWalletAddressInfo(field)"
              class="api-account-setup__wallet-tooltip"
            >
              <div
                v-if="mainWalletAddressTooltipContent.body"
                class="tt-desc api-account-setup__wallet-tooltip-text"
              >
                {{ mainWalletAddressTooltipContent.body }}
              </div>
              <div
                v-if="mainWalletAddressTooltipContent.imageNote"
                class="tt-note api-account-setup__wallet-tooltip-note"
              >
                {{ mainWalletAddressTooltipContent.imageNote }}
              </div>
              <img
                class="api-account-setup__wallet-tooltip-image"
                :src="hyperliquidMainWalletAddressImage"
                alt=""
              />
              <div
                v-if="mainWalletAddressTooltipContent.walletNote"
                class="tt-note api-account-setup__wallet-tooltip-note"
              >
                {{ mainWalletAddressTooltipContent.walletNote }}
              </div>
            </div>
            <div
              v-else-if="isApiWalletPrivateKeyInfo(field)"
              class="api-account-setup__wallet-tooltip"
            >
              <div
                v-if="apiWalletPrivateKeyTooltipContent.body"
                class="tt-desc api-account-setup__wallet-tooltip-text"
              >
                {{ apiWalletPrivateKeyTooltipContent.body }}
              </div>
              <div
                v-if="apiWalletPrivateKeyTooltipContent.imageNote"
                class="tt-note api-account-setup__wallet-tooltip-note"
              >
                {{ apiWalletPrivateKeyTooltipContent.imageNote }}
              </div>
              <img
                class="api-account-setup__wallet-tooltip-image"
                :src="hyperliquidApiWalletPrivateKeyImage"
                alt=""
              />
            </div>
            <div
              v-else-if="isPolymarketMainWalletPrivateKeyInfo(field)"
              class="tt-desc api-account-setup__wallet-tooltip-text"
            >
              <div>{{ polymarketMainWalletPrivateKeyTooltipContent.body }}</div>
              <div class="api-account-setup__wallet-tooltip-risk-line">
                <span>{{ polymarketMainWalletPrivateKeyTooltipContent.noticePrefix }}</span>
                <span class="api-account-setup__wallet-tooltip-danger">
                  {{ polymarketMainWalletPrivateKeyTooltipContent.riskLabel }}
                </span>
                <span>{{ polymarketMainWalletPrivateKeyTooltipContent.noticeMiddle }}</span>
                <span class="api-account-setup__wallet-tooltip-danger">
                  {{ polymarketMainWalletPrivateKeyTooltipContent.riskAction }}
                </span>
              </div>
              <div class="api-account-setup__wallet-tooltip-strong">
                {{ polymarketMainWalletPrivateKeyTooltipContent.measure1 }}
              </div>
              <div class="api-account-setup__wallet-tooltip-strong">
                {{ polymarketMainWalletPrivateKeyTooltipContent.measure2 }}
              </div>
              <div class="api-account-setup__wallet-tooltip-risk-line">
                {{ polymarketMainWalletPrivateKeyTooltipContent.finalNote }}
              </div>
            </div>
          </InfoIcon>
        </label>
        <div class="input-wrapper settings-inline-input-shell api-account-setup__field-shell">
          <input
            class="no-border api-account-setup__field-input"
            :value="formValues[field.key] || ''"
            type="text"
            autocomplete="off"
            spellcheck="false"
            :placeholder="getFieldPlaceholder(field)"
            @input="handleFieldInput(field.key, $event)"
          />
          <span class="api-account-setup__field-actions">
            <button
              type="button"
              class="api-account-setup__field-paste-btn"
              @click="handleFieldPaste(field.key)"
            >
              {{ $t('ui.app.text.api_accounts_field_paste_button') }}
            </button>
          </span>
        </div>
      </div>

    </div>

    <div class="api-account-setup__warning">
      <div class="account-warning-box">
        <template v-if="isPolymarketExchange">
          <div>{{ $t('ui.app.text.api_accounts_poly_warning_1') }}</div>
          <div>{{ $t('ui.app.text.api_accounts_poly_warning_2') }}</div>
          <div>{{ $t('ui.app.text.api_accounts_poly_warning_3') }}</div>
        </template>
        <template v-else>
          <div v-if="isHyperliquidExchange">
            {{ $t('ui.app.text.api_accounts_warning_first_number') }}<span
              class="api-account-setup__withdrawal-warning-text"
            >{{ ' ' + $t('ui.app.text.api_accounts_hl_withdrawal_warning') }}</span>
          </div>
          <div v-else>
            {{ $t('ui.app.text.api_accounts_warning_1') }}<span
              v-if="isGateExchange"
              class="api-account-setup__withdrawal-warning-text"
            >{{ ' ' + $t('ui.app.text.api_accounts_gate_withdrawal_warning') }}</span>
          </div>
          <div>{{ $t('ui.app.text.api_accounts_warning_2') }}</div>
          <div>{{ $t('ui.app.text.api_accounts_warning_3') }}</div>
        </template>
      </div>
    </div>
  </section>
</template>

<style scoped>
.api-account-setup__withdrawal-warning-text {
  color: var(--text-primary);
}

.api-account-setup {
  display: flex;
  flex-direction: column;
  gap: 24px;
  padding: 11px 18px;
}

.api-account-setup__top-row {
  --api-account-top-row-gap: 10px;
  display: grid;
  grid-template-columns: minmax(128px, 1.5fr) minmax(0, 3.5fr) max-content;
  gap: var(--api-account-top-row-gap);
  align-items: stretch;
}

.api-account-setup__exchange-controls {
  --api-account-exchange-control-size: 24px;
  display: flex;
  align-items: center;
  gap: var(--api-account-top-row-gap);
  min-width: 0;
}

.api-account-setup__exchange-controls :deep(.api-account-setup__mode-guide) {
  flex: 0 0 var(--api-account-exchange-control-size);
  width: var(--api-account-exchange-control-size);
  height: var(--api-account-exchange-control-size);
  padding: 0;
  background: transparent;
  border: 0;
  box-shadow: none;
}

.api-account-setup__exchange-controls :deep(.api-account-setup__mode-guide svg) {
  width: 100%;
  height: 100%;
}

.api-account-setup__exchange-controls :deep(.api-account-setup__mode-guide svg > path) {
  /* 放大书本轮廓，保留按钮尺寸和原图的居中校正。 */
  transform-box: view-box;
  transform-origin: center;
  transform: scale(1.45) translateX(0.84%);
}

.api-account-exchange-select {
  flex: 1;
  position: relative;
  min-width: 0;
}

.api-account-exchange-select__trigger,
.api-account-exchange-select__option {
  width: 100%;
  min-width: 0;
  min-height: 0;
  display: flex;
  align-items: center;
  gap: 8px;
  border: 1px solid var(--border-color);
  border-radius: 6px;
  background: var(--bg-input);
  color: var(--text-primary);
  font-size: 12px;
  font-weight: 600;
  line-height: 1.2;
  cursor: pointer;
  transition: border-color 0.2s ease, color 0.2s ease, background-color 0.2s ease;
}

.api-account-exchange-select__trigger {
  height: var(--api-account-exchange-control-size);
  justify-content: flex-start;
  padding: 3px 10px;
}

.api-account-exchange-select__trigger:hover,
.api-account-exchange-select__trigger:focus-visible {
  border-color: var(--accent-gold);
  outline: none;
}

.api-account-exchange-select__name {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.api-account-exchange-select__chevron {
  width: 8px;
  height: 8px;
  margin-left: auto;
  border-right: 1px solid currentColor;
  border-bottom: 1px solid currentColor;
  transform: translateY(-2px) rotate(45deg);
  color: var(--text-secondary);
}

.api-account-exchange-select__menu {
  position: absolute;
  z-index: 30;
  inset: calc(100% + 4px) 0 auto 0;
  min-width: 132px;
  display: flex;
  flex-direction: column;
  gap: 3px;
  padding: 6px;
  border: 1px solid var(--border-color);
  border-radius: 8px;
  background: var(--bg-card);
  box-shadow: 0 12px 28px color-mix(in srgb, var(--text-primary) 14%, transparent);
}

.api-account-exchange-select__option {
  justify-content: flex-start;
  min-height: 28px;
  padding: 2px 10px;
  border-color: transparent;
}

.api-account-exchange-select__option:hover,
.api-account-exchange-select__option.is-active {
  color: var(--accent-gold);
  background: color-mix(in srgb, var(--accent-gold) 10%, var(--bg-input));
}

.api-account-exchange-logo {
  width: 16px;
  height: 16px;
  flex: 0 0 auto;
  display: inline-block;
  background: currentColor;
  -webkit-mask-image: var(--api-account-exchange-logo-mask);
  mask-image: var(--api-account-exchange-logo-mask);
  -webkit-mask-repeat: no-repeat;
  mask-repeat: no-repeat;
  -webkit-mask-position: center;
  mask-position: center;
  -webkit-mask-size: 88% auto;
  mask-size: 88% auto;
  color: var(--text-primary);
}

.api-account-exchange-logo.is-binance,
.api-account-exchange-logo.is-gate {
  -webkit-mask-size: 76% auto;
  mask-size: 76% auto;
}

.api-account-exchange-logo.is-polymarket {
  -webkit-mask-size: 104% auto;
  mask-size: 104% auto;
}

.api-account-setup__id-shell {
  position: relative;
  min-width: 0;
  height: auto;
  min-height: 0;
  padding: 3px 4px 3px 10px;
}

.api-account-setup__id-shell.is-duplicate {
  border-color: color-mix(in srgb, #000 72%, var(--border-color));
}

.api-account-setup__id-input {
  text-transform: none;
  letter-spacing: 0;
  height: auto;
  font-size: 12px;
  line-height: 1.2;
}

.api-account-setup__demo-btn {
  position: relative;
  flex: 0 0 auto;
  align-self: stretch;
  min-width: 44px;
  height: auto;
  padding: 0 4px;
  border: none;
  background: transparent;
  color: var(--text-secondary);
  font-size: 11px;
  font-weight: 500;
  cursor: pointer;
}

.api-account-setup__demo-btn:hover,
.api-account-setup__demo-btn.is-active {
  color: var(--accent-gold);
}

.api-account-setup__demo-btn.is-active {
  font-weight: 800;
}

.api-account-setup__add-btn {
  min-height: 0;
  width: max-content;
  padding: 3px 10px;
  border: 1px solid var(--accent-gold);
  border-radius: 6px;
  background: var(--bg-card);
  color: var(--accent-gold);
  font-size: 12px;
  font-weight: 700;
  line-height: 1.2;
  white-space: nowrap;
  cursor: pointer;
  transition: border-color 0.2s ease, color 0.2s ease;
}

.api-account-setup__add-btn.is-duplicate {
  border-color: #000;
  background: #000;
  color: #fff;
}

.api-account-setup__fields {
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr);
  column-gap: 24px;
  row-gap: 16px;
  align-items: center;
}

.api-account-setup__field-row {
  display: contents;
}

.api-account-setup__field-label {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  align-self: center;
  margin: 0;
  color: var(--text-secondary);
  font-size: 13px;
  line-height: 1.2;
  text-align: left;
  white-space: nowrap;
}

.api-account-setup__info-icon {
  width: 14px;
  height: 14px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  line-height: 1;
}

.api-account-setup__info-icon :deep(.info-icon) {
  display: block;
}

.api-account-setup__wallet-tooltip {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.api-account-setup__wallet-tooltip-text,
.api-account-setup__wallet-tooltip-note {
  white-space: pre-line;
}

.api-account-setup__wallet-tooltip-image {
  display: block;
  width: 100%;
  height: auto;
  border-radius: 4px;
}

.api-account-setup__wallet-tooltip-note {
  margin-top: 0;
}

.api-account-setup__wallet-tooltip-risk-line {
  margin-top: 8px;
}

.api-account-setup__wallet-tooltip-danger {
  color: var(--accent-red);
}

.api-account-setup__wallet-tooltip-strong {
  margin-top: 8px;
  font-weight: 700;
}

.api-account-setup__field-shell {
  min-width: 0;
  height: 40px;
  min-height: 40px;
  padding: 0 6px 0 12px;
}

.api-account-setup__field-shell :deep(input.no-border) {
  height: 100%;
  font-size: 14px;
  line-height: 1.2;
}

.api-account-setup__field-input {
  position: relative;
  z-index: 1;
}

.api-account-setup__field-actions {
  position: relative;
  z-index: 2;
  display: inline-flex;
  align-items: center;
  justify-content: flex-end;
  flex: 0 0 auto;
  height: 100%;
  margin-left: 8px;
}

.api-account-setup__field-paste-btn {
  min-width: 36px;
  padding: 0;
  border: none;
  background: transparent;
  color: var(--text-secondary);
  font-size: 12px;
  font-weight: 600;
  line-height: 1;
  font-family: inherit;
  cursor: pointer;
}

.api-account-setup__field-paste-btn:hover {
  color: var(--accent-gold);
}

.api-account-setup__demo-btn::after {
  content: attr(data-tooltip);
  position: absolute;
  z-index: 60;
  left: 50%;
  bottom: calc(100% + 8px);
  width: max-content;
  max-width: 260px;
  transform: translateX(-50%);
  padding: 6px 8px;
  border: 1px solid var(--border-color);
  border-radius: 6px;
  background: var(--bg-card);
  color: var(--text-primary);
  font-size: 11px;
  line-height: 1.45;
  box-shadow: 0 8px 24px color-mix(in srgb, var(--text-primary) 14%, transparent);
  opacity: 0;
  pointer-events: none;
  transition: opacity 0.16s ease;
  white-space: normal;
}

.api-account-setup__demo-btn::after {
  top: calc(100% + 8px);
  bottom: auto;
}

.api-account-setup__demo-btn:not([aria-describedby]):hover::after {
  opacity: 1;
}

.api-account-setup__demo-tip {
  --tip-bg: color-mix(in srgb, var(--accent-gold) 6%, var(--bg-card));
  display: grid;
  gap: 9px;
  position: absolute;
  z-index: 60;
  top: calc(100% + 12px);
  right: 0;
  box-sizing: border-box;
  width: max-content;
  max-width: min(390px, 100% + 120px);
  padding: 14px 36px 14px 16px;
  border: 1px solid color-mix(in srgb, var(--accent-gold) 48%, var(--border-color));
  border-radius: 12px;
  background: var(--tip-bg);
  color: var(--text-secondary);
  box-shadow: 0 10px 28px rgb(0 0 0 / 16%);
  text-align: left;
  cursor: pointer;
  font-size: 13px;
  line-height: 1.5;
  white-space: normal;
}

.api-account-setup__demo-tip::before {
  content: '';
  position: absolute;
  top: -7px;
  right: 19px;
  width: 12px;
  height: 12px;
  transform: rotate(45deg);
  background: var(--tip-bg);
  border-top: inherit;
  border-left: inherit;
}

.api-account-setup__demo-tip svg {
  position: absolute;
  top: 14px;
  right: 12px;
  width: 15px;
}

.api-account-setup__demo-tip strong {
  font-size: 14px;
  color: var(--text-primary);
}

.api-account-setup__demo-tip b {
  color: var(--accent-gold);
}

.api-account-setup__demo-tip:hover svg {
  color: color-mix(in srgb, var(--accent-gold) 74%, var(--text-primary));
}

@media (max-width: 720px) {
  .api-account-setup__top-row {
    grid-template-columns: minmax(120px, 1fr) minmax(0, 1.7fr);
  }

  .api-account-setup__fields {
    grid-template-columns: 1fr;
  }

  .api-account-setup__add-btn {
    min-height: 24px;
  }
}
</style>
