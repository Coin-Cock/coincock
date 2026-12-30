<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { tGlobal } from '@/i18n'

const props = defineProps({
  modelValue: String,
  cards: { type: Array, required: true },
  avatarUrls: { type: Object, default: () => ({}) },
  compact: Boolean,
  disabled: Boolean,
})
const emit = defineEmits(['update:modelValue'])
const root = ref(null)
const open = ref(false)
const selectedActivityCard = computed(() => props.cards.find(card => card.twitter_card_id === props.modelValue))
const getActivityCardDisplayName = (card) =>
  String(card?.twitter_card_name || card?.twitter_display_name || '').trim()

const getActivityCardAvatarUrl = (card) =>
  String(props.avatarUrls[String(card?.twitter_card_id || '').trim()] || '').trim()

const activityCardSummaryText = computed(() =>
  selectedActivityCard.value
    ? getActivityCardDisplayName(selectedActivityCard.value)
    : tGlobal('ui.app.text.twitter_monitor_activity_publisher_placeholder'),
)

function selectActivityCard(id) {
  open.value = false
  emit('update:modelValue', id)
}
function clickOutside(event) {
  if (!root.value?.contains(event.target)) open.value = false
}
watch(() => props.disabled, () => { open.value = false })
onMounted(() => document.addEventListener('pointerdown', clickOutside))
onBeforeUnmount(() => document.removeEventListener('pointerdown', clickOutside))
</script>

<template>
  <div ref="root" class="twitter-monitor-task-config__activity-card-select" :class="{ compact }" @keydown.esc="open = false">
    <button
      type="button"
      class="twitter-monitor-task-config__activity-card-trigger"
      :title="activityCardSummaryText"
      :aria-expanded="open"
      :disabled="disabled"
      @click="open = !open"
    >
      <span v-if="selectedActivityCard" class="twitter-monitor-task-config__activity-card-avatar">
        <img
          v-if="getActivityCardAvatarUrl(selectedActivityCard)"
          :src="getActivityCardAvatarUrl(selectedActivityCard)"
          alt=""
        />
        <span v-else>{{ activityCardSummaryText.slice(0, 1) }}</span>
      </span>
      <span class="twitter-monitor-task-config__activity-card-label">{{ activityCardSummaryText }}</span>
      <svg class="arrow" viewBox="0 0 1024 1024" width="10" height="10" :class="{ open: open }">
        <path
          d="M831.68 340.688l-296 296a31.968 31.968 0 0 1-45.248 0l-296-296a32 32 0 0 1 45.248-45.248L513.04 564.752l273.408-273.408a32 32 0 0 1 45.248 45.248z"
          fill="currentColor"
        ></path>
      </svg>
    </button>
    <div v-if="open" class="twitter-monitor-task-config__activity-card-menu">
      <button
        v-for="card in cards"
        :key="card.twitter_card_id"
        type="button"
        class="twitter-monitor-task-config__activity-card-option"
        v-option-title="getActivityCardDisplayName(card)"
        :class="{ active: card.twitter_card_id === modelValue }"
        @click="selectActivityCard(card.twitter_card_id)"
      >
        <span class="twitter-monitor-task-config__activity-card-avatar">
          <img v-if="getActivityCardAvatarUrl(card)" :src="getActivityCardAvatarUrl(card)" alt="" />
          <span v-else>{{ getActivityCardDisplayName(card).slice(0, 1) }}</span>
        </span>
        <span class="twitter-monitor-task-config__activity-card-label">{{ getActivityCardDisplayName(card) }}</span>
      </button>
      <span v-if="!cards.length" class="twitter-monitor-task-config__activity-card-empty">
        {{ $t('ui.app.text.twitter_monitor_activity_no_cards') }}
      </span>
    </div>
  </div>
</template>

<style scoped>
.twitter-monitor-task-config__activity-card-select {
  position: relative;
}

.twitter-monitor-task-config__activity-card-trigger {
  display: flex;
  align-items: center;
  width: 100%;
  min-width: 0;
  height: 40px;
  gap: 8px;
  border: 1px solid var(--border-color);
  border-radius: 4px;
  padding: 0 12px !important;
  background: var(--bg-input) !important;
  color: var(--text-primary) !important;
  font-size: 13px !important;
  font-weight: 400 !important;
  text-align: left;
  cursor: pointer;
}

.twitter-monitor-task-config__activity-card-trigger:not(:disabled):hover,
.twitter-monitor-task-config__activity-card-trigger[aria-expanded='true'] {
  border-color: var(--text-tertiary);
}

.twitter-monitor-task-config__activity-card-avatar {
  display: inline-flex;
  flex: 0 0 22px;
  align-items: center;
  justify-content: center;
  width: 22px;
  height: 22px;
  overflow: hidden;
  border-radius: 50%;
  background: var(--bg-segment);
  color: var(--text-secondary);
  font-size: 10px;
  line-height: 1;
}

.twitter-monitor-task-config__activity-card-avatar img {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.twitter-monitor-task-config__activity-card-label {
  flex: 1 1 auto;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.twitter-monitor-task-config__activity-card-trigger .arrow {
  flex: 0 0 10px;
  width: 10px;
  height: 10px;
  margin-left: 8px;
  color: var(--text-secondary);
  transition: transform 0.2s;
}

.twitter-monitor-task-config__activity-card-trigger .arrow.open {
  transform: rotate(180deg);
}

.twitter-monitor-task-config__activity-card-menu {
  position: absolute;
  z-index: 30;
  top: calc(100% + 4px);
  right: 0;
  left: 0;
  display: flex;
  flex-direction: column;
  max-height: 220px;
  overflow-y: auto;
  border: 1px solid var(--border-color);
  border-radius: 4px;
  background: var(--bg-card);
  box-shadow: 0 4px 12px color-mix(in srgb, #000 30%, transparent);
  scrollbar-width: thin;
  scrollbar-color: var(--text-tertiary) transparent;
}

.twitter-monitor-task-config__activity-card-option {
  display: flex;
  align-items: center;
  width: 100%;
  min-width: 0;
  min-height: 34px !important;
  gap: 8px;
  padding: 0 12px !important;
  border: none !important;
  border-radius: 0 !important;
  background: transparent !important;
  color: var(--text-primary) !important;
  font-size: 13px !important;
  font-weight: 400 !important;
  text-align: left;
}

.twitter-monitor-task-config__activity-card-option:hover {
  background: var(--bg-segment) !important;
}

.twitter-monitor-task-config__activity-card-option.active {
  color: var(--accent-gold) !important;
  font-weight: 600 !important;
}

.twitter-monitor-task-config__activity-card-empty {
  display: block;
  padding: 10px 12px;
  color: var(--text-tertiary);
  font-size: 12px;
  line-height: 1.5;
}

.compact .twitter-monitor-task-config__activity-card-trigger {
  height: 24px;
  min-height: 24px;
  padding: 0 8px !important;
  font-size: 12px !important;
  border: 1px solid var(--border-color);
  border-radius: 6px;
}
.compact .twitter-monitor-task-config__activity-card-avatar {
  width: 18px;
  height: 18px;
  flex-basis: 18px;
}
.compact .twitter-monitor-task-config__activity-card-option {
  min-height: 28px !important;
  font-size: 12px !important;
}
</style>
