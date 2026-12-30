import { computed, ref } from 'vue'
import {
  LARGE_TOAST_PREFERENCES_STORAGE_KEY,
  normalizeDisabledLargeToasts,
} from '@/composables/shared/largeToastPreferences'

const choice = (id, value, label) => Object.freeze({
  id,
  value,
  labelKey: `ui.app.text.${label}`,
})

const selections = (storageKey, options, defaults = options.map(({ value }) => value)) => ({
  storageKey,
  options: Object.freeze(options),
  normalize: (value) => Array.isArray(value)
    ? [...new Set(value.filter((item) => options.some((option) => option.value === item)))]
    : [...defaults],
  decode: JSON.parse,
  encode: JSON.stringify,
})

const exclusive = (storageKey, options, defaultValue, normalizeInput = (value) => value) => {
  const allowed = options.map((option) => typeof option === 'string' ? option : option.value)
  return {
    storageKey,
    options: Object.freeze(options),
    normalize: (value) => {
      const normalized = normalizeInput(value)
      return allowed.includes(normalized) ? normalized : defaultValue
    },
    encode: String,
  }
}

const boolean = (storageKey, defaultValue) => ({
  storageKey,
  normalize: (value) => typeof value === 'boolean' ? value : defaultValue,
  decode: (value) => value === 'true' ? true : value === 'false' ? false : undefined,
  encode: String,
})

const upperCase = (value) => String(value ?? '').trim().toUpperCase()

export const BASE_AMOUNT_MODE = Object.freeze({
  ENABLED: 'ENABLED',
  DISABLED: 'DISABLED',
  DISABLED_ALLOW_TEMP: 'DISABLED_ALLOW_TEMP',
  TEMP_OPEN: 'TEMP_OPEN',
})
export const baseAmountTemporaryUnlock = ref(false)

const cardDrawerActions = [
  choice('pin', 'PIN', 'settings_preferences_card_drawer_pin'),
  choice('feed', 'FEED', 'settings_preferences_card_drawer_feed'),
  choice('alias', 'ALIAS', 'settings_preferences_card_drawer_alias'),
  choice('copy', 'COPY', 'settings_preferences_card_drawer_copy'),
  choice('logs', 'LOGS', 'settings_preferences_card_drawer_logs'),
]

const definitions = {
  taskCardDrawerActions: selections('trade_task_card_drawer_actions', cardDrawerActions),
  planCardDrawerActions: selections('trade_plan_card_drawer_actions', cardDrawerActions),
  soundEffects: selections('trade_sound_effects', [
    choice('task', 'TASK', 'settings_preferences_sound_task_title'),
    choice('sub-task', 'SUB_TASK', 'settings_preferences_sound_sub_task_title'),
    choice('plan', 'PLAN', 'settings_preferences_sound_plan_title'),
  ], ['TASK', 'PLAN']),
  orderConfirm: selections('trade_order_confirm', [
    choice('task', 'TASK', 'settings_preferences_order_task_confirm_title'),
    choice('plan-create', 'PLAN_CREATE', 'settings_preferences_order_plan_create_confirm_title'),
    choice('plan-start', 'PLAN_START', 'settings_preferences_order_plan_start_confirm_title'),
  ]),
  stopConfirm: selections('trade_stop_confirm', [
    choice('task', 'TASK', 'settings_preferences_stop_task_confirm_title'),
    choice('plan', 'PLAN', 'settings_preferences_stop_plan_confirm_title'),
  ]),
  deleteConfirm: selections('trade_delete_confirm', [
    choice('task', 'TASK', 'settings_preferences_delete_task_record_confirm_title'),
    choice('plan', 'PLAN', 'settings_preferences_delete_plan_record_confirm_title'),
  ]),
  autoAlias: selections('trade_auto_alias_preferences', [
    choice('task', 'TASK', 'settings_preferences_auto_alias_task_title'),
    choice('plan', 'PLAN', 'settings_preferences_auto_alias_plan_title'),
    choice('plan-slot', 'PLAN_SLOT', 'settings_preferences_auto_alias_plan_slot_title'),
  ]),
  toastModes: selections('trade_toast_modes', [
    choice('order', 'ORDER', 'settings_preferences_toast_order_title'),
    choice('prompt', 'PROMPT', 'settings_preferences_toast_prompt_title'),
  ]),
  toastPosition: exclusive('trade_toast_position', [
    choice('bottom-right', 'BOTTOM_RIGHT', 'settings_preferences_toast_position_bottom_right'),
    choice('top-right', 'TOP_RIGHT', 'settings_preferences_toast_position_top_right'),
    choice('bottom-left', 'BOTTOM_LEFT', 'settings_preferences_toast_position_bottom_left'),
    choice('top-left', 'TOP_LEFT', 'settings_preferences_toast_position_top_left'),
  ], 'BOTTOM_RIGHT', upperCase),
  baseAmountMode: {
    ...exclusive('trade_base_amount_open_mode', [
      choice('enabled', BASE_AMOUNT_MODE.ENABLED, 'base_amount_mode_enabled'),
      choice('disabled', BASE_AMOUNT_MODE.DISABLED, 'base_amount_mode_disabled'),
      choice('disabled-allow-temp', BASE_AMOUNT_MODE.DISABLED_ALLOW_TEMP, 'base_amount_mode_disabled_allow_temp'),
    ], BASE_AMOUNT_MODE.DISABLED_ALLOW_TEMP, upperCase),
    onSet: () => { baseAmountTemporaryUnlock.value = false },
  },
  autoSwitchBinanceUsdc: boolean('trade_binance_usdc_auto', false),
  convenientQuoteUnitEnabled: boolean('trade_convenient_quote_unit_enabled', true),
  largeToastListExpanded: boolean('trade_large_toast_list_expanded', false),
  disabledLargeToasts: {
    storageKey: LARGE_TOAST_PREFERENCES_STORAGE_KEY,
    normalize: normalizeDisabledLargeToasts,
    decode: JSON.parse,
    encode: JSON.stringify,
  },
}

function createPreference({ storageKey, options, normalize, decode = String, encode, onSet }) {
  let stored
  try {
    const raw = localStorage.getItem(storageKey)
    if (raw !== null) stored = decode(raw)
  } catch {
    // 无法读取本地存储时使用该偏好的默认值。
  }
  const state = ref(normalize(stored))
  const read = () => normalize(state.value)
  const update = (value, persistRequired = false) => {
    const normalized = normalize(value)
    try {
      localStorage.setItem(storageKey, encode(normalized))
    } catch (error) {
      if (persistRequired) throw error
    }
    state.value = normalized
    onSet?.()
  }
  return {
    options,
    normalize,
    read,
    apply: (value) => update(value, true),
    model: computed({
      get: () => state.value,
      set: (value) => update(value),
    }),
  }
}

export const tradingPanelPreferences = Object.freeze(Object.fromEntries(
  Object.entries(definitions).map(([key, definition]) => [key, createPreference(definition)]),
))
