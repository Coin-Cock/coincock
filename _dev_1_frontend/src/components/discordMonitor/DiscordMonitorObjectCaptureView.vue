<script setup>
import { useKolTarget } from '@/components/kolHistory/useKolHistory'
import { computed, ref, watch } from 'vue'
import { tGlobal } from '@/i18n'
import {
  fetchDiscordMonitorCaptureChannels,
  fetchDiscordMonitorCaptureGuilds,
  fetchDiscordMonitorCaptureMembers,
} from '@/components/discordMonitor/discordMonitorTaskService'

const props = defineProps({
  selectedAccountId: { type: String, default: '' },
  cards: { type: Object, default: () => ({ guilds: [], channels: [], threads: [], members: [] }) },
  inUseCardIds: { type: Array, default: () => [] },
  cardsOnly: Boolean,
})

const emit = defineEmits(['create-card', 'rename-card', 'delete-card'])

const captureType = ref('guilds')
const guilds = ref([])
const channels = ref([])
const members = ref([])
const selectedGuildId = ref('')
const captureLoading = ref(false)
const membersUnavailable = ref(false)
let captureRequestSeq = 0

const captureTypeOptions = Object.freeze([
  { id: 'guilds', labelKey: 'ui.app.text.discord_monitor_capture_type_guild' },
  { id: 'channels', labelKey: 'ui.app.text.discord_monitor_capture_type_channel' },
  { id: 'members', labelKey: 'ui.app.text.discord_monitor_capture_type_member' },
])

const flattenedCards = computed(() => [
  ...(Array.isArray(props.cards?.guilds) ? props.cards.guilds : []),
  ...(Array.isArray(props.cards?.channels) ? props.cards.channels : []),
  ...(Array.isArray(props.cards?.threads) ? props.cards.threads : []),
  ...(Array.isArray(props.cards?.members) ? props.cards.members : []),
])
const selectedAccountCards = computed(() =>
  flattenedCards.value.filter(
    (card) => String(card?.discord_account_id || '').trim() === props.selectedAccountId,
  ),
)

const activeRows = computed(() => {
  if (captureType.value === 'channels') return channels.value
  if (captureType.value === 'members') return members.value
  return guilds.value
})

const cardSections = computed(() => [
  {
    id: 'guild',
    labelKey: 'ui.app.text.discord_monitor_cards_guild_title',
    cards: selectedAccountCards.value.filter((card) => getCardType(card) === 'guild'),
  },
  {
    id: 'channel',
    labelKey: 'ui.app.text.discord_monitor_cards_channel_title',
    cards: selectedAccountCards.value.filter((card) => getCardType(card) === 'channel'),
  },
  {
    id: 'thread',
    labelKey: 'ui.app.text.discord_monitor_cards_thread_title',
    cards: selectedAccountCards.value.filter((card) => getCardType(card) === 'thread'),
  },
  {
    id: 'member',
    labelKey: 'ui.app.text.discord_monitor_cards_member_title',
    cards: selectedAccountCards.value.filter((card) => getCardType(card) === 'member'),
  },
])

const isThreadCaptureRow = (row) =>
  Boolean(String(row?.discord_thread_id || '').trim()) ||
  String(row?.discord_channel_type || '')
    .trim()
    .toLowerCase()
    .includes('thread')

const getCaptureCardType = (type, row) => {
  if (type === 'guilds') return 'guild'
  if (type === 'members') return 'member'
  return isThreadCaptureRow(row) ? 'thread' : 'channel'
}

const getRowId = (row, type = captureType.value) => {
  if (type === 'guilds') return String(row?.discord_guild_id || '').trim()
  if (type === 'channels') {
    return isThreadCaptureRow(row)
      ? String(row?.discord_thread_id || '').trim()
      : String(row?.discord_channel_id || '').trim()
  }
  return String(row?.discord_user_id || '').trim()
}

const getRowName = (row, type = captureType.value) => {
  if (type === 'guilds') return String(row?.discord_guild_name || '').trim()
  if (type === 'channels') return String(row?.discord_channel_name || '').trim()
  return String(row?.discord_display_name || row?.discord_username || '').trim()
}

const getCardId = (card) => String(card?.discord_card_id || '').trim()
const getCardName = (card) =>
  String(
    card?.discord_card_nickname || card?.discord_object_name || card?.discord_card_id || '',
  ).trim()
const getCardType = (card) =>
  String(card?.discord_card_type || '')
    .trim()
    .toLowerCase()

