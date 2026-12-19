<script setup>
import { ref } from 'vue'
import { tGlobal } from '@/i18n'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import TwitterLogoIcon from '@/components/account/socialAccounts/TwitterLogoIcon.vue'
import { SOCIAL_MEDIA_PLATFORM_DISPLAY_NAME_TWITTER } from '@/constants/socialMediaPlatformDisplayNames'
import twitterBearerTokenCopyImage from '@/assets/images/social-accounts/twitter/twitter-bearer-token-copy.png'
import twitterBearerTokenGenerateImage from '@/assets/images/social-accounts/twitter/twitter-bearer-token-generate.png'
import twitterBearerTokenRegenerateConfirmImage from '@/assets/images/social-accounts/twitter/twitter-bearer-token-regenerate-confirm.png'
import twitterBuyCreditsImage from '@/assets/images/social-accounts/twitter/twitter-buy-credits.png'
import twitterDeveloperAppsDevelopmentImage from '@/assets/images/social-accounts/twitter/twitter-developer-apps-development.png'
import twitterDeveloperOnboardingUseCaseImage from '@/assets/images/social-accounts/twitter/twitter-developer-onboarding-use-case.png'

const emit = defineEmits(['add-account'])
const TWITTER_DEVELOPER_ONBOARDING_URL = 'https://console.x.com/onboarding'
const twitterGuideImages = Object.freeze({
  bearerTokenCopy: twitterBearerTokenCopyImage,
  bearerTokenGenerate: twitterBearerTokenGenerateImage,
  bearerTokenRegenerateConfirm: twitterBearerTokenRegenerateConfirmImage,
  buyCredits: twitterBuyCreditsImage,
  developerAppsDevelopment: twitterDeveloperAppsDevelopmentImage,
  developerOnboardingUseCase: twitterDeveloperOnboardingUseCaseImage,
})

const getWarningSequence = (value) => String(value ?? '').match(/^\s*\d+\./)?.[0] || ''
const stripWarningSequence = (value) => String(value ?? '').replace(/^\s*\d+\.\s*/, '')

const formValues = ref({
  label: '',
  bearerToken: '',
})

const handleInput = (fieldKey, event) => {
  formValues.value = {
    ...formValues.value,
    [fieldKey]: String(event?.target?.value ?? ''),
  }
}

