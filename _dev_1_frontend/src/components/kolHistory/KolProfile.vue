<script setup>
import { computed, nextTick, onMounted, onScopeDispose, reactive, ref } from 'vue'
import AppContextMenu from '@/components/shared/AppContextMenu.vue'
import AvatarRemoveButton from '@/components/shared/AvatarRemoveButton.vue'
import InlineEditActions from '@/components/shared/InlineEditActions.vue'
import { prepareUserCenterAvatar } from '@/composables/user/userCenterAvatar'
import { tGlobal } from '@/i18n'
import api from '@/services/api/client'
import { kolPlatforms, loadKolCardAvatar, loadKolCards } from './kolCards'
import { kolPath, kolText, useKolHistory } from './useKolHistory'

const props = defineProps({ profile: { type: Object, required: true }, avatar: String })
const emit = defineEmits(['avatar-change'])
const kol = useKolHistory()
const busy = ref(false)
const editing = ref('')
const draft = ref('')
const avatarInput = ref(null)
const editInput = ref(null)
const loadingCards = reactive(new Set())
const cards = reactive({})
const cardAvatars = reactive({})
const menu = ref(null)
let disposed = false
const path = computed(() => kolPath + '/' + props.profile.id)
const bindingKey = platform => props.profile.id + '/' + platform
const isBindingBusy = platform => loadingCards.has(platform) || kol.bindingBusy.has(bindingKey(platform))
const bindings = (platform) => kol.bindings.value.filter(
  item => item.kol_id === props.profile.id && item.platform === platform,
)
const cardFor = (platform, id) => cards[platform]?.find(card => card.id === id)
const menuItems = computed(() => {
  const platform = menu.value?.platform
  if (!platform) return []
  const available = (cards[platform] || []).filter(card => !kol.owner(platform, card.id))
  return available.length ? available.map(card => ({ ...card, key: card.id })) : [
    { key: 'empty', labelKey: kolText + 'no_cards', disabled: true },
  ]
})

function closeMenu() { menu.value = null }
onMounted(() => {
  window.addEventListener('pointerdown', closeMenu)
  window.addEventListener('resize', closeMenu)
  window.addEventListener('keydown', closeOnEscape)
  for (const platform of kolPlatforms) void loadCards(platform)
})
function closeOnEscape(event) { if (event.key === 'Escape') closeMenu() }
onScopeDispose(() => {
  disposed = true
  window.removeEventListener('pointerdown', closeMenu)
  window.removeEventListener('resize', closeMenu)
  window.removeEventListener('keydown', closeOnEscape)
  Object.values(cardAvatars).filter(url => url.startsWith('blob:')).forEach(url => URL.revokeObjectURL(url))
})

async function loadCards(platform) {
  loadingCards.add(platform)
  try {
    const list = await loadKolCards(platform)
    if (disposed) return
    cards[platform] = list
    await Promise.all(list.map(async card => {
      const url = await loadKolCardAvatar(platform, card)
      if (!disposed) cardAvatars[card.id] = url
      else if (url.startsWith('blob:')) URL.revokeObjectURL(url)
    }))
  } catch {
    if (!disposed) cards[platform] = null
  } finally {
    loadingCards.delete(platform)
  }
}

