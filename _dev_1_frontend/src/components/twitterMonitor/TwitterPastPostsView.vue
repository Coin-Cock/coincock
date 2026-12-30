<script setup>
import { computed, ref, watch } from 'vue'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import { orderEntryTitle as vOrderEntryTitle } from '@/directives/orderEntryTitle'
import TwitterAccountBalance from './TwitterAccountBalance.vue'
import TwitterPublisherSelect from './TwitterPublisherSelect.vue'
import { getTwitterMonitorTooltipTokenSegments as segments } from './twitterMonitorTooltipTokens'
import { pastKey } from './twitterPastPosts'
import { useKolHistory } from '@/components/kolHistory/useKolHistory'

const props = defineProps({ selectedAccountId: String, cards: Array, avatarUrls: Object, fetching: Boolean })
const balance = ref(null)
const selectionKey = 'trade_twitter_past_publisher'
const selected = ref('')
const kol = useKolHistory()
try {
  selected.value = localStorage.getItem(selectionKey) || ''
} catch {
  // Storage can be unavailable in restricted browser contexts.
}
watch(selected, (cardId) => {
  try {
    localStorage.setItem(selectionKey, cardId)
  } catch {
    // The current selection still works in this session.
  }
})
const publishers = computed(() => props.cards.filter(card => card.twitter_user_id && card.twitter_username))
watch([() => kol?.target.value, publishers], ([target, cards]) => {
  if (target?.platform !== 'twitter' || target.tab !== 'past') return
  if (!cards.some(card => card.twitter_card_id === target.card_id)) return kol.missingTarget(target)
  selected.value = target.card_id
}, { immediate: true })
const publisher = computed(() => publishers.value.find(card => card.twitter_card_id === selected.value))
defineExpose({ publisher, balance })
</script>

<template>
  <div v-order-entry-title class="twitter-monitor-capture__toolbar">
    <TwitterAccountBalance ref="balance" :selected-account-id="selectedAccountId" />
    <div class="twitter-monitor-capture__controls">
      <div class="twitter-monitor-capture__label-cell">
        <span class="twitter-monitor-capture__field-label">{{ $t('ui.app.text.twitter_monitor_rule_publisher') }}</span>
        <InfoIcon align="right" width="520px">
          <div class="tt-desc past-publisher-info">
            <span v-for="(part, i) in segments($t(pastKey + 'publisher_hint'))" :key="i"
              :class="{ 'twitter-monitor-tooltip-token': part.type === 'token' }">{{ part.text }}</span>
          </div>
        </InfoIcon>
      </div>
      <TwitterPublisherSelect v-model="selected" :cards="publishers" :avatar-urls="avatarUrls"
        :disabled="fetching" compact />
    </div>
  </div>
</template>

<style scoped src="./twitter-monitor-tooltip-tokens.css"></style>
<style scoped>
.twitter-monitor-capture__controls { grid-template-columns: max-content minmax(0, 1fr); }
.past-publisher-info { white-space: pre-wrap; line-height: 1.65; }
</style>