const handlePaste = async (fieldKey) => {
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

const handleAddAccount = () => {
  const label = String(formValues.value.label || '').trim()
  if (!label) {
    window.alert(tGlobal('ui.app.text.social_accounts_twitter_label_required_alert'))
    return
  }
  const bearerToken = String(formValues.value.bearerToken || '').trim()
  if (!bearerToken) {
    window.alert(
      tGlobal('ui.app.text.api_accounts_required_missing_alert_param0', {
        p0: tGlobal('ui.app.text.social_accounts_field_twitter_bearer_token'),
      }),
    )
    return
  }
  emit('add-account', {
    label,
    bearerToken,
  })
  formValues.value = { label: '', bearerToken: '' }
}
</script>

<template>
  <section class="trade-panel twitter-account-setup">
    <div class="twitter-account-setup__top-row">
      <div class="twitter-account-setup__platform">
        <span class="twitter-account-setup__logo">
          <TwitterLogoIcon />
        </span>
        <span class="twitter-account-setup__platform-name">
          {{ SOCIAL_MEDIA_PLATFORM_DISPLAY_NAME_TWITTER }}
        </span>
      </div>
      <div class="input-wrapper twitter-account-setup__nickname-shell">
        <input
          class="no-border twitter-account-setup__nickname-input"
          :value="formValues.label"
          type="text"
          autocomplete="off"
          spellcheck="false"
          :placeholder="$t('ui.app.text.social_accounts_twitter_label_placeholder')"
          @input="handleInput('label', $event)"
        />
      </div>
      <button type="button" class="twitter-account-setup__add-btn" @click="handleAddAccount">
        {{ $t('ui.app.text.api_accounts_add_button') }}
      </button>
    </div>

    <div class="twitter-account-setup__fields">
      <label class="twitter-account-setup__label">
        {{ $t('ui.app.text.social_accounts_field_twitter_bearer_token') }}
      </label>
      <div class="input-wrapper settings-inline-input-shell twitter-account-setup__field-shell">
        <input
          class="no-border twitter-account-setup__input"
          :value="formValues.bearerToken"
          type="password"
          autocomplete="off"
          spellcheck="false"
          :placeholder="$t('ui.app.text.api_accounts_required_placeholder')"
          @input="handleInput('bearerToken', $event)"
        />
        <span class="twitter-account-setup__field-actions">
          <button type="button" class="twitter-account-setup__paste-btn" @click="handlePaste('bearerToken')">
            {{ $t('ui.app.text.api_accounts_field_paste_button') }}
          </button>
        </span>
      </div>
    </div>

    <div class="twitter-account-setup__warning">
      <div class="twitter-account-setup__warning-box">
        <div class="twitter-account-setup__warning-line">
          <span class="twitter-account-setup__warning-nowrap">
            <span class="twitter-account-setup__warning-seq">
              {{ getWarningSequence($t('ui.app.text.social_accounts_twitter_guide_1_before_link')) }}
            </span>
            <span>{{ stripWarningSequence($t('ui.app.text.social_accounts_twitter_guide_1_before_link')) }}</span>
            <a
              class="twitter-account-setup__warning-link-btn"
              :href="TWITTER_DEVELOPER_ONBOARDING_URL"
              target="_blank"
              rel="noopener noreferrer"
              :aria-label="$t('ui.app.text.social_accounts_twitter_developer_link_label')"
              :title="$t('ui.app.text.social_accounts_twitter_developer_link_label')"
            >
              <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                <path d="M10.0002 5H8.2002C7.08009 5 6.51962 5 6.0918 5.21799C5.71547 5.40973 5.40973 5.71547 5.21799 6.0918C5 6.51962 5 7.08009 5 8.2002V15.8002C5 16.9203 5 17.4801 5.21799 17.9079C5.40973 18.2842 5.71547 18.5905 6.0918 18.7822C6.5192 19 7.07899 19 8.19691 19H15.8031C16.921 19 17.48 19 17.9074 18.7822C18.2837 18.5905 18.5905 18.2839 18.7822 17.9076C19 17.4802 19 16.921 19 15.8031V14M20 9V4M20 4H15M20 4L13 11" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
              </svg>
            </a>
          </span>
          <span>{{ $t('ui.app.text.social_accounts_twitter_guide_1_after_link') }}</span><span class="twitter-account-setup__warning-nowrap">&nbsp;<InfoIcon
              class="twitter-account-setup__warning-info-icon"
              width="680px"
              tooltip-class="twitter-account-setup__guide-tooltip"
            >
              <img
                class="twitter-account-setup__guide-image"
                :src="twitterGuideImages.developerOnboardingUseCase"
                :alt="$t('ui.app.text.social_accounts_twitter_guide_image_1_alt')"
              />
            </InfoIcon>&nbsp;
          </span>
        </div>
        <div class="twitter-account-setup__warning-line">
          <span>{{ $t('ui.app.text.social_accounts_twitter_guide_1_apps') }}</span><span class="twitter-account-setup__warning-nowrap">&nbsp;<InfoIcon
              class="twitter-account-setup__warning-info-icon"
              width="680px"
              tooltip-class="twitter-account-setup__guide-tooltip"
            >
              <img
                class="twitter-account-setup__guide-image"
                :src="twitterGuideImages.developerAppsDevelopment"
                :alt="$t('ui.app.text.social_accounts_twitter_guide_image_2_alt')"
              />
            </InfoIcon>&nbsp;
          </span>
        </div>
        <div class="twitter-account-setup__warning-line">
          <span>{{ $t('ui.app.text.social_accounts_twitter_guide_1_generate') }}</span><span class="twitter-account-setup__warning-nowrap">&nbsp;<InfoIcon
              class="twitter-account-setup__warning-info-icon"
              width="680px"
              tooltip-class="twitter-account-setup__guide-tooltip"
            >
              <img
                class="twitter-account-setup__guide-image"
                :src="twitterGuideImages.bearerTokenGenerate"
                :alt="$t('ui.app.text.social_accounts_twitter_guide_image_3_alt')"
              />
            </InfoIcon>&nbsp;
          </span>
          <span>{{ $t('ui.app.text.social_accounts_twitter_guide_1_confirm') }}</span><span class="twitter-account-setup__warning-nowrap">&nbsp;<InfoIcon
              class="twitter-account-setup__warning-info-icon"
              width="520px"
              tooltip-class="twitter-account-setup__guide-tooltip"
            >
              <img
                class="twitter-account-setup__guide-image"
                :src="twitterGuideImages.bearerTokenRegenerateConfirm"
                :alt="$t('ui.app.text.social_accounts_twitter_guide_image_4_alt')"
              />
            </InfoIcon>&nbsp;
          </span>
        </div>
        <div class="twitter-account-setup__warning-line">
          <span>{{ $t('ui.app.text.social_accounts_twitter_guide_1_copy') }}</span><span class="twitter-account-setup__warning-nowrap">&nbsp;<InfoIcon
              class="twitter-account-setup__warning-info-icon"
              width="520px"
              tooltip-class="twitter-account-setup__guide-tooltip"
            >
              <img
                class="twitter-account-setup__guide-image"
                :src="twitterGuideImages.bearerTokenCopy"
                :alt="$t('ui.app.text.social_accounts_twitter_guide_image_5_alt')"
              />
            </InfoIcon>&nbsp;
          </span>
          <span>{{ $t('ui.app.text.social_accounts_twitter_guide_1_finish') }}</span>
        </div>
        <div class="twitter-account-setup__warning-line">
          <span class="twitter-account-setup__warning-seq">
            {{ getWarningSequence($t('ui.app.text.social_accounts_twitter_guide_2_before_image')) }}
          </span>
          <span>{{ stripWarningSequence($t('ui.app.text.social_accounts_twitter_guide_2_before_image')) }}</span><span class="twitter-account-setup__warning-nowrap">&nbsp;<InfoIcon
              class="twitter-account-setup__warning-info-icon"
              width="680px"
              tooltip-class="twitter-account-setup__guide-tooltip"
            >
              <img
                class="twitter-account-setup__guide-image"
                :src="twitterGuideImages.buyCredits"
                :alt="$t('ui.app.text.social_accounts_twitter_guide_image_6_alt')"
              />
            </InfoIcon>&nbsp;
          </span>
          <span>{{ $t('ui.app.text.social_accounts_twitter_guide_2_after_image') }}</span>
        </div>
        <div>
          <span class="twitter-account-setup__warning-seq">
            {{ getWarningSequence($t('ui.app.text.social_accounts_twitter_guide_3_filtered_stream')) }}
          </span>
          <span>{{ stripWarningSequence($t('ui.app.text.social_accounts_twitter_guide_3_filtered_stream')) }}</span>
        </div>
        <div class="twitter-account-setup__warning-danger">
          <span class="twitter-account-setup__warning-seq">
            {{ getWarningSequence($t('ui.app.text.social_accounts_twitter_guide_3')) }}
          </span>
          <span>{{ stripWarningSequence($t('ui.app.text.social_accounts_twitter_guide_3')) }}</span>
        </div>
        <div class="twitter-account-setup__warning-line">
          <span class="twitter-account-setup__warning-seq">
            {{ getWarningSequence($t('ui.app.text.social_accounts_twitter_guide_4_before_image')) }}
          </span>
          <span>{{ stripWarningSequence($t('ui.app.text.social_accounts_twitter_guide_4_before_image')) }}</span><span class="twitter-account-setup__warning-nowrap">&nbsp;<InfoIcon
              class="twitter-account-setup__warning-info-icon"
              width="520px"
              tooltip-class="twitter-account-setup__guide-tooltip"
            >
              <img
                class="twitter-account-setup__guide-image"
                :src="twitterGuideImages.bearerTokenCopy"
                :alt="$t('ui.app.text.social_accounts_twitter_guide_image_5_alt')"
              />
            </InfoIcon>&nbsp;
          </span>
          <span>{{ $t('ui.app.text.social_accounts_twitter_guide_4_after_image') }}</span>
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.twitter-account-setup {
  --twitter-account-setup-action-height: calc(12px * 1.2 + 8px);

  display: flex;
  flex-direction: column;
  gap: 24px;
  padding: 11px 18px;
}

.twitter-account-setup__top-row {
  display: grid;
  grid-template-columns: minmax(128px, 1fr) minmax(180px, 240px) max-content;
  gap: 10px;
  align-items: center;
}

.twitter-account-setup__platform {
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--text-primary);
  font-size: 12px;
  font-weight: 600;
  line-height: 1.2;
}