async function openEdit(field) {
  editing.value = field
  draft.value = props.profile[field]
  await nextTick()
  editInput.value?.focus()
  if (field === 'alias') editInput.value?.select()
}
async function mutate(action) {
  if (busy.value) return false
  busy.value = true
  try {
    await action(path.value)
    await kol.refresh()
    return true
  } catch {
    window.alert(tGlobal(kolText + 'failed'))
    return false
  } finally {
    busy.value = false
  }
}
async function save() {
  if (await mutate(url => api.patch(url, { [editing.value]: draft.value }))) editing.value = ''
}
async function upload(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (!file) return
  const id = props.profile.id
  if (await mutate(async url => {
    const form = new FormData()
    form.append('avatar', await prepareUserCenterAvatar(file), 'avatar.png')
    await api.put(url + '/avatar', form)
  })) emit('avatar-change', id)
}
function removeAvatar() {
  if (window.confirm(tGlobal('ui.app.text.user_center_avatar_remove_confirm'))) {
    void mutate(url => api.delete(url + '/avatar'))
  }
}
function removeProfile() {
  if (window.confirm(tGlobal(kolText + 'delete_confirm'))) void mutate(url => api.delete(url))
}
async function openMenu(platform, event) {
  const rect = event.currentTarget.getBoundingClientRect()
  if (!cards[platform]) await loadCards(platform)
  if (disposed) return
  menu.value = {
    platform, x: Math.max(4, Math.min(rect.left, window.innerWidth - 260)),
    y: Math.max(4, Math.min(rect.bottom + 4, window.innerHeight - 225)),
  }
}
async function changeBinding(platform, cardId, remove) {
  if (isBindingBusy(platform)) return
  if (remove && !window.confirm(tGlobal(kolText + 'unbind_confirm', { name: cardFor(platform, cardId)?.label || cardId }))) return
  closeMenu()
  const key = bindingKey(platform)
  kol.bindingBusy.add(key)
  try {
    const url = `${path.value}/bindings/${platform}/${encodeURIComponent(cardId)}`
    const { data } = remove ? await api.delete(url) : await api.put(url)
    kol.applyBinding(platform, cardId, data)
  } catch (error) {
    await kol.refresh()
    window.alert(tGlobal(kolText + (error.response?.status === 409 ? 'already_bound' : 'failed')))
  } finally {
    kol.bindingBusy.delete(key)
  }
}
function selectBinding(item) {
  void changeBinding(menu.value.platform, item.id, false)
}
</script>

