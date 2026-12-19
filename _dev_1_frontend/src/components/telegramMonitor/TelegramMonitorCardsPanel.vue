<script setup>
import { computed, nextTick, onBeforeUnmount, ref } from 'vue'
import { tGlobal } from '@/i18n'

const props = defineProps({
  cards: {
    type: Object,
    default: () => ({ groups: [], channels: [], privateChats: [], bots: [] }),
  },
  avatarUrls: {
    type: Object,
    default: () => ({}),
  },
  avatarBusyCardIds: {
    type: Array,
    default: () => [],
  },
  inUseCardIds: {
    type: Array,
    default: () => [],
  },
})

const emit = defineEmits(['rename-card', 'delete-card', 'download-avatar', 'upload-avatar', 'delete-avatar'])

const TELEGRAM_MONITOR_BOT_MARKER = '🤖'
const TELEGRAM_MONITOR_CARD_JUMP_HIGHLIGHT_MS = 3000

const expandedSections = ref({
  groups: true,
  channels: true,
  privateChats: true,
})
const editingCardId = ref('')
const editingNickname = ref('')
const highlightCardId = ref('')
const avatarFileInputRef = ref(null)
const avatarUploadCardId = ref('')
let highlightCardTimer = 0

const mergeCards = (...cardGroups) => {
  const seen = new Set()
  return cardGroups.flatMap((items) => (Array.isArray(items) ? items : [])).filter((card) => {
    const cardId = getCardId(card)
    if (!cardId || seen.has(cardId)) return false
    seen.add(cardId)
    return true
  })
}

const cardSections = computed(() => [
  {
    id: 'groups',
    titleKey: 'ui.app.text.telegram_monitor_cards_group_title',
    cards: Array.isArray(props.cards.groups) ? props.cards.groups : [],
  },
  {
    id: 'channels',
    titleKey: 'ui.app.text.telegram_monitor_cards_channel_title',
    cards: Array.isArray(props.cards.channels) ? props.cards.channels : [],
  },
  {
    id: 'privateChats',
    titleKey: 'ui.app.text.telegram_monitor_cards_private_chat_title',
    cards: mergeCards(props.cards.privateChats, props.cards.bots),
  },
])

const copyText = async (value) => {
  const text = String(value ?? '').trim()
  if (!text) return
  if (navigator.clipboard?.writeText) {
    await navigator.clipboard.writeText(text)
    return
  }
  const textarea = document.createElement('textarea')
  textarea.value = text
  textarea.setAttribute('readonly', '')
  textarea.style.position = 'fixed'
  textarea.style.left = '-9999px'
  textarea.style.top = '-9999px'
  document.body.appendChild(textarea)
  textarea.select()
  document.execCommand('copy')
  textarea.remove()
}

const getCardId = (card) => String(card?.telegram_card_id || '').trim()
const getNickname = (card) => String(card?.telegram_card_nickname || '').trim()
const getObjectName = (card) => String(card?.telegram_object_name || '').trim()
const getOfficialIdField = (card) => String(card?.telegram_official_id_field || '').trim()
const getOfficialId = (card) => String(card?.telegram_official_id || '').trim()
const getAvatarUrl = (card) => String(props.avatarUrls[getCardId(card)] || '').trim()
const hasAvatar = (card) => Boolean(card?.telegram_avatar_available || getAvatarUrl(card))
const getTopics = (card) => (Array.isArray(card?.telegram_topics) ? card.telegram_topics : [])
const isAvatarBusy = (card) => props.avatarBusyCardIds.includes(getCardId(card))
const isBotCard = (card) =>
  Boolean(card?.telegram_is_bot) || String(card?.telegram_card_type || '').trim().toLowerCase() === 'bot'
const isOptimisticCard = (card) => Boolean(card?._is_frontend_optimistic_card)
const inUseCardIdSet = computed(() => new Set(
  props.inUseCardIds.map((item) => String(item || '').trim()).filter(Boolean),
))
const isCardInUse = (card) => inUseCardIdSet.value.has(getCardId(card))

const toggleSection = (sectionId) => {
  expandedSections.value = {
    ...expandedSections.value,
    [sectionId]: !expandedSections.value[sectionId],
  }
}

