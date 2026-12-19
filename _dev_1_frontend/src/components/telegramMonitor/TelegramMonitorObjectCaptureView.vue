<script setup>
import { computed, ref, watch } from 'vue'
import {
  fetchTelegramMonitorCaptureDialogs,
  fetchTelegramMonitorCaptureParticipants,
} from '@/components/telegramMonitor/telegramMonitorCaptureService'

const props = defineProps({
  selectedAccountId: { type: String, default: '' },
  cards: { type: Object, default: () => ({ groups: [], channels: [], privateChats: [], bots: [] }) },
})

const emit = defineEmits(['create-card', 'focus-card'])

const TELEGRAM_MONITOR_HIDE_PSEUDO_USERS_STORAGE_KEY = 'trade_telegram_monitor_hide_pseudo_users'
const TELEGRAM_MONITOR_CAPTURE_TYPES = Object.freeze(['groups', 'channels', 'privateChats'])
const TELEGRAM_MONITOR_BOT_MARKER = '🤖'

const readStoredHidePseudoUsers = () => {
  try {
    return localStorage.getItem(TELEGRAM_MONITOR_HIDE_PSEUDO_USERS_STORAGE_KEY) !== '0'
  } catch {
    return true
  }
}

const activeCaptureType = ref('groups')
const captureLoading = ref(false)
const hidePseudoUsers = ref(readStoredHidePseudoUsers())
const captureRows = ref({
  groups: [],
  channels: [],
  privateChats: [],
  bots: [],
})
const openedPeer = ref(null)
const openedParticipants = ref([])
const openedParticipantsUnavailable = ref(false)

const isInsidePeer = computed(() => Boolean(openedPeer.value))
const showHidePseudoUsersToggle = computed(() => isInsidePeer.value || activeCaptureType.value === 'privateChats')

const isPseudoUserRow = (row) => {
  const name = getRowName(row)
  const userId = String(row?.user_id ?? '').trim()
  return Boolean(name && userId && name === userId)
}

const isBotRow = (row) => Boolean(row?.bot)

const activeRows = computed(() => {
  const rows = isInsidePeer.value ? openedParticipants.value : captureRows.value[activeCaptureType.value] || []
  if (!showHidePseudoUsersToggle.value || !hidePseudoUsers.value) return rows
  return rows.filter((row) => !isPseudoUserRow(row))
})

const activeOfficialIdField = computed(() => {
  if (isInsidePeer.value || activeCaptureType.value === 'privateChats') return 'user_id'
  if (activeCaptureType.value === 'channels') return 'channel_id'
  return 'chat_id'
})

const normalizeCardType = (cardType) => {
  const normalized = String(cardType || '').trim().toLowerCase()
  if (normalized === 'group' || normalized === 'groups') return 'group'
  if (normalized === 'channel' || normalized === 'channels') return 'channel'
  return 'private_chat'
}

const flattenCards = (cardsSnapshot) => [
  ...(Array.isArray(cardsSnapshot?.groups) ? cardsSnapshot.groups : []),
  ...(Array.isArray(cardsSnapshot?.channels) ? cardsSnapshot.channels : []),
  ...(Array.isArray(cardsSnapshot?.privateChats) ? cardsSnapshot.privateChats : []),
  ...(Array.isArray(cardsSnapshot?.private_chats) ? cardsSnapshot.private_chats : []),
  ...(Array.isArray(cardsSnapshot?.bots) ? cardsSnapshot.bots : []),
]

const buildCardOfficialKey = (cardType, officialId) => {
  const normalizedType = normalizeCardType(cardType)
  const normalizedOfficialId = String(officialId ?? '').trim()
  return normalizedOfficialId ? `${normalizedType}:${normalizedOfficialId}` : ''
}

const getCardOfficialId = (card) => {
  const cardType = normalizeCardType(card?.telegram_card_type)
  if (cardType === 'group') {
    return card?.telegram_official_id ?? card?.telegram_chat_id ?? ''
  }
  if (cardType === 'channel') {
    return card?.telegram_official_id ?? card?.telegram_channel_id ?? ''
  }
  return card?.telegram_official_id ?? card?.telegram_user_id ?? ''
}

