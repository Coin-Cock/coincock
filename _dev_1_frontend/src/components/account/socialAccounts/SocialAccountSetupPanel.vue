<script setup>
import { computed, ref } from 'vue'
import { tGlobal } from '@/i18n'
import TelegramLogoIcon from '@/components/account/socialAccounts/TelegramLogoIcon.vue'
import {
  getSocialAccountFields,
  getSocialAccountPlatformOption,
} from '@/components/account/socialAccounts/socialAccountDefinitions'

const emit = defineEmits(['add-account'])
const TELEGRAM_SOCIAL_ACCOUNT_PLATFORM_ID = 'telegram'
const TELEGRAM_API_AUTH_URL = 'https://my.telegram.org/auth'

const formValues = ref({})
const activePlatform = computed(() =>
  getSocialAccountPlatformOption(TELEGRAM_SOCIAL_ACCOUNT_PLATFORM_ID),
)
const activeFields = computed(() => getSocialAccountFields(TELEGRAM_SOCIAL_ACCOUNT_PLATFORM_ID))

const getWarningSequence = (value) => String(value ?? '').match(/^\s*\d+\./)?.[0] || ''
const stripWarningSequence = (value) => String(value ?? '').replace(/^\s*\d+\.\s*/, '')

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

const validateAndBuildAccount = () => {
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

  const apiId = Number.parseInt(params.apiId, 10)
  if (!Number.isFinite(apiId) || apiId <= 0) {
    window.alert(tGlobal('ui.app.text.social_accounts_api_id_invalid_alert'))
    return null
  }

  return {
    platformId: activePlatform.value.id,
    platformName: activePlatform.value.displayName,
    source: 'managed',
    params,
  }
}

const handleAddAccount = () => {
  const account = validateAndBuildAccount()
  if (!account) return
  emit('add-account', account)
  formValues.value = {}
}
</script>

<template>
  <section class="trade-panel social-account-setup">
    <div class="social-account-setup__top-row">
      <div class="social-account-platform-static">
        <span class="social-account-platform-logo">
          <TelegramLogoIcon />
        </span>
        <span class="social-account-platform-static__name">{{ activePlatform.displayName }}</span>
      </div>

      <button
        type="button"
        class="social-account-setup__add-btn"
        @click="handleAddAccount"
      >
        {{ $t('ui.app.text.api_accounts_add_button') }}
      </button>
    </div>

    <div class="social-account-setup__fields">
      <div
        v-for="field in activeFields"
        :key="field.key"
        class="social-account-setup__field-row"
      >
        <label class="social-account-setup__field-label">
          {{ $t(field.labelKey) }}
        </label>
        <div class="input-wrapper settings-inline-input-shell social-account-setup__field-shell">
          <input
            class="no-border social-account-setup__field-input"
            :value="formValues[field.key] || ''"
            type="text"
            autocomplete="off"
            spellcheck="false"
            :placeholder="$t('ui.app.text.api_accounts_required_placeholder')"
            @input="handleFieldInput(field.key, $event)"
          />
          <span class="social-account-setup__field-actions">
            <button
              type="button"
              class="social-account-setup__field-paste-btn"
              @click="handleFieldPaste(field.key)"
            >
              {{ $t('ui.app.text.api_accounts_field_paste_button') }}
            </button>
          </span>
        </div>
      </div>
    </div>

    <div class="social-account-setup__warning">
      <div class="social-account-setup__warning-box">
        <div class="social-account-setup__warning-line">
          <span class="social-account-setup__warning-seq">
            {{ getWarningSequence($t('ui.app.text.social_accounts_warning_1_before_link')) }}
          </span>
          <span>{{ stripWarningSequence($t('ui.app.text.social_accounts_warning_1_before_link')) }}</span>
          <a
            class="social-account-setup__warning-link-btn"
            :href="TELEGRAM_API_AUTH_URL"
            target="_blank"
            rel="noopener noreferrer"
            :aria-label="$t('ui.app.text.social_accounts_telegram_official_link_label')"
            :title="$t('ui.app.text.social_accounts_telegram_official_link_label')"
          >
            <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <path d="M10.0002 5H8.2002C7.08009 5 6.51962 5 6.0918 5.21799C5.71547 5.40973 5.40973 5.71547 5.21799 6.0918C5 6.51962 5 7.08009 5 8.2002V15.8002C5 16.9203 5 17.4801 5.21799 17.9079C5.40973 18.2842 5.71547 18.5905 6.0918 18.7822C6.5192 19 7.07899 19 8.19691 19H15.8031C16.921 19 17.48 19 17.9074 18.7822C18.2837 18.5905 18.5905 18.2839 18.7822 17.9076C19 17.4802 19 16.921 19 15.8031V14M20 9V4M20 4H15M20 4L13 11" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
            </svg>
          </a>
          <span>{{ $t('ui.app.text.social_accounts_warning_1_after_link') }}</span>
        </div>
        <div class="social-account-setup__warning-line">
          <span class="social-account-setup__warning-seq">
            {{ getWarningSequence($t('ui.app.text.social_accounts_warning_2')) }}
          </span>
          <span>{{ stripWarningSequence($t('ui.app.text.social_accounts_warning_2')) }}</span>
        </div>
        <div class="social-account-setup__warning-line social-account-setup__warning-danger">
          <span class="social-account-setup__warning-seq">
            {{ getWarningSequence($t('ui.app.text.social_accounts_warning_3')) }}
          </span>
          <span>{{ stripWarningSequence($t('ui.app.text.social_accounts_warning_3')) }}</span>
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.social-account-setup {
  display: flex;
  flex-direction: column;
  gap: 24px;
  padding: 11px 18px;
}