<template>
  <div class="kol-profile">
    <div class="kol-profile__identity">
      <div class="profile-identity__avatar">
        <button type="button" class="profile-identity__avatar-select kol-profile__avatar-select" :disabled="busy" :title="$t(kolText + 'upload_avatar')"
          :aria-label="$t(kolText + 'upload_avatar')" @click="avatarInput?.click()">
          <img v-if="avatar" :src="avatar" alt="" />
          <span v-else>{{ (profile.alias || profile.id).slice(0, 1).toUpperCase() }}</span>
        </button>
        <AvatarRemoveButton v-if="avatar" :disabled="busy" :title="$t(kolText + 'remove_avatar')"
          :aria-label="$t(kolText + 'remove_avatar')" @click="removeAvatar" />
        <input ref="avatarInput" type="file" accept="image/*" hidden @change="upload" />
      </div>
      <div class="kol-profile__identity-text">
        <div class="kol-profile__alias">
          <form v-if="editing === 'alias'" class="profile-identity__nickname-editor" :aria-busy="busy" @submit.prevent="save">
            <div class="input-wrapper profile-identity__nickname-input">
              <input ref="editInput" v-model="draft" class="no-border" maxlength="80"
                :aria-label="$t(kolText + 'edit_alias')" :disabled="busy" @keydown.esc="!busy && (editing = '')" />
            </div>
            <InlineEditActions :confirm-label="$t(kolText + 'save')" :cancel-label="$t(kolText + 'cancel')"
              :confirm-disabled="busy" :cancel-disabled="busy" @confirm="save" @cancel="editing = ''" />
          </form>
          <button v-else type="button" class="profile-identity__nickname" :disabled="busy || Boolean(editing)"
            :title="$t(kolText + 'edit_alias')" @click="openEdit('alias')">
            {{ profile.alias || $t(kolText + 'unnamed') }}
          </button>
          <small :title="$t(kolText + 'id')">{{ profile.id }}</small>
        </div>
        <button type="button" class="compact-toolbar-action kol-profile__delete" :disabled="busy" @click="removeProfile">{{ $t(kolText + 'delete') }}</button>
      </div>
    </div>
    <section>
      <div class="kol-profile__section-heading">
        <label v-if="editing === 'bio'" for="kol-bio">{{ $t(kolText + 'bio') }}</label>
        <span v-else>{{ $t(kolText + 'bio') }}</span>
        <div v-if="editing === 'bio'" class="kol-profile__bio-actions">
          <button type="button" class="compact-toolbar-action kol-profile__bio-save" :disabled="busy" @click="save">{{ $t(kolText + 'save') }}</button>
          <button type="button" class="compact-toolbar-action kol-profile__bio-cancel" :disabled="busy" @click="editing = ''">{{ $t(kolText + 'cancel') }}</button>
        </div>
        <button v-else type="button" class="compact-toolbar-action" :disabled="busy || Boolean(editing)" @click="openEdit('bio')">
          {{ $t(kolText + 'edit_bio') }}
        </button>
      </div>
      <div v-if="editing === 'bio'" class="input-wrapper kol-profile__bio">
        <textarea id="kol-bio" ref="editInput" v-model="draft" class="simple-scrollbar"
          maxlength="10000" :disabled="busy" @keydown.esc="!busy && (editing = '')" />
      </div>
      <p v-else-if="profile.bio" class="kol-profile__bio-text">{{ profile.bio }}</p>
      <p v-else class="kol-profile__bio-empty">{{ $t(kolText + 'bio_empty') }}</p>
    </section>
    <section v-for="platform in kolPlatforms" :key="platform">
      <div class="kol-profile__section-heading">{{ $t(kolText + platform) }}</div>
      <div class="kol-profile__accounts">
        <div v-for="binding in bindings(platform)" :key="binding.card_id" class="kol-avatar">
          <button type="button" class="kol-avatar__select" :title="cardFor(platform, binding.card_id)?.label || binding.card_id"
            @click="kol.navigate({ platform, tab: 'capture', card_id: binding.card_id, account_id: cardFor(platform, binding.card_id)?.account_id })">
            <img v-if="cardAvatars[binding.card_id]" :src="cardAvatars[binding.card_id]" alt="" />
            <span v-else>{{ (cardFor(platform, binding.card_id)?.label || binding.card_id).slice(0, 1).toUpperCase() }}</span>
          </button>
          <AvatarRemoveButton :title="$t(kolText + 'unbind')" :aria-label="$t(kolText + 'unbind')"
            :disabled="isBindingBusy(platform)" @click="changeBinding(platform, binding.card_id, true)" />
        </div>
        <button type="button" class="kol-profile__add-card" :disabled="isBindingBusy(platform)"
          :title="$t(kolText + 'bind')" :aria-label="$t(kolText + 'bind')" @click="openMenu(platform, $event)">+</button>
      </div>
    </section>
    <Teleport to="body">
      <AppContextMenu v-if="menu" visible :x="menu.x" :y="menu.y" :items="menuItems" class="kol-bind-menu"
        @select="selectBinding">
        <template #item-prefix="{ item }">
          <span v-if="item.id" class="kol-menu-avatar">
            <img v-if="cardAvatars[item.id]" :src="cardAvatars[item.id]" alt="" />
            <span v-else>{{ item.label.slice(0, 1).toUpperCase() }}</span>
          </span>
        </template>
      </AppContextMenu>
    </Teleport>
  </div>
</template>