const existingCardByOfficialKey = computed(() => {
  const nextMap = new Map()
  flattenCards(props.cards).forEach((card) => {
    const key = buildCardOfficialKey(card?.telegram_card_type, getCardOfficialId(card))
    if (key && !nextMap.has(key)) nextMap.set(key, card)
  })
  return nextMap
})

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

const getRowName = (row) => String(row?.name || '').trim()
const getRowPeerId = (row) => row?.telegram_peer_id ?? row?.peer_id ?? row?.chat_id ?? row?.user_id ?? ''
const getRowOfficialId = (row) => {
  if (isInsidePeer.value || activeCaptureType.value === 'privateChats') return row?.user_id ?? ''
  if (activeCaptureType.value === 'channels') return row?.channel_id ?? ''
  return row?.chat_id ?? ''
}

const getRowCardType = () => {
  if (!isInsidePeer.value && activeCaptureType.value === 'groups') return 'group'
  if (!isInsidePeer.value && activeCaptureType.value === 'channels') return 'channel'
  return 'private_chat'
}

const getCardSectionId = (card) => {
  const cardType = normalizeCardType(card?.telegram_card_type)
  if (cardType === 'group') return 'groups'
  if (cardType === 'channel') return 'channels'
  return 'privateChats'
}

const getExistingCardForRow = (row) =>
  existingCardByOfficialKey.value.get(buildCardOfficialKey(getRowCardType(), getRowOfficialId(row))) || null

const rowHasExistingCard = (row) =>
  Boolean(getExistingCardForRow(row))

const refreshDialogs = async () => {
  if (!props.selectedAccountId) return
  captureLoading.value = true
  try {
    const snapshot = await fetchTelegramMonitorCaptureDialogs(props.selectedAccountId)
    captureRows.value = snapshot
  } finally {
    captureLoading.value = false
  }
}

const openPeer = async (row) => {
  const peerId = getRowPeerId(row)
  if (!props.selectedAccountId || !peerId) return
  openedPeer.value = row
  await refreshParticipants()
}

const refreshParticipants = async () => {
  if (!props.selectedAccountId || !openedPeer.value) return
  captureLoading.value = true
  try {
    const result = await fetchTelegramMonitorCaptureParticipants({
      telegramAccountId: props.selectedAccountId,
      peerId: getRowPeerId(openedPeer.value),
    })
    openedParticipants.value = result.items
    openedParticipantsUnavailable.value = result.unavailable
  } finally {
    captureLoading.value = false
  }
}

const refreshCurrent = async () => {
  if (isInsidePeer.value) {
    await refreshParticipants()
    return
  }
  await refreshDialogs()
}

const returnToDialogList = () => {
  openedPeer.value = null
  openedParticipants.value = []
  openedParticipantsUnavailable.value = false
}

const selectCaptureType = (type) => {
  if (!TELEGRAM_MONITOR_CAPTURE_TYPES.includes(type)) return
  activeCaptureType.value = type
}

const toggleHidePseudoUsers = (event) => {
  hidePseudoUsers.value = Boolean(event?.target?.checked)
  try {
    localStorage.setItem(
      TELEGRAM_MONITOR_HIDE_PSEUDO_USERS_STORAGE_KEY,
      hidePseudoUsers.value ? '1' : '0',
    )
  } catch {
    // ignore localStorage persistence failures
  }
}

const requestCreateCard = (row) => {
  const existingCard = getExistingCardForRow(row)
  if (existingCard) {
    emit('focus-card', {
      telegramCardId: String(existingCard.telegram_card_id || '').trim(),
      sectionId: getCardSectionId(existingCard),
    })
    return
  }
  const cardType = getRowCardType()
  emit('create-card', {
    cardType,
    source: row,
  })
}

watch(
  () => props.selectedAccountId,
  () => {
    returnToDialogList()
    refreshDialogs()
  },
  { immediate: true },
)