const buildCardIdentity = (discordAccountId, type, objectId) =>
  `${String(discordAccountId || '').trim()}:${String(type || '').trim()}:${String(objectId || '').trim()}`

const cardIdentity = (type, row) => {
  return buildCardIdentity(
    props.selectedAccountId,
    getCaptureCardType(type, row),
    getRowId(row, type),
  )
}

const existingCardByIdentity = computed(() => {
  const map = new Map()
  flattenedCards.value.forEach((card) => {
    const type = getCardType(card)
    const id =
      type === 'guild'
        ? String(card?.discord_guild_id || '').trim()
        : type === 'channel'
          ? String(card?.discord_channel_id || '').trim()
          : type === 'thread'
            ? String(card?.discord_thread_id || '').trim()
            : type === 'member'
              ? String(card?.discord_user_id || '').trim()
              : ''
    if (type && id) map.set(buildCardIdentity(card?.discord_account_id, type, id), card)
  })
  return map
})

const getCardTypeLabelKey = (card) => {
  const type = getCardType(card)
  if (type === 'guild') return 'ui.app.text.discord_monitor_card_type_guild'
  if (type === 'channel') return 'ui.app.text.discord_monitor_card_type_channel'
  if (type === 'thread') return 'ui.app.text.discord_monitor_card_type_thread'
  return 'ui.app.text.discord_monitor_card_type_member'
}

const normalizeGuildId = (value) => String(value ?? '').trim()
const isCaptureRequestCurrent = (requestSeq, discordAccountId) =>
  requestSeq === captureRequestSeq &&
  discordAccountId === String(props.selectedAccountId || '').trim()

const ensureGuildsLoaded = async ({ requestSeq, discordAccountId }) => {
  const nextGuilds = await fetchDiscordMonitorCaptureGuilds(discordAccountId)
  if (!isCaptureRequestCurrent(requestSeq, discordAccountId)) return false
  guilds.value = nextGuilds
  if (
    !guilds.value.some(
      (guild) => normalizeGuildId(guild?.discord_guild_id) === normalizeGuildId(selectedGuildId.value),
    )
  ) {
    selectedGuildId.value = String(guilds.value[0]?.discord_guild_id || '').trim()
  }
  return true
}

const refreshCurrent = async () => {
  const discordAccountId = String(props.selectedAccountId || '').trim()
  const requestSeq = captureRequestSeq + 1
  captureRequestSeq = requestSeq
  if (!discordAccountId) {
    captureLoading.value = false
    membersUnavailable.value = false
    return
  }
  captureLoading.value = true
  membersUnavailable.value = false
  try {
    if (!(await ensureGuildsLoaded({ requestSeq, discordAccountId }))) return
    if (captureType.value === 'channels') {
      if (!selectedGuildId.value) return
      const nextChannels = await fetchDiscordMonitorCaptureChannels({
        discordAccountId,
        guildId: selectedGuildId.value,
      })
      if (!isCaptureRequestCurrent(requestSeq, discordAccountId)) return
      channels.value = nextChannels
    }
    if (captureType.value === 'members') {
      if (!selectedGuildId.value) return
      const result = await fetchDiscordMonitorCaptureMembers({
        discordAccountId,
        guildId: selectedGuildId.value,
      })
      if (!isCaptureRequestCurrent(requestSeq, discordAccountId)) return
      members.value = result.members
      membersUnavailable.value = result.unavailable
    }
  } finally {
    if (requestSeq === captureRequestSeq) captureLoading.value = false
  }
}

const handleSelectCaptureType = async (nextType) => {
  captureType.value = nextType
  await refreshCurrent()
}

const handleCreateCard = (row) => {
  const identity = cardIdentity(captureType.value, row)
  if (!getRowId(row) || existingCardByIdentity.value.has(identity)) return
  const cardType = getCaptureCardType(captureType.value, row)
  emit('create-card', {
    cardType,
    source: row,
    nickname: getRowName(row),
  })
}

const handleRenameCard = (card) => {
  const nextName = window.prompt(
    tGlobal('ui.app.text.discord_monitor_card_rename_prompt'),
    getCardName(card),
  )
  if (nextName === null) return
  const nickname = String(nextName || '').trim()
  if (!nickname) return
  emit('rename-card', { discordCardId: getCardId(card), nickname })
}

