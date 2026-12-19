<script setup>
import { ref } from 'vue'
import { tGlobal } from '@/i18n'
import DiscordLogoIcon from '@/components/account/socialAccounts/DiscordLogoIcon.vue'

const emit = defineEmits(['add-account'])

const formValues = ref({ label: '', botToken: '', enableMembersIntent: false })

const handleInput = (fieldKey, event) => {
  formValues.value = {
    ...formValues.value,
    [fieldKey]: String(event?.target?.value ?? ''),
  }
}

const handlePaste = async () => {
  if (!navigator?.clipboard?.readText) {
    window.alert(tGlobal('ui.app.text.discord_account_clipboard_read_failed'))
    return
  }
  try {
    formValues.value = { ...formValues.value, botToken: await navigator.clipboard.readText() }
  } catch {
    window.alert(tGlobal('ui.app.text.discord_account_clipboard_read_failed'))
  }
}

const handleAddAccount = () => {
  const label = String(formValues.value.label || '').trim()
  if (!label) {
    window.alert(tGlobal('ui.app.text.discord_account_label_required_alert'))
    return
  }
  const botToken = String(formValues.value.botToken || '').trim()
  if (!botToken) {
    window.alert(tGlobal('ui.app.text.discord_account_bot_token_required_alert'))
    return
  }
  emit('add-account', {
    label,
    botToken,
    enableMembersIntent: Boolean(formValues.value.enableMembersIntent),
  })
  formValues.value = { label: '', botToken: '', enableMembersIntent: false }
}
</script>

<template>
  <section class="trade-panel discord-account-setup">
    <div class="discord-account-setup__top-row">
      <div class="discord-account-setup__platform">
        <span class="discord-account-setup__logo"><DiscordLogoIcon /></span>
        <span>{{ $t('ui.app.text.discord_account_platform') }}</span>
      </div>
      <div class="input-wrapper discord-account-setup__nickname-shell">
        <input
          class="no-border discord-account-setup__nickname-input"
          :value="formValues.label"
          type="text"
          autocomplete="off"
          spellcheck="false"
          :placeholder="$t('ui.app.text.discord_account_label_placeholder')"
          @input="handleInput('label', $event)"
        />
      </div>
      <button type="button" class="discord-account-setup__add-btn" @click="handleAddAccount">
        {{ $t('ui.app.text.discord_account_add_button') }}
      </button>
    </div>

    <div class="discord-account-setup__fields">
      <label class="discord-account-setup__label">
        {{ $t('ui.app.text.discord_account_field_bot_token') }}
      </label>
      <div class="input-wrapper settings-inline-input-shell discord-account-setup__field-shell">
        <input
          class="no-border discord-account-setup__input"
          :value="formValues.botToken"
          type="password"
          autocomplete="off"
          spellcheck="false"
          :placeholder="$t('ui.app.text.discord_account_bot_token_placeholder')"
          @input="handleInput('botToken', $event)"
        />
        <button type="button" class="discord-account-setup__paste-btn" @click="handlePaste">
          {{ $t('ui.app.text.discord_account_paste_button') }}
        </button>
      </div>
    </div>

    <label class="discord-account-setup__members-intent-toggle">
      <input v-model="formValues.enableMembersIntent" type="checkbox" />
      <span>{{ $t('ui.app.text.discord_account_enable_members_intent_label') }}</span>
    </label>

    <p class="discord-account-setup__notice">
      {{ $t('ui.app.text.discord_account_bot_token_notice') }}
    </p>
    <p class="discord-account-setup__members-intent-notice">
      {{ $t('ui.app.text.discord_account_enable_members_intent_notice') }}
    </p>
  </section>
</template>

<style scoped>
.discord-account-setup {
  --discord-account-action-height: calc(12px * 1.2 + 8px);
  display: flex;
  flex-direction: column;
  gap: 18px;
  padding: 11px 18px;
}

.discord-account-setup__top-row {
  display: grid;
  grid-template-columns: minmax(128px, 1fr) minmax(180px, 240px) max-content;
  gap: 10px;
  align-items: center;
}

.discord-account-setup__platform {
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--text-primary);
  font-size: 12px;
  font-weight: 600;
}

.discord-account-setup__logo {
  width: 16px;
  height: 16px;
  display: inline-flex;
  color: #5865f2;
}

.discord-account-setup__logo :deep(svg) {
  width: 100%;
  height: 100%;
}

.discord-account-setup__nickname-shell {
  min-width: 0;
  height: var(--discord-account-action-height);
  min-height: var(--discord-account-action-height);
  padding: 0 9px;
}

.discord-account-setup__nickname-input {
  height: 100%;
  font-size: 12px;
}

.discord-account-setup__add-btn {
  height: var(--discord-account-action-height);
  min-height: var(--discord-account-action-height);
  padding: 3px 10px;
  border: 1px solid var(--accent-gold);
  border-radius: 6px;
  background: var(--bg-card);
  color: var(--accent-gold);
  font-size: 12px;
  font-weight: 700;
  cursor: pointer;
}

.discord-account-setup__fields {
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr);
  gap: 12px 24px;
  align-items: center;
}

.discord-account-setup__label,
.discord-account-setup__notice,
.discord-account-setup__members-intent-notice {
  margin: 0;
  color: var(--text-secondary);
  font-size: 13px;
  line-height: 1.5;
}

.discord-account-setup__field-shell {
  min-width: 0;
  height: 40px;
  min-height: 40px;
  padding: 0 6px 0 12px;
}

.discord-account-setup__input {
  height: 100%;
  font-size: 14px;
}

.discord-account-setup__paste-btn {
  flex: 0 0 auto;
  padding: 0;
  border: none;
  background: transparent;
  color: var(--text-secondary);
  font: inherit;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
}

.discord-account-setup__paste-btn:hover {
  color: var(--accent-gold);
}

.discord-account-setup__notice {
  padding: 8px 12px;
  border: 1px solid color-mix(in srgb, #5865f2 55%, var(--border-color));
  border-radius: 6px;
  background: color-mix(in srgb, #5865f2 9%, var(--bg-card));
}

.discord-account-setup__members-intent-toggle {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  align-self: flex-start;
  color: var(--text-primary);
  font-size: 13px;
  cursor: pointer;
}

.discord-account-setup__members-intent-toggle input {
  width: 14px;
  height: 14px;
  margin: 0;
  accent-color: #5865f2;
}

.discord-account-setup__members-intent-notice {
  padding: 0 12px;
}

@media (max-width: 720px) {
  .discord-account-setup__top-row,
  .discord-account-setup__fields {
    grid-template-columns: 1fr;
  }
}
</style>
