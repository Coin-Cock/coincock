<script setup>
import { ref } from 'vue'
import DiscordMonitorTaskSettingsModal from './DiscordMonitorTaskSettingsModal.vue'
import DiscordMonitorKeywordFields from './DiscordMonitorKeywordFields.vue'
import { keywordRuleFields, keywordTextIsValid } from '@/components/socialMedia/socialMonitorKeywordRules.js'
import { onPageRefreshMounted as onMounted } from '@/composables/app/usePageRefresh'
import {
  fetchDiscordMonitorGlobalKeywords,
  saveDiscordMonitorGlobalKeywords,
} from '@/components/discordMonitor/discordMonitorTaskService'

const emit = defineEmits(['saved-keywords'])
const blacklistText = ref('')
const whitelistText = ref('')
const loading = ref(false)
const saving = ref(false)
const open = ref(false)
const saved = ref({})

const sync = (settings) => {
  saved.value = settings
  blacklistText.value = String(settings?.blacklist_text || '')
  whitelistText.value = String(settings?.whitelist_text || '')
  emit('saved-keywords', settings)
}

const openSettings = () => {
  sync(saved.value)
  open.value = true
}

const load = async () => {
  loading.value = true
  try {
    const settings = await fetchDiscordMonitorGlobalKeywords()
    sync(settings)
  } finally {
    loading.value = false
  }
}

const save = async () => {
  if (loading.value || saving.value || !keywordTextIsValid(blacklistText.value, whitelistText.value, false)) return
  saving.value = true
  try {
    const settings = await saveDiscordMonitorGlobalKeywords({
      blacklistText: blacklistText.value,
      blacklistKeywords: keywordRuleFields(blacklistText.value),
      whitelistText: whitelistText.value,
      whitelistKeywords: keywordRuleFields(whitelistText.value),
    })
    sync(settings)
    open.value = false
  } finally {
    saving.value = false
  }
}

onMounted(() => load().catch(() => {}))
</script>

<template>
  <button type="button" class="discord-monitor-global-keywords-button" @click="openSettings">
    {{ $t('ui.app.text.discord_monitor_global_keywords_title') }}
  </button>
  <DiscordMonitorTaskSettingsModal
    v-if="open"
    :title="$t('ui.app.text.discord_monitor_global_keywords_title')"
    title-icon="global-keyword"
    compact-body
    :save-disabled="loading || saving || !keywordTextIsValid(blacklistText, whitelistText, false)"
    @close="open = false"
    @save="save"
  >
    <DiscordMonitorKeywordFields
      v-model:blacklist-text="blacklistText"
      v-model:whitelist-text="whitelistText"
      blacklist-label="ui.app.text.discord_monitor_global_keywords_blacklist_label"
      whitelist-label="ui.app.text.discord_monitor_global_keywords_whitelist_label"
      :disabled="loading || saving"
      compact-title
    />
  </DiscordMonitorTaskSettingsModal>
</template>

<style scoped>
.discord-monitor-global-keywords-button {
  justify-self: start;
  align-self: start;
  padding: 4px 8px;
  border: 1px solid var(--border-color);
  border-radius: 5px;
  background: var(--bg-card);
  color: var(--text-primary);
  cursor: pointer;
}
</style>