.twitter-account-setup__logo {
  width: 16px;
  height: 16px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  color: var(--text-primary);
}

.twitter-account-setup__logo :deep(svg) {
  width: 100%;
  height: 100%;
  display: block;
}

.twitter-account-setup__platform-name {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.twitter-account-setup__nickname-shell {
  min-width: 0;
  height: var(--twitter-account-setup-action-height);
  min-height: var(--twitter-account-setup-action-height);
  padding: 0 9px;
}

.twitter-account-setup__nickname-input {
  height: 100%;
  font-size: 12px;
  line-height: 1.2;
}

.twitter-account-setup__add-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  height: var(--twitter-account-setup-action-height);
  min-height: var(--twitter-account-setup-action-height);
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
}

.twitter-account-setup__fields {
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr);
  column-gap: 24px;
  row-gap: 16px;
  align-items: center;
}

.twitter-account-setup__label {
  margin: 0;
  color: var(--text-secondary);
  font-size: 13px;
  line-height: 1.2;
  text-align: left;
  white-space: nowrap;
}

.twitter-account-setup__field-shell {
  min-width: 0;
  height: 40px;
  min-height: 40px;
  padding: 0 6px 0 12px;
}

.twitter-account-setup__field-shell :deep(input.no-border) {
  height: 100%;
  font-size: 14px;
  line-height: 1.2;
}

