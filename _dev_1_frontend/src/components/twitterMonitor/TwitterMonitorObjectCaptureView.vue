<script setup>
import { computed, ref } from 'vue'
import { tGlobal } from '@/i18n'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import { buildTwitterMonitorCardGenerateConfirmText } from '@/components/twitterMonitor/twitterMonitorCardConfirmText'

const props = defineProps({
  selectedAccountId: { type: String, default: '' },
  cards: { type: Array, default: () => [] },
  avatarUrls: { type: Object, default: () => ({}) },
  inUseCardIds: { type: Array, default: () => [] },
})

const emit = defineEmits(['generate-card', 'rename-card', 'refresh-card', 'delete-card'])

const usernameDraft = ref('')
const avatarErrorKeys = ref(new Set())

const inUseCardIdSet = computed(
  () => new Set((Array.isArray(props.inUseCardIds) ? props.inUseCardIds : []).map((item) => String(item || '').trim())),
)

const sortedCards = computed(() =>
  [...(Array.isArray(props.cards) ? props.cards : [])].sort((left, right) =>
    String(right?.created_at || '').localeCompare(String(left?.created_at || '')),
  ),
)

const normalizeUsername = (value) => String(value || '').trim().replace(/^@+/, '').trim()

const isValidUsername = (value) => /^[A-Za-z0-9_]{1,15}$/.test(String(value || '').trim())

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

const buildRefreshConfirmText = () => [
  tGlobal('ui.app.text.twitter_monitor_card_refresh_confirm_cost'),
  '',
  tGlobal('ui.app.text.twitter_monitor_card_refresh_confirm_question'),
].join('\n')

const handleGenerateCard = () => {
  if (!props.selectedAccountId) {
    window.alert(tGlobal('ui.app.text.twitter_monitor_task_account_required'))
    return
  }
  const username = normalizeUsername(usernameDraft.value)
  if (!username) {
    window.alert(tGlobal('ui.app.text.twitter_monitor_card_username_required'))
    return
  }
  if (!isValidUsername(username)) {
    window.alert(tGlobal('ui.app.text.twitter_monitor_card_username_invalid'))
    return
  }
  if (!window.confirm(buildTwitterMonitorCardGenerateConfirmText())) return
  emit('generate-card', { username })
}

const handleRenameCard = (card) => {
  const cardId = String(card?.twitter_card_id || '').trim()
  if (!cardId) return
  const nextName = window.prompt(
    tGlobal('ui.app.text.twitter_monitor_card_rename_prompt'),
    String(card?.twitter_card_name || '').trim(),
  )
  if (nextName === null) return
  const trimmedName = String(nextName || '').trim()
  if (!trimmedName) return
  emit('rename-card', { twitterCardId: cardId, name: trimmedName })
}

const handleRefreshCard = (card) => {
  const cardId = String(card?.twitter_card_id || '').trim()
  if (!cardId) return
  if (!window.confirm(buildRefreshConfirmText())) return
  emit('refresh-card', cardId)
}

const handleDeleteCard = (card) => {
  const cardId = String(card?.twitter_card_id || '').trim()
  if (!cardId || inUseCardIdSet.value.has(cardId)) return
  if (!window.confirm(tGlobal('ui.app.text.twitter_monitor_card_delete_confirm'))) return
  emit('delete-card', cardId)
}

const openProfile = (card) => {
  const profileUrl = String(card?.twitter_profile_url || '').trim()
  if (!profileUrl) return
  window.open(profileUrl, '_blank', 'noopener,noreferrer')
}

const getAvatarErrorKey = (card) =>
  `${String(card?.twitter_card_id || '').trim()}::${getAvatarUrl(card)}`

const getAvatarUrl = (card) => String(props.avatarUrls[String(card?.twitter_card_id || '').trim()] || '').trim()

const hasCardAvatar = (card) => {
  const avatarUrl = getAvatarUrl(card)
  return Boolean(avatarUrl && !avatarErrorKeys.value.has(getAvatarErrorKey(card)))
}

const handleAvatarError = (card) => {
  const nextKeys = new Set(avatarErrorKeys.value)
  nextKeys.add(getAvatarErrorKey(card))
  avatarErrorKeys.value = nextKeys
}

const getUsernameValue = (card) => normalizeUsername(card?.twitter_username)

const getUsernameText = (card) => {
  const username = getUsernameValue(card)
  return username ? `@${username}` : '--'
}