const startEdit = (card) => {
  editingCardId.value = getCardId(card)
  editingNickname.value = getNickname(card)
}

const cancelEdit = () => {
  editingCardId.value = ''
  editingNickname.value = ''
}

const confirmEdit = (card) => {
  const nickname = String(editingNickname.value || '').trim()
  if (!nickname) return
  emit('rename-card', { telegramCardId: getCardId(card), nickname })
  cancelEdit()
}

const requestDelete = (card) => {
  if (isCardInUse(card)) {
    window.alert(tGlobal('ui.app.text.telegram_monitor_card_delete_in_use'))
    return
  }
  if (!window.confirm(tGlobal('ui.app.text.telegram_monitor_card_delete_confirm'))) return
  emit('delete-card', getCardId(card))
}

const requestAvatarAction = (card) => {
  if (isAvatarBusy(card)) return
  const telegramCardId = getCardId(card)
  if (!telegramCardId) return
  if (hasAvatar(card)) {
    if (window.confirm(tGlobal('ui.app.text.telegram_monitor_card_avatar_delete_confirm'))) {
      emit('delete-avatar', telegramCardId)
    }
    return
  }
  if (window.confirm(tGlobal('ui.app.text.telegram_monitor_card_avatar_download_confirm'))) {
    emit('download-avatar', telegramCardId)
    return
  }
  avatarUploadCardId.value = telegramCardId
  avatarFileInputRef.value?.click()
}

const handleAvatarFileChange = (event) => {
  const file = event?.target?.files?.[0]
  const telegramCardId = avatarUploadCardId.value
  avatarUploadCardId.value = ''
  if (event?.target) event.target.value = ''
  if (!telegramCardId || !file) return
  emit('upload-avatar', { telegramCardId, file })
}

const clearHighlightCardTimer = () => {
  if (!highlightCardTimer) return
  window.clearTimeout(highlightCardTimer)
  highlightCardTimer = 0
}

const focusCard = async (telegramCardId, sectionId = '', highlight = false) => {
  const normalizedCardId = String(telegramCardId || '').trim()
  const normalizedSectionId = String(sectionId || '').trim()
  if (normalizedSectionId) {
    expandedSections.value = {
      ...expandedSections.value,
      [normalizedSectionId]: true,
    }
  }
  await nextTick()
  const targetElement = Array.from(document.querySelectorAll('[data-telegram-monitor-card-id]'))
    .find((element) => element?.dataset?.telegramMonitorCardId === normalizedCardId)
  if (targetElement instanceof HTMLElement) {
    targetElement.scrollIntoView({ behavior: 'auto', block: 'center', inline: 'nearest' })
  }
  if (highlight && normalizedCardId) {
    highlightCardId.value = normalizedCardId
    clearHighlightCardTimer()
    highlightCardTimer = window.setTimeout(() => {
      highlightCardId.value = ''
      highlightCardTimer = 0
    }, TELEGRAM_MONITOR_CARD_JUMP_HIGHLIGHT_MS)
  }
}

onBeforeUnmount(clearHighlightCardTimer)

defineExpose({ focusCard })
</script>

