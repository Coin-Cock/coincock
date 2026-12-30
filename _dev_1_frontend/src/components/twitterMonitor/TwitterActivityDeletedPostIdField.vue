<script setup>
import InfoIcon from '@/components/shared/InfoIcon.vue'
import { getTwitterMonitorTooltipTokenSegments as segments } from './twitterMonitorTooltipTokens'

const model = defineModel({ type: String, required: true })
defineProps({ disabled: Boolean })
const key = 'ui.app.text.twitter_monitor_activity_deleted_post_id_'
</script>

<template>
  <label class="deleted-post-id-field">
    <span class="deleted-post-id-field__heading">
      <span>{{ $t(key + 'label') }}</span>
      <InfoIcon align="right" width="460px">
        <span class="tt-desc deleted-post-id-field__hint">
          <span v-for="(part, index) in segments($t(key + 'hint'))" :key="index"
            :class="{ 'twitter-monitor-tooltip-token': part.type === 'token' }">{{ part.text }}</span>
        </span>
      </InfoIcon>
    </span>
    <span class="input-wrapper">
      <input v-model.trim="model" type="text" inputmode="numeric" autocomplete="off" spellcheck="false"
        :placeholder="$t(key + 'placeholder')" :disabled="disabled" class="no-border" />
    </span>
  </label>
</template>

<style scoped src="./twitter-monitor-tooltip-tokens.css"></style>
<style scoped>
.deleted-post-id-field {
  display: grid;
  gap: var(--order-entry-label-gap, 4px);
  min-width: 0;
}
.deleted-post-id-field__heading {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
}
.deleted-post-id-field__hint { white-space: pre-wrap; }
.deleted-post-id-field input { width: 100%; min-width: 0; }
</style>