.social-account-setup__top-row {
  display: grid;
  grid-template-columns: minmax(128px, 1fr) max-content;
  gap: 10px;
  align-items: stretch;
}

.social-account-platform-static {
  min-width: 0;
  min-height: 0;
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--text-primary);
  font-size: 12px;
  font-weight: 600;
  line-height: 1.2;
  padding: 3px 0;
}

.social-account-platform-static__name {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.social-account-platform-logo {
  width: 16px;
  height: 16px;
  flex: 0 0 auto;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  color: #3390ec;
}

.social-account-platform-logo :deep(svg) {
  width: 100%;
  height: 100%;
  display: block;
}

.social-account-setup__add-btn {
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

.social-account-setup__fields {
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr);
  column-gap: 24px;
  row-gap: 16px;
  align-items: center;
}

.social-account-setup__field-row {
  display: contents;
}

.social-account-setup__field-label {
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

.social-account-setup__field-shell {
  min-width: 0;
  height: 40px;
  min-height: 40px;
  padding: 0 6px 0 12px;
}

.social-account-setup__field-shell :deep(input.no-border) {
  height: 100%;
  font-size: 14px;
  line-height: 1.2;
}

.social-account-setup__field-input {
  position: relative;
  z-index: 1;
}

.social-account-setup__field-actions {
  position: relative;
  z-index: 2;
  display: inline-flex;
  align-items: center;
  justify-content: flex-end;
  flex: 0 0 auto;
  height: 100%;
  margin-left: 8px;
}

.social-account-setup__field-paste-btn {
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

.social-account-setup__field-paste-btn:hover {
  color: var(--accent-gold);
}

.social-account-setup__warning-box {
  border: 1px solid color-mix(in srgb, #d8a400 72%, var(--border-color));
  border-radius: 6px;
  padding: 8px 12px;
  color: color-mix(in srgb, #d8a400 84%, var(--text-primary));
  background: color-mix(in srgb, #d8a400 10%, var(--bg-card));
  font-size: 12px;
  line-height: 1.55;
}

.social-account-setup__warning-line {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0 4px;
}

.social-account-setup__warning-danger {
  color: var(--accent-red);
}

.social-account-setup__warning-seq {
  color: var(--text-primary);
}

.social-account-setup__warning-link-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 16px;
  height: 16px;
  padding: 0;
  color: color-mix(in srgb, var(--text-secondary) 84%, var(--accent-gold) 16%);
  text-decoration: none;
  cursor: pointer;
  transition: color 0.18s ease, transform 0.18s ease;
}

.social-account-setup__warning-link-btn:hover,
.social-account-setup__warning-link-btn:focus-visible {
  color: #3390ec;
  transform: translateY(-1px);
  outline: none;
}

.social-account-setup__warning-link-btn svg {
  width: 13px;
  height: 13px;
  overflow: visible;
  shape-rendering: geometricPrecision;
}

@media (max-width: 720px) {
  .social-account-setup__top-row,
  .social-account-setup__fields {
    grid-template-columns: 1fr;
  }

  .social-account-setup__add-btn {
    min-height: 24px;
  }
}
</style>