defineExpose({ refreshCurrent })
</script>

<template>
  <section class="telegram-monitor-capture">
    <div class="telegram-monitor-capture__toolbar">
      <div class="telegram-monitor-capture__left-actions">
        <button
          v-if="isInsidePeer"
          type="button"
          class="account-radio-label telegram-monitor-capture__pill"
          @click="returnToDialogList"
        >
          <svg
            class="telegram-monitor-capture__back-icon"
            viewBox="0 0 18 18"
            aria-hidden="true"
          >
            <path d="M10.7 4.4 6.1 9l4.6 4.6"></path>
            <path d="M6.5 9h7.7"></path>
          </svg>
          <span>{{ $t('ui.app.text.telegram_monitor_capture_back_button') }}</span>
        </button>
        <template v-else>
          <button
            type="button"
            class="account-radio-label telegram-monitor-capture__pill"
            :class="{ 'is-active': activeCaptureType === 'groups' }"
            @click="selectCaptureType('groups')"
          >
            {{ $t('ui.app.text.telegram_monitor_capture_groups') }}
          </button>
          <button
            type="button"
            class="account-radio-label telegram-monitor-capture__pill"
            :class="{ 'is-active': activeCaptureType === 'channels' }"
            @click="selectCaptureType('channels')"
          >
            {{ $t('ui.app.text.telegram_monitor_capture_channels') }}
          </button>
          <button
            type="button"
            class="account-radio-label telegram-monitor-capture__pill"
            :class="{ 'is-active': activeCaptureType === 'privateChats' }"
            @click="selectCaptureType('privateChats')"
          >
            {{ $t('ui.app.text.telegram_monitor_capture_private_chats') }}
          </button>
        </template>
      </div>
      <div class="telegram-monitor-capture__right-actions">
        <label
          v-if="showHidePseudoUsersToggle"
          class="telegram-monitor-capture__user-filter-toggle"
        >
          <input
            type="checkbox"
            :checked="hidePseudoUsers"
            @change="toggleHidePseudoUsers"
          />
          <span>{{ $t('ui.app.text.telegram_monitor_capture_hide_pseudo_users') }}</span>
        </label>
        <button
          type="button"
          class="account-radio-label telegram-monitor-capture__refresh"
          :disabled="captureLoading || !selectedAccountId"
          @click="refreshCurrent"
        >
          {{ $t('ui.app.text.telegram_monitor_capture_refresh_button') }}
        </button>
      </div>
    </div>

    <div class="telegram-monitor-capture__frame">
      <div class="telegram-monitor-capture__table">
        <div
          class="telegram-monitor-capture__head"
          :class="{ 'has-enter': !isInsidePeer && activeCaptureType === 'groups' }"
        >
          <span>{{ $t('ui.app.text.telegram_monitor_table_name') }}</span>
          <span>{{ activeOfficialIdField }}</span>
          <span>{{ $t('ui.app.text.telegram_monitor_table_card') }}</span>
          <span v-if="!isInsidePeer && activeCaptureType === 'groups'">
            {{ $t('ui.app.text.telegram_monitor_table_enter') }}
          </span>
        </div>
        <div
          v-for="row in activeRows"
          :key="`${activeOfficialIdField}-${getRowOfficialId(row)}-${getRowPeerId(row)}`"
          class="telegram-monitor-capture__row"
          :class="{ 'has-enter': !isInsidePeer && activeCaptureType === 'groups' }"
        >
          <button
            type="button"
            class="telegram-monitor-capture__copy-cell telegram-monitor-capture__copy-cell--name"
            @click="copyText(getRowName(row))"
          >
            <span
              v-if="isBotRow(row)"
              class="telegram-monitor-capture__bot-marker"
              aria-hidden="true"
            >
              {{ TELEGRAM_MONITOR_BOT_MARKER }}
            </span>
            <span class="telegram-monitor-capture__name-text">{{ getRowName(row) }}</span>
          </button>
          <button
            type="button"
            class="telegram-monitor-capture__copy-cell"
            @click="copyText(getRowOfficialId(row))"
          >
            {{ getRowOfficialId(row) }}
          </button>
          <span class="telegram-monitor-capture__icon-cell">
            <button
              type="button"
              class="telegram-monitor-capture__icon-btn telegram-monitor-capture__icon-btn--card"
              :class="{ 'is-existing-card': rowHasExistingCard(row) }"
              :aria-label="$t('ui.app.text.telegram_monitor_table_card')"
              @click="requestCreateCard(row)"
            >
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <path d="M20 20h-16c-1.654 0-3-1.346-3-3v-10c0-1.654 1.346-3 3-3h16c1.654 0 3 1.346 3 3v10c0 1.654-1.346 3-3 3zm-16-14c-.551 0-1 .449-1 1v10c0 .551.449 1 1 1h16c.551 0 1-.449 1-1v-10c0-.551-.449-1-1-1h-16zM10 15h-4c-.553 0-1-.448-1-1s.447-1 1-1h4c.553 0 1 .448 1 1s-.447 1-1 1zM10 11h-4c-.553 0-1-.448-1-1s.447-1 1-1h4c.553 0 1 .448 1 1s-.447 1-1 1z" />
                <circle cx="16" cy="10.5" r="2" />
                <path d="M16 13.356c-1.562 0-2.5.715-2.5 1.429 0 .357.938.715 2.5.715 1.466 0 2.5-.357 2.5-.715 0-.714-.98-1.429-2.5-1.429z" />
              </svg>
            </button>
          </span>
          <span
            v-if="!isInsidePeer && activeCaptureType === 'groups'"
            class="telegram-monitor-capture__icon-cell"
          >
            <button
              type="button"
              class="telegram-monitor-capture__icon-btn telegram-monitor-capture__icon-btn--enter"
              :aria-label="$t('ui.app.text.telegram_monitor_table_enter')"
              @click="openPeer(row)"
            >
              <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                <path
                  d="M6 8V5C6 4.44772 6.44772 4 7 4H17C17.5523 4 18 4.44772 18 5V19C18 19.5523 17.5523 20 17 20H7C6.44772 20 6 19.5523 6 19V16M6 12H13M13 12L10.5 9.77778M13 12L10.5 14.2222"
                  stroke="currentColor"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                />
              </svg>
            </button>
          </span>
        </div>
        <div
          v-if="!activeRows.length"
          class="telegram-monitor-capture__empty"
        >
          {{
            captureLoading
              ? $t('ui.app.text.telegram_monitor_capture_loading')
              : openedParticipantsUnavailable
              ? $t('ui.app.text.telegram_monitor_capture_unavailable')
              : $t('ui.app.text.telegram_monitor_capture_empty')
          }}
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.telegram-monitor-capture {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 0;
}