const getUserIdText = (card) => String(card?.twitter_user_id || '').trim() || '--'
</script>

<template>
  <section class="twitter-monitor-capture">
    <div class="twitter-monitor-capture__toolbar">
      <div class="twitter-monitor-capture__label-cell">
        <span class="twitter-monitor-capture__field-label">
          {{ $t('ui.app.text.twitter_monitor_card_field_label') }}
        </span>
        <InfoIcon
          class="twitter-monitor-capture__info"
          align="left"
          width="390px"
          tooltip-class="twitter-monitor-capture__info-tooltip"
        >
          <div class="twitter-monitor-capture__info-content">
            <p class="twitter-monitor-capture__info-line">
              {{ $t('ui.app.text.twitter_monitor_card_info_activity_before') }}
              <span class="twitter-monitor-capture__inline-tag">X Activity API</span>
              {{ $t('ui.app.text.twitter_monitor_card_info_activity_after') }}
            </p>
            <div class="twitter-monitor-capture__info-spacer"></div>
            <p class="twitter-monitor-capture__info-line">
              {{ $t('ui.app.text.twitter_monitor_card_info_activity_reason_before') }}
              <span class="twitter-monitor-capture__inline-tag">user_id</span>
              {{ $t('ui.app.text.twitter_monitor_card_info_activity_reason_between_api') }}
              <span class="twitter-monitor-capture__inline-tag">X Activity API</span>
              {{ $t('ui.app.text.twitter_monitor_card_info_activity_reason_between_user_id') }}
              <span class="twitter-monitor-capture__inline-tag">user_id</span>
              {{ $t('ui.app.text.twitter_monitor_card_info_activity_reason_between_username') }}
              <span class="twitter-monitor-capture__inline-tag">username</span>
              {{ $t('ui.app.text.twitter_monitor_card_info_activity_reason_after') }}
            </p>
            <div class="twitter-monitor-capture__info-spacer twitter-monitor-capture__info-spacer--double"></div>
            <p class="twitter-monitor-capture__info-line">
              {{ $t('ui.app.text.twitter_monitor_card_info_stream_before') }}
              <span class="twitter-monitor-capture__inline-tag">Filter Stream</span>
              {{ $t('ui.app.text.twitter_monitor_card_info_stream_after') }}
            </p>
            <div class="twitter-monitor-capture__info-spacer"></div>
            <p class="twitter-monitor-capture__info-line">
              {{ $t('ui.app.text.twitter_monitor_card_info_stream_reason_before') }}
              <span class="twitter-monitor-capture__inline-tag">Filter Stream</span>
              {{ $t('ui.app.text.twitter_monitor_card_info_stream_reason_between') }}
              <span class="twitter-monitor-capture__inline-tag">user_id</span>
            </p>
          </div>
        </InfoIcon>
      </div>
      <div class="twitter-monitor-capture__controls">
        <label class="twitter-monitor-capture__username-shell">
          <span aria-hidden="true">@</span>
          <input
            v-model="usernameDraft"
            type="text"
            autocomplete="off"
            spellcheck="false"
            :placeholder="$t('ui.app.text.twitter_monitor_card_username_placeholder')"
            @keydown.enter.prevent="handleGenerateCard"
          />
        </label>
        <button
          type="button"
          class="twitter-monitor-capture__generate"
          :disabled="!selectedAccountId"
          @click="handleGenerateCard"
        >
          {{ $t('ui.app.text.twitter_monitor_card_generate_button') }}
        </button>
      </div>
    </div>

    <section class="twitter-monitor-card-list">
      <div v-if="!sortedCards.length" class="twitter-monitor-card-list__empty">
        {{ $t('ui.app.text.twitter_monitor_card_empty') }}
      </div>
      <article
        v-for="card in sortedCards"
        :key="card.twitter_card_id"
        class="twitter-monitor-card"
        :class="{ 'is-in-use': inUseCardIdSet.has(card.twitter_card_id) }"
      >
        <div class="twitter-monitor-card__identity-block">
          <div class="twitter-monitor-card__avatar" aria-hidden="true">
            <img
              v-if="hasCardAvatar(card)"
              :src="getAvatarUrl(card)"
              alt=""
              @error="handleAvatarError(card)"
            />
            <span v-else>@</span>
          </div>
          <div class="twitter-monitor-card__row twitter-monitor-card__row--top">
            <div class="twitter-monitor-card__name-area">
              <span class="twitter-monitor-card__nickname">
                {{ card.twitter_card_name || card.twitter_display_name || getUsernameText(card) }}
              </span>
              <button
                type="button"
                class="twitter-monitor-card__edit-btn"
                :aria-label="$t('ui.app.text.twitter_monitor_card_edit_name_tooltip')"
                @click="handleRenameCard(card)"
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
              <button
                type="button"
                class="twitter-monitor-card__edit-btn twitter-monitor-card__link-btn"
                :disabled="!card.twitter_profile_url"
                :aria-label="$t('ui.app.text.twitter_monitor_card_open_profile_tooltip')"
                @click="openProfile(card)"
              >
                <svg viewBox="0 0 16 16" fill="none" aria-hidden="true">
                  <path
                    d="M7.05025 1.53553C8.03344 0.552348 9.36692 0 10.7574 0C13.6528 0 16 2.34721 16 5.24264C16 6.63308 15.4477 7.96656 14.4645 8.94975L12.4142 11L11 9.58579L13.0503 7.53553C13.6584 6.92742 14 6.10264 14 5.24264C14 3.45178 12.5482 2 10.7574 2C9.89736 2 9.07258 2.34163 8.46447 2.94975L6.41421 5L5 3.58579L7.05025 1.53553Z"
                    fill="currentColor"
                  />
                  <path
                    d="M7.53553 13.0503L9.58579 11L11 12.4142L8.94975 14.4645C7.96656 15.4477 6.63308 16 5.24264 16C2.34721 16 0 13.6528 0 10.7574C0 9.36693 0.552347 8.03344 1.53553 7.05025L3.58579 5L5 6.41421L2.94975 8.46447C2.34163 9.07258 2 9.89736 2 10.7574C2 12.5482 3.45178 14 5.24264 14C6.10264 14 6.92742 13.6584 7.53553 13.0503Z"
                    fill="currentColor"
                  />
                  <path
                    d="M5.70711 11.7071L11.7071 5.70711L10.2929 4.29289L4.29289 10.2929L5.70711 11.7071Z"
                    fill="currentColor"
                  />
                </svg>
              </button>
            </div>
            <button
              type="button"
              class="account-radio-label twitter-monitor-card__mini-btn twitter-monitor-card__delete-btn"
              :class="{ 'is-in-use': inUseCardIdSet.has(card.twitter_card_id) }"
              :aria-disabled="inUseCardIdSet.has(card.twitter_card_id)"
              @click="handleDeleteCard(card)"
            >
              {{ $t('ui.app.text.twitter_monitor_card_delete_button') }}
            </button>
          </div>
          <div class="twitter-monitor-card__row twitter-monitor-card__row--meta">
            <button
              type="button"
              class="twitter-monitor-card__copy-text"
              @click="copyText(getUsernameValue(card))"
            >
              {{ getUsernameText(card) }}
            </button>
            <div class="twitter-monitor-card__user-id">
              <span class="twitter-monitor-card__user-id-label">
                {{ $t('ui.app.text.twitter_monitor_card_user_id_label') }}
              </span>
              <button
                type="button"
                class="twitter-monitor-card__copy-text twitter-monitor-card__copy-text--id"
                @click="copyText(getUserIdText(card))"
              >
                {{ getUserIdText(card) }}
              </button>
            </div>
          </div>
        </div>
        <div class="twitter-monitor-card__description-row">
          <p>{{ card.twitter_description || $t('ui.app.text.twitter_monitor_card_description_empty') }}</p>
          <button
            type="button"
            class="twitter-monitor-card__edit-btn twitter-monitor-card__refresh-btn"
            :aria-label="$t('ui.app.text.twitter_monitor_card_refresh_tooltip')"
            :data-twitter-card-tooltip="$t('ui.app.text.twitter_monitor_card_refresh_tooltip')"
            @click="handleRefreshCard(card)"
          >
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <path d="M21 12a9 9 0 0 1-15.3 6.4"></path>
              <path d="M3 12A9 9 0 0 1 18.3 5.6"></path>
              <path d="M21 4v5h-5"></path>
              <path d="M3 20v-5h5"></path>
            </svg>
          </button>
        </div>
      </article>
    </section>
  </section>