.twitter-account-setup__field-actions {
  display: inline-flex;
  align-items: center;
  justify-content: flex-end;
  flex: 0 0 auto;
  height: 100%;
  margin-left: 8px;
}

.twitter-account-setup__paste-btn {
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

.twitter-account-setup__paste-btn:hover {
  color: var(--accent-gold);
}

.twitter-account-setup__warning-box {
  border: 1px solid color-mix(in srgb, #d8a400 72%, var(--border-color));
  border-radius: 6px;
  padding: 8px 12px;
  color: color-mix(in srgb, #d8a400 84%, var(--text-primary));
  background: color-mix(in srgb, #d8a400 10%, var(--bg-card));
  font-size: 12px;
  line-height: 1.55;
}

.twitter-account-setup__warning-line {
  display: block;
}

.twitter-account-setup__warning-nowrap {
  display: inline-flex;
  align-items: center;
  white-space: nowrap;
  vertical-align: text-bottom;
}

.twitter-account-setup__warning-danger {
  color: var(--accent-red);
}

.twitter-account-setup__warning-seq {
  margin-right: 4px;
  color: var(--text-primary);
}

.twitter-account-setup__warning-link-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 16px;
  height: 16px;
  margin-left: 4px;
  padding: 0;
  color: color-mix(in srgb, var(--text-secondary) 84%, var(--accent-gold) 16%);
  text-decoration: none;
  cursor: pointer;
  transition: color 0.18s ease, transform 0.18s ease;
}

.twitter-account-setup__warning-link-btn:hover,
.twitter-account-setup__warning-link-btn:focus-visible {
  color: var(--text-primary);
  transform: translateY(-1px);
  outline: none;
}

.twitter-account-setup__warning-link-btn svg {
  width: 13px;
  height: 13px;
  overflow: visible;
  shape-rendering: geometricPrecision;
}

.twitter-account-setup__warning-info-icon {
  width: 16px;
  height: 16px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.twitter-account-setup__warning-info-icon :deep(.info-icon) {
  width: 13px;
  height: 13px;
}

.twitter-account-setup__guide-image {
  display: block;
  max-width: 100%;
  height: auto;
  max-height: min(72vh, 620px);
  border-radius: 4px;
}

@media (max-width: 720px) {
  .twitter-account-setup__top-row,
  .twitter-account-setup__fields {
    grid-template-columns: 1fr;
  }
}
</style>