.telegram-monitor-capture__toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.telegram-monitor-capture__left-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px;
}

.telegram-monitor-capture__right-actions {
  display: inline-flex;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  flex: 0 0 auto;
}

.telegram-monitor-capture__user-filter-toggle {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex: 0 0 auto;
  transform: translateY(2px);
  color: var(--text-secondary);
  font-size: 12px;
  line-height: 1;
  min-height: 24px;
  white-space: nowrap;
  cursor: pointer;
}

.telegram-monitor-capture__user-filter-toggle span {
  display: inline-flex;
  align-items: center;
  min-height: 24px;
}

.telegram-monitor-capture__user-filter-toggle input {
  flex: 0 0 auto;
  width: 13px;
  height: 13px;
  margin: 0;
  accent-color: var(--accent-gold);
}

.telegram-monitor-capture__pill,
.telegram-monitor-capture__refresh {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  margin: 0;
  font-family: inherit;
  font-weight: 600;
  letter-spacing: 0;
  line-height: normal;
  appearance: none;
  white-space: nowrap;
}

.telegram-monitor-capture__back-icon {
  width: 12px;
  height: 12px;
  display: block;
  margin-left: -4px;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.9;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.telegram-monitor-capture__pill:hover,
.telegram-monitor-capture__refresh:hover:not(:disabled),
.telegram-monitor-capture__pill.is-active {
  color: var(--accent-gold);
  border-color: var(--accent-gold);
  background: rgba(252, 213, 53, 0.1);
}

.telegram-monitor-capture__refresh:disabled {
  cursor: not-allowed;
  opacity: 0.58;
}

.telegram-monitor-capture__frame {
  display: flex;
  flex-direction: column;
  border: 1px solid var(--border-color);
  border-radius: 8px;
  padding: 10px;
  background: color-mix(in srgb, var(--bg-input) 36%, transparent);
}

.telegram-monitor-capture__table {
  display: flex;
  flex-direction: column;
  gap: 0;
}

.telegram-monitor-capture__head,
.telegram-monitor-capture__row {
  display: grid;
  grid-template-columns: minmax(0, 1.55fr) minmax(132px, 0.85fr) 60px;
  align-items: center;
  gap: 8px;
  min-height: 30px;
  border-bottom: 1px solid color-mix(in srgb, var(--border-color) 68%, transparent);
}

.telegram-monitor-capture__head.has-enter,
.telegram-monitor-capture__row.has-enter {
  grid-template-columns: minmax(0, 1.55fr) minmax(132px, 0.85fr) 60px 52px;
}

.telegram-monitor-capture__head {
  color: var(--text-tertiary);
  font-size: 12px;
  font-weight: 800;
}

.telegram-monitor-capture__head span {
  text-align: left;
}

.telegram-monitor-capture__head span:last-child,
.telegram-monitor-capture__head.has-enter span:nth-last-child(-n + 2),
.telegram-monitor-capture__icon-cell {
  text-align: center;
}

.telegram-monitor-capture__copy-cell {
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

.telegram-monitor-capture__copy-cell--name {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.telegram-monitor-capture__bot-marker {
  flex: 0 0 auto;
  font-size: 13px;
  line-height: 1;
}

.telegram-monitor-capture__name-text {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.telegram-monitor-capture__copy-cell:hover {
  color: var(--text-primary);
}

.telegram-monitor-capture__copy-cell:active,
.telegram-monitor-capture__icon-btn:active {
  transform: translateY(1px);
}

.telegram-monitor-capture__icon-cell {
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.telegram-monitor-capture__icon-btn {
  width: 24px;
  height: 24px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 2px;
  border: none;
  border-radius: 5px;
  background: transparent;
  color: var(--text-secondary);
  cursor: pointer;
}

.telegram-monitor-capture__icon-btn:hover {
  color: #3390ec;
  background: color-mix(in srgb, #3390ec 9%, transparent);
}

.telegram-monitor-capture__icon-btn.is-existing-card {
  color: var(--text-tertiary);
  cursor: pointer;
  opacity: 0.42;
}

.telegram-monitor-capture__icon-btn.is-existing-card:hover {
  color: var(--text-tertiary);
  background: transparent;
}

.telegram-monitor-capture__icon-btn svg {
  width: 18px;
  height: 18px;
  display: block;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.8;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.telegram-monitor-capture__icon-btn--card svg {
  fill: currentColor;
  stroke: none;
}

.telegram-monitor-capture__icon-btn--enter svg {
  fill: none;
  stroke: currentColor;
  stroke-width: 1.8;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.telegram-monitor-capture__empty {
  padding: 18px 0;
  color: var(--text-tertiary);
  font-size: 12px;
  text-align: center;
}

@media (max-width: 760px) {
  .telegram-monitor-capture__head,
  .telegram-monitor-capture__row {
    grid-template-columns: minmax(0, 1fr) minmax(96px, 0.7fr) 60px;
  }

  .telegram-monitor-capture__head.has-enter,
  .telegram-monitor-capture__row.has-enter {
    grid-template-columns: minmax(0, 1fr) minmax(96px, 0.7fr) 60px 48px;
  }
}
</style>
