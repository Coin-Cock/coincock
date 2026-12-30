<script setup>
import { computed } from 'vue'
import {
  twitterPastPostsPageSize,
  kolCallsPageSize,
  kolStatsPageSize,
  discordRecordPageSize,
  telegramPastMessagesPageSize,
  telegramRecordPageSize,
  twitterRecordPageSize,
} from '@/composables/user/useSocialMonitorRecordPageSize'

const props = defineProps({
  twitter: Boolean,
  discord: Boolean,
  telegram: Boolean,
})

const fields = [
  { id: 'twitter', preference: twitterRecordPageSize },
  { id: 'twitter_past_posts', platform: 'twitter', preference: twitterPastPostsPageSize },
  { id: 'discord', preference: discordRecordPageSize },
  { id: 'telegram', preference: telegramRecordPageSize },
  { id: 'telegram_past_messages', platform: 'telegram', preference: telegramPastMessagesPageSize },
  { id: 'kol_calls', preference: kolCallsPageSize },
  { id: 'kol_stats', preference: kolStatsPageSize },
]
const visibleFields = computed(() => fields.filter(({ id, platform }) => id.startsWith('kol_') || props[platform || id]))

function updatePageSize(event, preference) {
  const input = event.target
  preference.set(input.value)
  input.value = preference.input.value
}
</script>

<template>
  <div v-if="visibleFields.length" class="settings-record-page-sizes">
    <label v-for="{ id, preference } in visibleFields" :key="id" class="settings-compact-control-row">
      <span class="settings-compact-control-label">
        {{ $t(`ui.app.text.settings_general_${id}_record_page_size_label`) }}
      </span>
      <span class="input-wrapper suffix-input settings-inline-input-shell settings-compact-control-input">
        <input
          :value="preference.input.value"
          class="no-border"
          type="text"
          inputmode="numeric"
          spellcheck="false"
          :placeholder="String(preference.defaultSize)"
          :title="$t('ui.app.text.settings_general_social_record_page_size_hint', { size: preference.defaultSize })"
          @change="updatePageSize($event, preference)"
          @keydown.enter.prevent="$event.target.blur()"
        />
        <span class="suffix settings-inline-input-shell__suffix" aria-hidden="true">
          {{ $t('ui.app.text.settings_general_record_pagination_suffix') }}
        </span>
      </span>
    </label>
  </div>
</template>

<style scoped>
.settings-record-page-sizes {
  display: flex;
  flex-wrap: wrap;
  gap: 10px 16px;
}

.settings-record-page-sizes input {
  text-align: right;
}
</style>