<template>
  <div class="telegram-monitor-cards">
    <input
      ref="avatarFileInputRef"
      class="telegram-monitor-cards__avatar-input"
      type="file"
      accept="image/png,image/jpeg,image/webp,image/gif"
      @change="handleAvatarFileChange"
    />
    <section
      v-for="section in cardSections"
      :key="section.id"
      class="telegram-monitor-cards__section"
    >
      <button
        type="button"
        class="telegram-monitor-cards__section-heading"
        @click="toggleSection(section.id)"
      >
        <span
          class="telegram-monitor-cards__section-toggle"
          :class="{ 'is-collapsed': !expandedSections[section.id] }"
          aria-hidden="true"
        >
          <svg viewBox="0 0 10 10">
            <path d="M2 3.5 5 6.5 8 3.5"></path>
          </svg>
        </span>
        <span>{{ $t(section.titleKey) }}</span>
      </button>

      <div
        v-if="expandedSections[section.id]"
        class="telegram-monitor-cards__grid"
      >
        <article
          v-for="card in section.cards"
          :key="getCardId(card)"
          class="telegram-monitor-card"
          :class="[`is-${section.id}`, { 'is-making': isOptimisticCard(card), 'is-jump-highlighted': highlightCardId === getCardId(card) }]"
          :data-telegram-monitor-card-id="getCardId(card)"
        >
          <template v-if="isOptimisticCard(card)">
            <div class="telegram-monitor-card__making">
              <div class="telegram-monitor-card__making-name">
                <span
                  v-if="isBotCard(card)"
                  class="telegram-monitor-card__bot-marker"
                  aria-hidden="true"
                >
                  {{ TELEGRAM_MONITOR_BOT_MARKER }}
                </span>
                <span>{{ getNickname(card) || getObjectName(card) }}</span>
              </div>
              <div class="telegram-monitor-card__making-status">
                {{ $t('ui.app.text.telegram_monitor_card_making_status') }}
              </div>
            </div>
          </template>
          <template v-else>
          <div class="telegram-monitor-card__identity-block">
            <button
              type="button"
              class="telegram-monitor-card__avatar-btn"
              :class="{ 'is-busy': isAvatarBusy(card) }"
              :disabled="isAvatarBusy(card)"
              :aria-label="$t('ui.app.text.telegram_monitor_card_avatar_button')"
              @click="requestAvatarAction(card)"
            >
              <img
                v-if="getAvatarUrl(card)"
                :src="getAvatarUrl(card)"
                alt=""
              />
              <svg v-else viewBox="0 0 24 24" aria-hidden="true">
                <path
                  fill-rule="evenodd"
                  clip-rule="evenodd"
                  d="M14.8814 4.5H9.11862L7.46862 7.03125H3.75L3 7.78125V18.75L3.75 19.5H20.25L21 18.75V7.78125L20.25 7.03125H16.5314L14.8814 4.5ZM8.28138 8.53125L9.93138 6H14.0686L15.7186 8.53125H19.5V18H4.5V8.53125H8.28138ZM9.75 12.75C9.75 11.5074 10.7574 10.5 12 10.5C13.2426 10.5 14.25 11.5074 14.25 12.75C14.25 13.9926 13.2426 15 12 15C10.7574 15 9.75 13.9926 9.75 12.75ZM12 9C9.92893 9 8.25 10.6789 8.25 12.75C8.25 14.8211 9.92893 16.5 12 16.5C14.0711 16.5 15.75 14.8211 15.75 12.75C15.75 10.6789 14.0711 9 12 9Z"
                />
              </svg>
            </button>
            <div class="telegram-monitor-card__row telegram-monitor-card__row--top">
              <div class="telegram-monitor-card__name-area">
                <template v-if="editingCardId === getCardId(card)">
                  <span
                    v-if="isBotCard(card)"
                    class="telegram-monitor-card__bot-marker"
                    aria-hidden="true"
                  >
                    {{ TELEGRAM_MONITOR_BOT_MARKER }}
                  </span>
                  <input
                    v-model="editingNickname"
                    class="telegram-monitor-card__name-input"
                    type="text"
                    autocomplete="off"
                    spellcheck="false"
                  />
                  <button
                    type="button"
                    class="telegram-monitor-card__edit-action telegram-monitor-card__edit-action--cancel"
                    :aria-label="$t('ui.app.text.telegram_monitor_card_cancel_button')"
                    @click="cancelEdit"
                  >
                    <svg viewBox="0 0 18 18" aria-hidden="true">
                      <path d="M4.6 4.6 13.4 13.4M13.4 4.6 4.6 13.4"></path>
                    </svg>
                  </button>
                  <button
                    type="button"
                    class="telegram-monitor-card__edit-action telegram-monitor-card__edit-action--confirm"
                    :aria-label="$t('ui.app.text.telegram_monitor_card_confirm_button')"
                    @click="confirmEdit(card)"
                  >
                    <svg viewBox="0 0 18 18" aria-hidden="true">
                      <path d="M3.2 9.3 7.2 13.2 14.8 4.9"></path>
                    </svg>
                  </button>
                </template>
                <template v-else>
                  <span
                    v-if="isBotCard(card)"
                    class="telegram-monitor-card__bot-marker"
                    aria-hidden="true"
                  >
                    {{ TELEGRAM_MONITOR_BOT_MARKER }}
                  </span>
                  <span class="telegram-monitor-card__nickname">{{ getNickname(card) }}</span>
                  <button
                    type="button"
                    class="telegram-monitor-card__edit-btn"
                    :aria-label="$t('ui.app.text.telegram_monitor_card_edit_button')"
                    @click="startEdit(card)"
                  >
                    <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                      <path
                        fill-rule="evenodd"
                        clip-rule="evenodd"
                        d="m3.99 16.854-1.314 3.504a.75.75 0 0 0 .966.965l3.503-1.314a3 3 0 0 0 1.068-.687L18.36 9.175s-.354-1.061-1.414-2.122c-1.06-1.06-2.122-1.414-2.122-1.414L4.677 15.786a3 3 0 0 0-.687 1.068zm12.249-12.63 1.383-1.383c.248-.248.579-.406.925-.348.487.08 1.232.322 1.934 1.025.703.703.945 1.447 1.025 1.934.058.346-.1.677-.348.925L19.774 7.76s-.353-1.06-1.414-2.12c-1.06-1.062-2.121-1.415-2.121-1.415z"
                        fill="currentColor"
                      />
                    </svg>
                  </button>
                </template>
              </div>
              <button
                type="button"
                class="account-radio-label telegram-monitor-card__mini-btn telegram-monitor-card__delete-btn"
                :class="{ 'is-in-use': isCardInUse(card) }"
                :aria-disabled="isCardInUse(card)"
                @click="requestDelete(card)"
              >
                {{ $t('ui.app.text.telegram_monitor_card_delete_button') }}
              </button>
            </div>
            <div class="telegram-monitor-card__row telegram-monitor-card__row--meta">
              <button
                type="button"
                class="telegram-monitor-card__copy-text"
                @click="copyText(getObjectName(card))"
              >
                {{ getObjectName(card) }}
              </button>
              <button
                type="button"
                class="telegram-monitor-card__copy-text is-right"
                @click="copyText(getOfficialId(card))"
              >
                {{ getOfficialIdField(card) }}: {{ getOfficialId(card) }}
              </button>
            </div>
          </div>

          <div
            v-if="section.id === 'groups'"
            class="telegram-monitor-card__topics"
          >
            <div class="telegram-monitor-card__topics-head">
              <span>{{ $t('ui.app.text.telegram_monitor_table_name') }}</span>
              <span>{{ $t('ui.app.text.telegram_monitor_table_topic_id') }}</span>
            </div>
            <div
              v-for="topic in getTopics(card)"
              :key="topic.topic_id"
              class="telegram-monitor-card__topic-row"
            >
              <button type="button" @click="copyText(topic.name)">{{ topic.name }}</button>
              <button type="button" @click="copyText(topic.topic_id)">{{ topic.topic_id }}</button>
            </div>
            <div
              v-if="getTopics(card).length === 0"
              class="telegram-monitor-card__empty-topic"
            >
              {{ $t('ui.app.text.telegram_monitor_card_topics_empty') }}
            </div>
          </div>
          </template>
        </article>
      </div>
    </section>
  </div>
