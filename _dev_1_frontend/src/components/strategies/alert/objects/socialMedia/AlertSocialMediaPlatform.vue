<script setup>
import { toRefs } from 'vue'
import CustomSelect from '@/components/shared/CustomSelect.vue'

defineOptions({ inheritAttrs: false })

const props = defineProps([
  'ALERT_SOCIAL_MEDIA_PLATFORM_DEFAULT_STORAGE_KEY',
  'isLocked',
  'lockClass',
  'socialMediaPlatformOptions',
])

const {
  ALERT_SOCIAL_MEDIA_PLATFORM_DEFAULT_STORAGE_KEY,
  isLocked,
  lockClass,
  socialMediaPlatformOptions,
} = toRefs(props)

const socialMediaPlatform = defineModel('socialMediaPlatform')
</script>

<template>
  <div class="form-item-group">
    <label>{{ $t('strategy.strategy_alert.text.social_media_platform') }}</label>
    <div class="custom-select-wrapper" :class="lockClass('socialMediaPlatform')">
      <CustomSelect
        v-model="socialMediaPlatform"
        :options="socialMediaPlatformOptions"
        :storage-key="ALERT_SOCIAL_MEDIA_PLATFORM_DEFAULT_STORAGE_KEY"
        :disabled="isLocked('socialMediaPlatform')"
      />
    </div>
  </div>
</template>

<style scoped src="@/components/strategies/alert/StrategyAlert.css"></style>
<style scoped src="@/assets/styles/order-entry-layout.css"></style>