</template>

<style scoped>
.twitter-monitor-capture {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.twitter-monitor-capture__toolbar {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 12px;
  align-items: center;
}

.twitter-monitor-capture__label-cell {
  min-width: 0;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--text-secondary);
}

.twitter-monitor-capture__field-label {
  font-size: 12px;
  font-weight: 700;
  line-height: 1;
  white-space: nowrap;
}

.twitter-monitor-capture__info {
  flex: 0 0 auto;
}

:global(.twitter-monitor-capture__info-tooltip) {
  line-height: 1.55;
}

.twitter-monitor-capture__info-content {
  display: flex;
  flex-direction: column;
  gap: 0;
  color: var(--tooltip-text-secondary);
  line-height: 1.55;
}

.twitter-monitor-capture__info-line {
  margin: 0;
  color: inherit;
  font-size: 12px;
}

.twitter-monitor-capture__info-spacer {
  height: 12px;
}

.twitter-monitor-capture__info-spacer--double {
  height: 24px;
}

.twitter-monitor-capture__inline-tag {
  display: inline-flex;
  align-items: center;
  margin: 0 2px;
  padding: 0 6px;
  border: 1px solid var(--tooltip-tag-border);
  border-radius: 5px;
  background: var(--tooltip-tag-bg);
  color: var(--tooltip-tag-text);
  font-size: 10.5px;
  font-style: normal;
  font-weight: 700;
  line-height: 1.55;
}