<style scoped src="@/assets/styles/profileIdentity.css"></style>
<style scoped src="../account/profitLossButtons.css"></style>
<style scoped>
.kol-profile { display: grid; gap: 20px; }
.kol-profile__identity { display: grid; grid-template-columns: auto minmax(0, 1fr); align-items: stretch; gap: 18px; padding-top: 8px; }
.kol-profile__identity-text {
  display: flex; flex-direction: column; align-items: flex-start; justify-content: space-between;
  min-width: 0; padding-block: 9px; gap: 8px;
}
.kol-profile__alias, .kol-profile__accounts, .kol-profile__bio-actions {
  display: flex; align-items: center; gap: 8px; min-width: 0;
}
.kol-profile__alias { max-width: 100%; }
.kol-profile__alias small { flex: none; color: var(--text-tertiary); font: 10px var(--font-mono); }
.kol-profile__avatar-select { display: grid; place-items: center; color: var(--text-primary); font-size: 24px; }
.kol-profile__accounts { flex-wrap: wrap; }
.kol-avatar, .kol-profile__add-card {
  width: 44px; height: 44px; flex: none; border-radius: 50%; position: relative;
}
.kol-avatar { overflow: hidden; border: 1px solid var(--border-color); background: var(--bg-input); }
.kol-avatar__select {
  display: grid; place-items: center; width: 100%; height: 100%; border: 0; background: transparent;
  color: var(--text-primary); padding: 0; cursor: pointer;
}
.kol-avatar:focus-within, .kol-avatar:hover { border-color: var(--accent-gold); }
.kol-avatar__select:focus-visible { outline: 1px solid var(--accent-gold); outline-offset: -3px; border-radius: 50%; }
.kol-avatar img, .kol-menu-avatar img { width: 100%; height: 100%; object-fit: cover; display: block; }
.kol-avatar :deep(.avatar-remove-button svg) { width: 25%; }
.kol-profile__add-card {
  display: grid; place-items: center; padding: 0; border: 1px dashed var(--border-color);
  background: var(--bg-input); color: var(--text-secondary); font-size: 20px; cursor: pointer;
}
.kol-profile__add-card:not(:disabled):is(:hover, :focus-visible) { border-color: var(--accent-gold); color: var(--accent-gold); }
.kol-profile__add-card:disabled { cursor: wait; opacity: .55; }
.kol-profile__section-heading {
  --compact-toolbar-action-height: 24px;
  display: flex; align-items: center; justify-content: space-between; gap: 8px;
  min-height: var(--compact-toolbar-action-height); margin-bottom: 10px;
  color: var(--text-primary); font-size: 14px; font-weight: 400; line-height: 1.4;
}
.kol-profile__section-heading label { margin: 0; color: inherit; font: inherit; }
.kol-profile__bio-save { --toolbar-action-accent: var(--accent-gold); }
.kol-profile__bio-cancel { --toolbar-action-accent: var(--accent-red); }
.kol-profile__bio-actions .compact-toolbar-action {
  border-color: var(--toolbar-action-accent);
  background: transparent;
  color: var(--toolbar-action-accent);
}
.kol-profile__bio-actions .compact-toolbar-action:is(:hover, :focus-visible):not(:disabled) {
  background: color-mix(in srgb, var(--toolbar-action-accent) 12%, transparent);
}
.kol-profile__delete {
  --toolbar-action-accent: var(--accent-red);
  align-self: flex-start; border-color: var(--accent-red); color: var(--accent-red);
}
.kol-profile__delete:is(:hover, :focus-visible):not(:disabled) { background: color-mix(in srgb, var(--accent-red) 10%, var(--bg-card)); }
.kol-profile__bio { display: block; height: auto; padding: 0; }
.kol-profile__bio textarea {
  display: block; width: 100%; min-height: 96px; padding: 9px 11px; border: 0; border-radius: inherit;
  background: transparent; color: var(--text-primary); font: inherit; line-height: 1.6; outline: none; resize: vertical;
}
.kol-profile__bio-text { margin: 0; color: var(--text-primary); font-size: 14px; line-height: 1.6; white-space: pre-wrap; overflow-wrap: anywhere; }
.kol-profile__bio-empty { margin: 0; color: var(--text-secondary); font-size: 12px; font-style: italic; }
.kol-bind-menu { max-height: 210px; max-width: min(250px, calc(100vw - 8px)); overflow: auto; }
.kol-menu-avatar { display: inline-grid; place-items: center; width: 22px; height: 22px; border-radius: 50%;
  flex: none; margin-right: 7px; overflow: hidden; background: var(--bg-input); }
</style>