</template>

<style scoped>
.telegram-monitor-cards {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-top: 12px;
}

.telegram-monitor-cards__avatar-input {
  display: none;
}

.telegram-monitor-cards__section {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.telegram-monitor-cards__section-heading {
  display: inline-flex;
  align-items: center;
  align-self: flex-start;
  gap: 6px;
  padding: 0;
  border: none;
  background: transparent;
  color: var(--text-primary);
  font-size: 13px;
  font-weight: 700;
  cursor: pointer;
}

.telegram-monitor-cards__section-toggle {
  width: 10px;
  height: 10px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  color: var(--text-secondary);
}

.telegram-monitor-cards__section-toggle svg {
  width: 8px;
  height: 8px;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.8;
  stroke-linecap: round;
  stroke-linejoin: round;
  transition: transform 0.16s ease;
}

.telegram-monitor-cards__section-toggle.is-collapsed svg {
  transform: rotate(-90deg);
}

.telegram-monitor-cards__grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
}

.telegram-monitor-card {
  display: flex;
  flex-direction: column;
  gap: 7px;
  min-width: 0;
  padding: 9px 10px;
  border: 1px solid var(--border-color);
  border-radius: 8px;
}

.telegram-monitor-card.is-groups {
  background: color-mix(in srgb, #3390ec 9%, var(--bg-card));
  border-color: color-mix(in srgb, #3390ec 24%, var(--border-color));
}

.telegram-monitor-card.is-channels {
  background: color-mix(in srgb, #1ca36d 9%, var(--bg-card));
  border-color: color-mix(in srgb, #1ca36d 24%, var(--border-color));
}

.telegram-monitor-card.is-privateChats {
  background: color-mix(in srgb, #8a63d2 9%, var(--bg-card));
  border-color: color-mix(in srgb, #8a63d2 24%, var(--border-color));
}

.telegram-monitor-card.is-making {
  min-height: 112px;
  justify-content: center;
  border-style: dashed;
}

.telegram-monitor-card.is-jump-highlighted {
  border-color: color-mix(in srgb, var(--accent-gold) 78%, var(--border-color));
  box-shadow:
    inset 0 0 0 1px color-mix(in srgb, var(--accent-gold) 88%, transparent),
    0 0 0 1px color-mix(in srgb, var(--accent-gold) 34%, transparent),
    0 0 18px color-mix(in srgb, var(--accent-gold) 20%, transparent);
}

.telegram-monitor-card__making {
  display: flex;
  min-width: 0;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 10px;
  padding: 16px 8px;
  text-align: center;
}

.telegram-monitor-card__making-name {
  display: inline-flex;
  max-width: 100%;
  align-items: center;
  gap: 5px;
  color: var(--text-primary);
  font-size: 12px;
  font-weight: 800;
}

.telegram-monitor-card__making-name span:last-child {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.telegram-monitor-card__making-status {
  color: #74b9ff;
  font-size: 24px;
  font-weight: 900;
  line-height: 1.1;
}

[data-theme='light'] .telegram-monitor-card__making-status {
  color: #0b70c9;
}

.telegram-monitor-card__row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  min-width: 0;
}

.telegram-monitor-card__row--top {
  min-height: 22px;
}

.telegram-monitor-card__row--meta {
  min-height: 16px;
}

.telegram-monitor-card__identity-block {
  display: grid;
  grid-template-columns: 38px minmax(0, 1fr);
  grid-template-rows: minmax(20px, auto) minmax(16px, auto);
  column-gap: 8px;
  row-gap: 2px;
  align-items: center;
  min-width: 0;
}

.telegram-monitor-card__name-area {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  min-width: 0;
}

.telegram-monitor-card__nickname {
  min-width: 0;
  overflow: hidden;
  color: var(--text-primary);
  font-size: 11px;
  font-weight: 800;
  line-height: 16px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.telegram-monitor-card__bot-marker {
  flex: 0 0 auto;
  color: var(--text-primary);
  font-size: 13px;
  line-height: 1;
}

.telegram-monitor-card__edit-btn {
  width: 16px;
  height: 16px;
  padding: 0;
  border: none;
  background: transparent;
  color: var(--text-secondary);
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  transition: color 0.2s ease;
}

.telegram-monitor-card__edit-btn:hover {
  color: var(--accent-gold);
}

.telegram-monitor-card__edit-btn svg {
  width: 12px;
  height: 12px;
  display: block;
}

.telegram-monitor-card__name-input {
  width: min(180px, 38vw);
  height: 22px;
  min-width: 0;
  border: 1px solid var(--border-color);
  border-radius: 5px;
  background: var(--bg-input);
  color: var(--text-primary);
  font-size: 13px;
  line-height: 20px;
  padding: 0 6px;
}

.telegram-monitor-card__mini-btn {
  margin: 0;
  font-family: inherit;
  font-weight: 600;
  letter-spacing: 0;
  line-height: normal;
  appearance: none;
  white-space: nowrap;
}

.telegram-monitor-card__mini-btn:hover {
  color: var(--text-primary);
  border-color: var(--text-primary);
}

.telegram-monitor-card__delete-btn {
  flex: 0 0 auto;
  padding-right: 6px;
  padding-left: 6px;
}

.telegram-monitor-card__delete-btn:hover {
  color: var(--accent-red);
  border-color: var(--accent-red);
  background: color-mix(in srgb, var(--accent-red) 10%, var(--bg-card));
}

.telegram-monitor-card__delete-btn.is-in-use,
.telegram-monitor-card__delete-btn.is-in-use:hover {
  color: color-mix(in srgb, var(--text-tertiary) 70%, transparent);
  border-color: color-mix(in srgb, var(--border-color) 55%, transparent);
  background: color-mix(in srgb, var(--bg-card) 82%, transparent);
  opacity: 0.58;
  cursor: not-allowed;
}

.telegram-monitor-card__edit-action {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  padding: 0;
  border: none;
  background: transparent;
  color: var(--text-secondary);
  cursor: pointer;
}

.telegram-monitor-card__edit-action svg {
  width: 20px;
  height: 20px;
}

.telegram-monitor-card__edit-action path {
  fill: none;
  stroke: currentColor;
  stroke-width: 2.8;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.telegram-monitor-card__edit-action--confirm {
  color: var(--accent-green);
}

.telegram-monitor-card__edit-action--cancel {
  color: var(--accent-red);
}

.telegram-monitor-card__avatar-btn {
  grid-row: 1 / span 2;
  width: 38px;
  height: 38px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0;
  border: 1px solid color-mix(in srgb, var(--border-color) 74%, transparent);
  border-radius: 50%;
  background: color-mix(in srgb, var(--bg-input) 72%, transparent);
  color: var(--text-tertiary);
  cursor: pointer;
  overflow: hidden;
}

.telegram-monitor-card__avatar-btn:hover:not(:disabled) {
  color: var(--accent-gold);
  border-color: color-mix(in srgb, var(--accent-gold) 54%, var(--border-color));
}

.telegram-monitor-card__avatar-btn:disabled {
  cursor: not-allowed;
  opacity: 0.62;
}

.telegram-monitor-card__avatar-btn img {
  width: 100%;
  height: 100%;
  display: block;
  object-fit: cover;
}

.telegram-monitor-card__avatar-btn svg {
  width: 18px;
  height: 18px;
  display: block;
  fill: currentColor;
}

.telegram-monitor-card__copy-text {
  min-width: 0;
  padding: 0;
  border: none;
  background: transparent;
  color: var(--text-secondary);
  font-size: 9px;
  line-height: 1.25;
  text-align: left;
  cursor: pointer;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.telegram-monitor-card__copy-text.is-right {
  text-align: right;
}

.telegram-monitor-card__copy-text:active,
.telegram-monitor-card__topic-row button:active {
  transform: translateY(1px);
}

.telegram-monitor-card__topics {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin-top: 2px;
  padding: 7px;
  border: 1px solid color-mix(in srgb, var(--border-color) 72%, transparent);
  border-radius: 6px;
  background: color-mix(in srgb, var(--bg-input) 45%, transparent);
}

.telegram-monitor-card__topics-head,
.telegram-monitor-card__topic-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(86px, 0.45fr);
  gap: 8px;
  align-items: center;
}

.telegram-monitor-card__topics-head {
  color: var(--text-tertiary);
  font-size: 11px;
  font-weight: 700;
}

.telegram-monitor-card__topics-head span:nth-child(2),
.telegram-monitor-card__topic-row button:nth-child(2) {
  text-align: right;
}

.telegram-monitor-card__topic-row button {
  min-width: 0;
  padding: 0;
  border: none;
  background: transparent;
  color: var(--text-secondary);
  font-size: 12px;
  text-align: left;
  cursor: pointer;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.telegram-monitor-card__empty-topic {
  color: var(--text-tertiary);
  font-size: 12px;
  line-height: 1.4;
}

@media (max-width: 900px) {
  .telegram-monitor-cards__grid {
    grid-template-columns: 1fr;
  }
}
</style>