.twitter-monitor-capture__controls {
  min-width: 0;
  display: grid;
  grid-template-columns: minmax(0, 1fr) max-content;
  gap: 8px;
  align-items: center;
}

.twitter-monitor-capture__username-shell {
  min-width: 0;
  height: 24px;
  position: relative;
  display: flex;
  align-items: center;
  border: 1px solid var(--border-color);
  border-radius: 6px;
  background: var(--bg-input);
  color: var(--text-primary);
  overflow: hidden;
}

.twitter-monitor-capture__username-shell span {
  position: absolute;
  left: 10px;
  top: 50%;
  transform: translateY(-50%);
  pointer-events: none;
  color: var(--text-secondary);
  font-size: 12px;
  font-weight: 800;
  line-height: 1;
}

.twitter-monitor-capture__username-shell input {
  min-width: 0;
  height: 100%;
  width: 100%;
  border: none;
  background: transparent;
  color: var(--text-primary);
  font: inherit;
  font-size: 12px;
  outline: none;
  padding: 0 10px 0 26px;
}

.twitter-monitor-capture__generate {
  height: 24px;
  min-height: 24px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 3px 10px;
  border: 1px solid var(--border-color);
  border-radius: 6px;
  background: var(--bg-card);
  color: var(--text-primary);
  font-size: 12px;
  font-weight: 700;
  cursor: pointer;
}

.twitter-monitor-capture__generate {
  border-color: var(--accent-gold);
  color: var(--accent-gold);
}

.twitter-monitor-capture__generate:hover:not(:disabled) {
  background: color-mix(in srgb, var(--accent-gold) 12%, transparent);
}

.twitter-monitor-capture__generate:disabled,
.twitter-monitor-card__edit-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.twitter-monitor-card-list {
  min-width: 0;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
}

.twitter-monitor-card-list__empty {
  grid-column: 1 / -1;
  padding: 24px 10px;
  color: var(--text-tertiary);
  font-size: 13px;
  text-align: center;
}

.twitter-monitor-card {
  display: flex;
  flex-direction: column;
  gap: 7px;
  min-width: 0;
  padding: 9px 10px;
  border: 1px solid var(--border-color);
  border-radius: 8px;
  background: color-mix(in srgb, var(--bg-card) 92%, transparent);
}

.twitter-monitor-card__identity-block {
  display: grid;
  grid-template-columns: 38px minmax(0, 1fr);
  grid-template-rows: minmax(20px, auto) minmax(16px, auto);
  column-gap: 8px;
  row-gap: 2px;
  align-items: center;
  min-width: 0;
}

.twitter-monitor-card__avatar {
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
  font-size: 13px;
  font-weight: 900;
  overflow: hidden;
}

.twitter-monitor-card__avatar img {
  width: 100%;
  height: 100%;
  display: block;
  object-fit: cover;
}

.twitter-monitor-card__row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  min-width: 0;
}

.twitter-monitor-card__row--top {
  min-height: 22px;
}

.twitter-monitor-card__row--meta {
  min-height: 16px;
}

.twitter-monitor-card__name-area {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  min-width: 0;
  flex: 1 1 auto;
}

