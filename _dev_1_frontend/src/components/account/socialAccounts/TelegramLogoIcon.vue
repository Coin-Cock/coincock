<script setup>
import { TELEGRAM_ACCOUNT_LOGO_SVG } from '@/components/account/socialAccounts/telegramLogoIcon'
</script>

<template>
  <span class="telegram-logo-icon" v-html="TELEGRAM_ACCOUNT_LOGO_SVG"></span>
</template>

<style scoped>
.telegram-logo-icon {
  width: 100%;
  height: 100%;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.telegram-logo-icon :deep(svg) {
  width: 100%;
  height: 100%;
  display: block;
}
</style>