const handleDeleteCard = (card) => {
  const cardId = getCardId(card)
  if (!cardId) return
  if (props.inUseCardIds.includes(cardId)) {
    window.alert(tGlobal('ui.app.text.discord_monitor_card_delete_in_use'))
    return
  }
  if (!window.confirm(tGlobal('ui.app.text.discord_monitor_card_delete_confirm'))) return
  emit('delete-card', cardId)
}

watch(
  () => props.selectedAccountId,
  () => {
    captureRequestSeq += 1
    guilds.value = []
    channels.value = []
    members.value = []
    selectedGuildId.value = ''
    if (!props.cardsOnly) refreshCurrent().catch(() => {})
  },
  { immediate: true },
)

defineExpose({ refreshCurrent })
const kolHighlight = useKolTarget('discord', 'capture', ({ card_id }) =>
  cardSections.value.some(section => section.cards.some(card => getCardId(card) === card_id)))
</script>

<template>
  <div class="discord-monitor-capture">
    <div v-if="!cardsOnly" class="discord-monitor-capture__toolbar">
      <div class="discord-monitor-capture__type-tabs">
        <button
          v-for="option in captureTypeOptions"
          :key="option.id"
          type="button"
          :class="{ 'is-active': captureType === option.id }"
          @click="handleSelectCaptureType(option.id)"
        >
          {{ $t(option.labelKey) }}
        </button>
      </div>
      <select
        v-option-title
        v-if="captureType !== 'guilds'"
        v-model="selectedGuildId"
        class="discord-monitor-capture__guild-select"
        @change="refreshCurrent"
      >
        <option value="">{{ $t('ui.app.text.discord_monitor_capture_guild_placeholder') }}</option>
        <option
          v-for="guild in guilds"
          :key="guild.discord_guild_id"
          :value="guild.discord_guild_id"
        >
          {{ guild.discord_guild_name }}
        </option>
      </select>
      <button
        type="button"
        class="discord-monitor-capture__refresh"
        :disabled="captureLoading"
        @click="refreshCurrent"
      >
        {{ $t('ui.app.text.discord_monitor_capture_refresh_button') }}
      </button>
    </div>

    <div v-if="!cardsOnly && captureLoading" class="discord-monitor-capture__state">
      {{ $t('ui.app.text.discord_monitor_capture_loading') }}
    </div>
    <div v-else-if="!cardsOnly && membersUnavailable" class="discord-monitor-capture__state">
      {{ $t('ui.app.text.discord_monitor_capture_members_unavailable') }}
    </div>
    <div v-else-if="!cardsOnly && !activeRows.length" class="discord-monitor-capture__state">
      {{ $t('ui.app.text.discord_monitor_capture_empty') }}
    </div>
    <div v-else-if="!cardsOnly" class="discord-monitor-capture__rows">
      <article v-for="row in activeRows" :key="getRowId(row)" class="discord-monitor-capture__row">
        <img
          v-if="captureType === 'guilds' && row.discord_guild_icon_url"
          class="discord-monitor-capture__avatar"
          :src="row.discord_guild_icon_url"
          alt=""
        />
        <img
          v-else-if="captureType === 'members' && row.discord_avatar_url"
          class="discord-monitor-capture__avatar"
          :src="row.discord_avatar_url"
          alt=""
        />
        <span
          v-else
          class="discord-monitor-capture__avatar discord-monitor-capture__avatar--empty"
        ></span>
        <span class="discord-monitor-capture__name">{{ getRowName(row) || getRowId(row) }}</span>
        <span class="discord-monitor-capture__id">{{ getRowId(row) }}</span>
        <button
          v-if="!existingCardByIdentity.has(cardIdentity(captureType, row))"
          type="button"
          @click="handleCreateCard(row)"
        >
          {{ $t('ui.app.text.discord_monitor_capture_create_card_button') }}
        </button>
        <span v-else class="discord-monitor-capture__saved">
          {{ $t('ui.app.text.discord_monitor_capture_card_saved') }}
        </span>
      </article>
    </div>

    <section class="discord-monitor-capture__cards">
      <h3>{{ $t('ui.app.text.discord_monitor_cards_title') }}</h3>
      <div
        v-for="section in cardSections"
        :key="section.id"
        class="discord-monitor-capture__card-section"
      >
        <h4>{{ $t(section.labelKey) }}</h4>
        <div v-if="!section.cards.length" class="discord-monitor-capture__empty-cards">
          {{ $t('ui.app.text.discord_monitor_cards_empty') }}
        </div>
        <article
          v-for="card in section.cards"
          :key="getCardId(card)"
          class="discord-monitor-capture__card"
          :class="{ 'kol-jump-highlight': kolHighlight === getCardId(card) }"
        >
          <div>
            <strong>{{ getCardName(card) }}</strong>
            <small>{{ $t(getCardTypeLabelKey(card)) }}</small>
          </div>
          <div v-if="!cardsOnly" class="discord-monitor-capture__card-actions">
            <button type="button" @click="handleRenameCard(card)">
              {{ $t('ui.app.text.discord_monitor_card_rename_button') }}
            </button>
            <button
              type="button"
              :aria-disabled="inUseCardIds.includes(getCardId(card))"
              @click="handleDeleteCard(card)"
            >
              {{ $t('ui.app.text.discord_monitor_card_delete_button') }}
            </button>
          </div>
        </article>
      </div>
    </section>
  </div>
