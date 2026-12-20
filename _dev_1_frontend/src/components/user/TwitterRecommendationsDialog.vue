<script setup>
import NavigationDialog from '@/components/shared/NavigationDialog.vue'
import TelegramLogoIcon from '@/components/account/socialAccounts/TelegramLogoIcon.vue'
import DiscordCommunityIcon from '@/components/account/socialAccounts/DiscordCommunityIcon.vue'
import TwitterLogoIcon from '@/components/account/socialAccounts/TwitterLogoIcon.vue'
import officialAvatar from '@/assets/twitter-CoinCockApp.jpg'
import recommendedAvatar from '@/assets/twitter-hazenlee.jpg'

const open = defineModel({ type: Boolean, required: true })
const accounts = [
  { category: 'official', username: 'CoinCockApp', avatar: officialAvatar },
  { category: 'recommended', username: 'hazenlee', avatar: recommendedAvatar },
]
</script>

<template>
  <NavigationDialog
    v-model="open"
    :title="$t('ui.twitter_recommendations.title')"
    :reopen-target="$t('ui.twitter_recommendations.reopen_target')"
  >
    <div class="twitter-accounts">
      <a
        v-for="account in accounts"
        :key="account.username"
        :href="`https://x.com/${account.username}`"
        target="_blank"
        rel="noopener noreferrer"
      >
        <span class="portrait">
          <img :src="account.avatar" alt="" />
          <TwitterLogoIcon />
        </span>
        <span class="account-label">
          <small>{{ $t(`ui.twitter_recommendations.${account.category}`) }}</small>
          <strong>{{ $t('ui.twitter_recommendations.handle', { username: account.username }) }}</strong>
        </span>
        <svg class="arrow" viewBox="0 0 24 24" fill="none" aria-hidden="true">
          <path d="M6 18 18 6M6 6h12v12" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" />
        </svg>
      </a>
    </div>
    <div class="community">
      <a class="telegram" href="https://t.me/coincock_app" target="_blank" rel="noopener noreferrer">
        <TelegramLogoIcon class="brand" />
        {{ $t('ui.twitter_recommendations.telegram') }}
      </a>
      <a class="discord" href="https://discord.gg/H3ZWZ7kBwy" target="_blank" rel="noopener noreferrer">
        <DiscordCommunityIcon class="brand" />
        {{ $t('ui.twitter_recommendations.discord') }}
      </a>
    </div>
  </NavigationDialog>
</template>

<style scoped>
:global(dialog.navigation-dialog[open]:has(.twitter-accounts)) {
  --navigation-dialog-padding: clamp(16px, 5vw, 26px);
  max-width: 468px;
  height: fit-content;
  max-height: calc(100% - 2 * var(--navigation-dialog-inset));
  background: radial-gradient(ellipse at 0 0, color-mix(in srgb, var(--accent-gold) 9%, transparent), transparent 60%), var(--bg-card);
}

:global(.navigation-dialog .navigation-dialog__body:has(> .twitter-accounts)) {
  flex: 0 1 auto;
  padding-block: 4px 12px;
}

.twitter-accounts a {
  display: flex;
  align-items: center;
  gap: clamp(10px, 3.5vw, 16px);
  padding-block: 20px;
  color: var(--text-primary);
  text-decoration: none;
}

.twitter-accounts a + a {
  border-top: 1px solid var(--border-color);
}

.portrait {
  position: relative;
  flex: none;
}

.portrait svg {
  position: absolute;
  right: -3px;
  bottom: -2px;
  width: 21px;
  padding: 2px;
  border: 2px solid var(--bg-card);
  border-radius: 50%;
  background: #101114;
  color: white;
}

.portrait img {
  display: block;
  width: clamp(44px, 15vw, 60px);
  aspect-ratio: 1;
  border-radius: 50%;
  outline: 1px solid var(--border-color);
  outline-offset: -1px;
}

.account-label {
  display: flex;
  flex-direction: column;
  align-self: stretch;
  justify-content: space-between;
  gap: 8px;
  line-height: 1.1;
  overflow-wrap: anywhere;
}

.twitter-accounts small {
  line-height: 1;
  color: var(--text-secondary);
  font-size: 13px;
}

.twitter-accounts strong {
  font-size: clamp(16px, 4.6vw, 20px);
  letter-spacing: -0.02em;
}

.arrow {
  flex: none;
  width: 20px;
  margin-inline-start: auto;
  color: var(--text-secondary);
}

.twitter-accounts a:is(:hover, :focus-visible) :is(strong, .arrow) {
  color: color-mix(in srgb, var(--accent-gold) 72%, var(--text-primary));
}

.community {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
  margin-top: 10px;
}

.telegram { --brand: #229ed9; }
.discord { --brand: #5865f2; }

.community a {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  min-height: 54px;
  border-radius: 13px;
  border: 1px solid color-mix(in srgb, var(--brand) 32%, var(--border-color));
  background: color-mix(in srgb, var(--brand) 9%, var(--bg-card));
  color: var(--text-primary);
  text-decoration: none;
  font-size: clamp(13px, 3.6vw, 15px);
  font-weight: 600;
  transition: background-color 160ms, border-color 160ms;
}

.community .brand {
  flex: none;
  width: 26px;
  height: 26px;
  color: var(--brand);
}

.community a:is(:hover, :focus-visible) {
  background-color: color-mix(in srgb, var(--brand) 18%, var(--bg-card));
  border-color: var(--brand);
}

@media (max-width: 340px) {
  .community a {
    flex-direction: column;
    gap: 4px;
    padding-block: 10px;
  }
}
</style>
