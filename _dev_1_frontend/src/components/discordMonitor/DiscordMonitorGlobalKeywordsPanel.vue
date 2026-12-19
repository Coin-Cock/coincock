<script setup>
import { ref } from 'vue'
import { onPageRefreshMounted as onMounted } from '@/composables/app/usePageRefresh'
import {
  fetchDiscordMonitorGlobalKeywords,
  saveDiscordMonitorGlobalKeywords,
} from '@/components/discordMonitor/discordMonitorTaskService'

const blacklistText = ref('')
const whitelistText = ref('')
const loading = ref(false)
const saving = ref(false)

const splitKeywords = (value) =>
  String(value || '')
    .split(/\r?\n|,/)
    .map((item) => item.trim())
    .filter(Boolean)

const load = async () => {
  loading.value = true
  try {
    const settings = await fetchDiscordMonitorGlobalKeywords()
    blacklistText.value = String(settings?.blacklist_text || '')
    whitelistText.value = String(settings?.whitelist_text || '')
  } finally {
    loading.value = false
  }
}

const save = async () => {
  if (saving.value) return
  saving.value = true
  try {
    const settings = await saveDiscordMonitorGlobalKeywords({
      blacklistText: blacklistText.value,
      blacklistKeywords: splitKeywords(blacklistText.value),
      whitelistText: whitelistText.value,
      whitelistKeywords: splitKeywords(whitelistText.value),
    })
    blacklistText.value = String(settings?.blacklist_text || '')
    whitelistText.value = String(settings?.whitelist_text || '')
  } finally {
    saving.value = false
  }
}

onMounted(() => load().catch(() => {}))
</script>

<template>
  <section class="discord-monitor-global-keywords">
    <header>
      <h3>{{ $t('ui.app.text.discord_monitor_global_keywords_title') }}</h3>
      <button type="button" :disabled="loading || saving" @click="save">
        {{ $t('ui.app.text.discord_monitor_global_keywords_save_button') }}
      </button>
    </header>
    <label>
      <span>{{ $t('ui.app.text.discord_monitor_global_keywords_blacklist_label') }}</span>
      <textarea
        v-model="blacklistText"
        rows="2"
        :disabled="loading || saving"
        :placeholder="$t('ui.app.text.discord_monitor_global_keywords_placeholder')"
      ></textarea>
    </label>
    <label>
      <span>{{ $t('ui.app.text.discord_monitor_global_keywords_whitelist_label') }}</span>
      <textarea
        v-model="whitelistText"
        rows="2"
        :disabled="loading || saving"
        :placeholder="$t('ui.app.text.discord_monitor_global_keywords_placeholder')"
      ></textarea>
    </label>
  </section>
</template>

<style scoped>
.discord-monitor-global-keywords {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px;
  border: 1px solid var(--border-color);
  border-radius: 7px;
  background: color-mix(in srgb, var(--bg-card) 92%, #5865f2 8%);
}
.discord-monitor-global-keywords header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.discord-monitor-global-keywords h3 {
  margin: 0;
  color: var(--text-primary);
  font-size: 13px;
}
.discord-monitor-global-keywords label {
  display: grid;
  gap: 5px;
  color: var(--text-secondary);
  font-size: 12px;
}
.discord-monitor-global-keywords textarea {
  resize: vertical;
  border: 1px solid var(--border-color);
  border-radius: 5px;
  background: var(--bg-input);
  color: var(--text-primary);
  font: inherit;
  font-size: 12px;
  padding: 5px 7px;
}
.discord-monitor-global-keywords button {
  min-height: 25px;
  padding: 3px 7px;
  border: 1px solid var(--border-color);
  border-radius: 5px;
  background: var(--bg-card);
  color: var(--text-secondary);
  font-size: 11px;
  cursor: pointer;
}
.discord-monitor-global-keywords button:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}
</style>
