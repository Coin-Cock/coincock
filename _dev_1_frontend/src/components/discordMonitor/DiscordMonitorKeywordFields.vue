<script setup>
import MonitorKeywordRulePreview from '@/components/socialMedia/MonitorKeywordRulePreview.vue'

const blacklistText = defineModel('blacklistText', { type: String, required: true })
const whitelistText = defineModel('whitelistText', { type: String, required: true })

defineProps({
  blacklistLabel: { type: String, required: true },
  whitelistLabel: { type: String, required: true },
  globalBlacklist: { type: Array, default: () => [] },
  globalWhitelist: { type: Array, default: () => [] },
  compactTitle: Boolean,
  disabled: Boolean,
})
</script>

<template>
  <div class="discord-monitor-keyword-fields">
    <label>
      <span>{{ $t(blacklistLabel) }}</span>
      <textarea
        v-model="blacklistText"
        rows="3"
        :disabled="disabled"
        :placeholder="$t('ui.app.text.telegram_monitor_task_field_placeholder')"
      ></textarea>
    </label>
    <label>
      <span>{{ $t(whitelistLabel) }}</span>
      <textarea
        v-model="whitelistText"
        rows="3"
        :disabled="disabled"
        :placeholder="$t('ui.app.text.telegram_monitor_task_field_placeholder')"
      ></textarea>
    </label>
    <MonitorKeywordRulePreview
      class="discord-monitor-keyword-fields__preview"
      literal-plus
      :compact-title="compactTitle"
      :blacklist-text="blacklistText"
      :whitelist-text="whitelistText"
      :blacklist="globalBlacklist"
      :whitelist="globalWhitelist"
    />
  </div>
</template>

<style scoped>
.discord-monitor-keyword-fields {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 6px 12px;
}

.discord-monitor-keyword-fields label {
  display: grid;
  gap: 5px;
  color: var(--text-secondary);
  font-size: 12px;
}

.discord-monitor-keyword-fields textarea {
  width: 100%;
  box-sizing: border-box;
  resize: vertical;
  border: 1px solid var(--border-color);
  border-radius: 5px;
  background: var(--bg-input);
  color: var(--text-primary);
  font: inherit;
  padding: 5px 7px;
}

.discord-monitor-keyword-fields__preview { grid-column: 1 / -1; }
</style>