</template>

<style scoped>
.discord-monitor-capture {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.discord-monitor-capture__toolbar {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.discord-monitor-capture__type-tabs {
  display: inline-flex;
  gap: 4px;
}
.discord-monitor-capture__type-tabs button,
.discord-monitor-capture__refresh,
.discord-monitor-capture__row button,
.discord-monitor-capture__card button {
  min-height: 26px;
  padding: 3px 8px;
  border: 1px solid var(--border-color);
  border-radius: 5px;
  background: var(--bg-card);
  color: var(--text-secondary);
  font-size: 12px;
  cursor: pointer;
}
.discord-monitor-capture__type-tabs button.is-active {
  border-color: #5865f2;
  color: var(--text-primary);
  background: color-mix(in srgb, #5865f2 12%, var(--bg-card));
}
.discord-monitor-capture__guild-select {
  min-width: 180px;
  min-height: 28px;
  border: 1px solid var(--border-color);
  border-radius: 5px;
  background: var(--bg-input);
  color: var(--text-primary);
}
.discord-monitor-capture__state,
.discord-monitor-capture__empty-cards {
  color: var(--text-secondary);
  font-size: 12px;
  padding: 12px 0;
}
.discord-monitor-capture__rows {
  display: flex;
  flex-direction: column;
  border-top: 1px solid var(--border-color);
}
.discord-monitor-capture__row {
  display: grid;
  grid-template-columns: 28px minmax(120px, 1fr) minmax(120px, 0.7fr) max-content;
  align-items: center;
  gap: 10px;
  min-height: 46px;
  border-bottom: 1px solid var(--border-color);
}
.discord-monitor-capture__avatar {
  width: 24px;
  height: 24px;
  border-radius: 50%;
  object-fit: cover;
  background: color-mix(in srgb, #5865f2 16%, var(--bg-input));
}
.discord-monitor-capture__avatar--empty {
  display: block;
}
.discord-monitor-capture__name {
  overflow: hidden;
  color: var(--text-primary);
  font-size: 13px;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.discord-monitor-capture__id {
  overflow: hidden;
  color: var(--text-tertiary);
  font-size: 11px;
  font-family: var(--font-mono, monospace);
  text-overflow: ellipsis;
  white-space: nowrap;
}
.discord-monitor-capture__saved {
  color: var(--text-tertiary);
  font-size: 12px;
}
.discord-monitor-capture__cards {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.discord-monitor-capture__cards h3,
.discord-monitor-capture__card-section h4 {
  margin: 0;
  color: var(--text-primary);
  font-size: 13px;
}
.discord-monitor-capture__card-section {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.discord-monitor-capture__card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 8px 10px;
  border: 1px solid var(--border-color);
  border-radius: 6px;
}
.discord-monitor-capture__card strong,
.discord-monitor-capture__card small {
  display: block;
}
.discord-monitor-capture__card strong {
  color: var(--text-primary);
  font-size: 12px;
}
.discord-monitor-capture__card small {
  margin-top: 3px;
  color: var(--text-tertiary);
  font-size: 11px;
}
.discord-monitor-capture__card-actions {
  display: inline-flex;
  gap: 6px;
}
.discord-monitor-capture__card button:is(:disabled, [aria-disabled='true']) {
  cursor: not-allowed;
  opacity: 0.5;
}
@media (max-width: 680px) {
  .discord-monitor-capture__row {
    grid-template-columns: 28px minmax(0, 1fr) max-content;
  }
  .discord-monitor-capture__id {
    display: none;
  }
}
</style>