.twitter-monitor-card__nickname {
  min-width: 0;
  overflow: hidden;
  color: var(--text-primary);
  font-size: 11px;
  font-weight: 800;
  line-height: 16px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.twitter-monitor-card__edit-btn {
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

.twitter-monitor-card__edit-btn:hover:not(:disabled) {
  color: var(--accent-gold);
}

.twitter-monitor-card__edit-btn:active:not(:disabled),
.twitter-monitor-card__copy-text:active {
  transform: translateY(1px);
}

.twitter-monitor-card__edit-btn svg {
  width: 12px;
  height: 12px;
  display: block;
}

.twitter-monitor-card__link-btn svg {
  width: 10px;
  height: 10px;
}

.twitter-monitor-card__refresh-btn svg {
  fill: none;
  stroke: currentColor;
  stroke-width: 1.9;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.twitter-monitor-card__mini-btn {
  margin: 0;
  font-family: inherit;
  font-weight: 600;
  letter-spacing: 0;
  line-height: normal;
  appearance: none;
  white-space: nowrap;
}

.twitter-monitor-card__mini-btn:hover {
  color: var(--text-primary);
  border-color: var(--text-primary);
}

.twitter-monitor-card__delete-btn {
  flex: 0 0 auto;
  padding-right: 6px;
  padding-left: 6px;
}

.twitter-monitor-card__delete-btn:hover {
  color: var(--accent-red);
  border-color: var(--accent-red);
  background: color-mix(in srgb, var(--accent-red) 10%, var(--bg-card));
}

.twitter-monitor-card__delete-btn.is-in-use,
.twitter-monitor-card__delete-btn.is-in-use:hover {
  color: color-mix(in srgb, var(--text-tertiary) 70%, transparent);
  border-color: color-mix(in srgb, var(--border-color) 55%, transparent);
  background: color-mix(in srgb, var(--bg-card) 82%, transparent);
  opacity: 0.58;
  cursor: not-allowed;
}

.twitter-monitor-card__copy-text {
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

.twitter-monitor-card__copy-text--id {
  text-align: right;
}

.twitter-monitor-card__user-id {
  min-width: 0;
  max-width: 64%;
  margin-left: auto;
  display: inline-flex;
  align-items: center;
  justify-content: flex-end;
  gap: 2px;
  color: var(--text-secondary);
  font-size: 9px;
  line-height: 1.25;
}

.twitter-monitor-card__user-id-label {
  flex: 0 0 auto;
  white-space: nowrap;
}

.twitter-monitor-card__description-row {
  min-width: 0;
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
}

.twitter-monitor-card__description-row p {
  min-width: 0;
  flex: 1 1 auto;
  margin: 0;
  color: var(--text-secondary);
  font-size: 9px;
  line-height: 1.35;
  overflow-wrap: anywhere;
}

.twitter-monitor-card__refresh-btn {
  position: relative;
  flex: 0 0 auto;
  overflow: visible;
}

.twitter-monitor-card__refresh-btn::after {
  position: absolute;
  left: 50%;
  bottom: calc(100% + 7px);
  z-index: 20;
  content: attr(data-twitter-card-tooltip);
  min-width: max-content;
  max-width: 220px;
  padding: 4px 7px;
  border: 1px solid color-mix(in srgb, var(--border-color) 82%, transparent);
  border-radius: 5px;
  background: color-mix(in srgb, var(--bg-card) 96%, #000);
  color: var(--text-primary);
  box-shadow: 0 8px 18px color-mix(in srgb, #000 22%, transparent);
  font-size: 11px;
  font-weight: 500;
  line-height: 1.2;
  opacity: 0;
  pointer-events: none;
  transform: translateX(-50%) translateY(2px);
  transition: opacity 0.15s ease, transform 0.15s ease;
  white-space: nowrap;
}

.twitter-monitor-card__refresh-btn:hover::after,
.twitter-monitor-card__refresh-btn:focus-visible::after {
  opacity: 1;
  transform: translateX(-50%) translateY(0);
}

@media (max-width: 900px) {
  .twitter-monitor-capture__toolbar {
    grid-template-columns: 1fr;
  }

  .twitter-monitor-capture__controls {
    grid-template-columns: minmax(0, 1fr) max-content;
  }

  .twitter-monitor-card-list {
    grid-template-columns: 1fr;
  }
}
</style>
