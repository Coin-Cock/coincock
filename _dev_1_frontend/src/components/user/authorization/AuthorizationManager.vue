<script setup>
import { computed, nextTick, onActivated, onDeactivated, onMounted, onUnmounted, ref, shallowRef, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import FloatingTooltip from '@/components/shared/FloatingTooltip.vue'
import InlineEditActions from '@/components/shared/InlineEditActions.vue'
import { appTimeZone } from '@/composables/app/useLocaleTimeZoneSettings'
import { authorizationClientJump } from '@/composables/user/authorizationClientJump'
import { issueCode, listGrants, renameGrant, revokeGrant, revokeSharedGrant } from '@/services/api/authorization'
import { authorizationState, clearConnectionCredential, serverAddress } from '@/services/api/connection'
import { activePairingCode } from './pairingCodeState'

const { t, locale } = useI18n()
const grants = ref([])
const ownId = ref(null)
const busy = ref(false)
const error = ref('')
const editing = ref(null)
const alias = ref('')
const aliasInput = ref(null)
const tableFrame = ref(null)
const table = ref(null)
const highlightedClient = shallowRef(null)
const highlightBox = ref(null)
let refreshSequence = 0
const displayLocale = computed(() => locale.value === 'zh-MY' ? 'zh-CN' : locale.value)
const dateFormat = computed(() => new Intl.DateTimeFormat('en-GB', {
  timeZone: appTimeZone.value,
  year: 'numeric', month: '2-digit', day: '2-digit',
  hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23',
}))

function errorMessage(reason) {
  const keys = {
    AUTH_ALIAS_DUPLICATE: 'alias_duplicate',
    AUTH_LAST_CONFIRM_REQUIRED: 'last_confirmation_required',
    AUTH_CLIENT_MISSING: 'shared_ended',
    AUTH_SHARED_ENDED: 'shared_ended',
    AUTH_ENDPOINT_UNAVAILABLE: 'issue_endpoint_unavailable',
  }
  return keys[reason?.response?.data?.detail?.code || reason?.message] || 'operation_failed'
}

async function refresh() {
  const sequence = ++refreshSequence
  const data = await listGrants(highlightedClient.value)
  if (sequence !== refreshSequence) return
  grants.value = data.grants
  ownId.value = data.current_id
  const target = editing.value
  if (target && !data.grants.some(grant => grant.id === target.grantId &&
      grant.clients.some(client => client.client_id === target.clientId))) {
    editing.value = null
  }
}

let timer
let locating = false
let scrolledTarget
function startRefreshing() {
  if (timer !== undefined) return
  if (authorizationClientJump.value) void locateClient()
  else void refresh().catch((reason) => { error.value = errorMessage(reason) })
  timer = setInterval(() => {
    if (!busy.value && !editing.value && !locating && !document.hidden) void refresh().catch(() => {})
  }, 10000)
}

function stopRefreshing() {
  clearInterval(timer)
  timer = undefined
  refreshSequence++
  highlightedClient.value = null
  locating = false
  scrolledTarget = null
}

async function locateClient() {
  const target = authorizationClientJump.value
  if (!target) return
  authorizationClientJump.value = null
  highlightedClient.value = target
  locating = true
  try {
    await refresh()
  } catch (reason) {
    if (highlightedClient.value === target) error.value = errorMessage(reason)
  } finally {
    if (highlightedClient.value === target) locating = false
  }
}

watch(authorizationClientJump, () => {
  if (timer !== undefined) void locateClient()
}, { flush: 'post' })

watch([tableFrame, table, grants, highlightedClient], (_, __, onCleanup) => {
  highlightBox.value = null
  const frame = tableFrame.value
  const row = table.value?.querySelector('.is-jump-highlighted')
  if (!frame || !row) return
  if (scrolledTarget !== highlightedClient.value) {
    scrolledTarget = highlightedClient.value
    row.querySelector('.authorization-manager__device')?.scrollIntoView({ block: 'center', inline: 'nearest' })
  }
  const shared = row.parentElement.classList.contains('has-client-siblings')
  const first = shared ? row.querySelector('.authorization-manager__device') : row
  const last = shared ? row.querySelector('.authorization-manager__alias') : row
  const reposition = () => {
    const origin = frame.getBoundingClientRect()
    const start = first.getBoundingClientRect()
    const end = last.getBoundingClientRect()
    highlightBox.value = {
      left: `${start.left - origin.left - frame.clientLeft + frame.scrollLeft}px`,
      top: `${start.top - origin.top - frame.clientTop}px`,
      width: `${end.right - start.left}px`,
      height: `${start.height}px`,
    }
  }
  reposition()
  const observer = new ResizeObserver(reposition)
  observer.observe(table.value)
  observer.observe(row)
  onCleanup(() => observer.disconnect())
}, { flush: 'post' })

onMounted(startRefreshing)
onActivated(startRefreshing)
onDeactivated(stopRefreshing)
onUnmounted(stopRefreshing)

async function perform(action) {
  if (busy.value) return
  error.value = ''
  busy.value = true
  try {
    await action()
  } catch (reason) {
    error.value = errorMessage(reason)
    if (['last_confirmation_required', 'shared_ended'].includes(error.value)) await refresh().catch(() => {})
  } finally {
    busy.value = false
  }
}

function getCode() {
  const address = new URL(serverAddress.value)
  const endpoint = `${address.hostname.replace(/^\[|\]$/g, '')} | ${address.port || '443'}`
  if (!window.confirm(t('ui.authorization.issue_confirm', { endpoint }))) return
  return perform(async () => {
    const code = await issueCode()
    if (code && authorizationState.value === 'authorized') activePairingCode.value = code
  })
}

function isEditing(grant, client) {
  return editing.value?.grantId === grant.id && editing.value.clientId === client.client_id
}

async function editAlias(grant, client) {
  alias.value = client.alias
  editing.value = { grantId: grant.id, clientId: client.client_id }
  await nextTick()
  aliasInput.value?.[0]?.select()
}

function saveAlias(grant, client) {
  if (!alias.value.trim()) return
  return perform(async () => {
    await renameGrant(grant.id, client.client_id, alias.value.trim())
    editing.value = null
    await refresh()
  })
}

function remove(grant) {
  const current = ownId.value === grant.id
  const last = current && grants.value.length === 1
  const shared = grant.shared
  const aliases = grant.clients.filter(client => !client.highlight_only).map(client => client.alias).join(' · ') || grant.alias
  if (!window.confirm(t('ui.authorization.revoke_confirm', { alias: aliases }))) return
  if (current && !window.confirm(t('ui.authorization.revoke_current'))) return
  if (last && !window.confirm(t('ui.authorization.revoke_last'))) return
  return perform(async () => {
    const result = shared ? await revokeSharedGrant(grant.id, last) : await revokeGrant(grant.id, last)
    if (!result) return
    if (current) await clearConnectionCredential()
    else await refresh()
  })
}

function displayLocation(client) {
  const language = displayLocale.value === 'zh-CN' ? 'zh-CN' : 'en'
  return client.location?.[language]?.filter(Boolean).join(' · ') || client.ip || t('ui.authorization.unknown')
}

function displayTimestamp(timestamp) {
  if (timestamp == null) return t('ui.authorization.unknown')
  const parts = dateFormat.value.formatToParts(timestamp * 1000)
  const { year, month, day, hour, minute, second } = Object.fromEntries(
    parts.map(({ type, value }) => [type, value]),
  )
  return `${year}/${month}/${day}\n${hour}:${minute}:${second}`
}
</script>

<template>
  <section class="authorization-manager">
    <header>
      <h2>{{ t('ui.authorization.manage') }}</h2>
      <FloatingTooltip placement="bottom" align="end" width="360px">
        <button class="authorization-manager__issue" type="button" :disabled="busy" @click="getCode">
          {{ t('ui.authorization.issue_code') }}
        </button>
        <template #content><span class="authorization-manager__tooltip">{{ t('ui.authorization.issue_hint') }}</span></template>
      </FloatingTooltip>
    </header>
    <p v-if="error" class="authorization-manager__error" role="alert">{{ t(`ui.authorization.${error}`) }}</p>
    <div
      ref="tableFrame"
      class="authorization-manager__list simple-scrollbar"
      role="region"
      :aria-label="t('ui.authorization.manage')"
      tabindex="0"
    >
      <table ref="table">
        <colgroup>
          <col span="5" />
          <col class="authorization-manager__last-active-col" />
        </colgroup>
        <thead>
          <tr>
            <th v-for="key in ['sequence', 'authorized_at', 'device', 'device_alias', 'revoke', 'last_active_at']" :key="key" scope="col">
              {{ t(`ui.authorization.${key}`) }}
            </th>
          </tr>
        </thead>
        <tbody v-for="grant in grants" :key="grant.id" :class="{ 'is-shared': grant.shared, 'has-client-siblings': grant.clients.length > 1 }">
          <tr
            v-for="(client, index) in grant.clients"
            :key="client.client_id"
            :class="{ 'is-jump-highlighted': highlightedClient?.grant_id === grant.id && highlightedClient.client_id === client.client_id }"
          >
            <td v-if="index === 0" class="authorization-manager__sequence" :rowspan="grant.clients.length">
              <span>{{ String(grant.id).padStart(2, '0') }}</span>
              <span v-if="grant.id === ownId" class="authorization-manager__current">{{ t('ui.authorization.current') }}</span>
            </td>
            <td v-if="index === 0" class="authorization-manager__timestamp" :rowspan="grant.clients.length">
              {{ displayTimestamp(grant.authorized_at) }}
            </td>
            <td class="authorization-manager__device">
              <span>{{ client.device }}</span>
              <small>{{ displayLocation(client) }}</small>
            </td>
            <td class="authorization-manager__alias">
              <div class="authorization-manager__alias-layout">
                <div class="authorization-manager__alias-value" :class="{ 'is-editing': isEditing(grant, client) }">
                  <span>{{ client.alias }}</span>
                  <button class="authorization-manager__edit" type="button" :disabled="busy" :aria-label="t('ui.authorization.rename')" @click="editAlias(grant, client)">
                    <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
                      <path fill-rule="evenodd" d="m3.99 16.854-1.314 3.504a.75.75 0 0 0 .966.965l3.503-1.314a3 3 0 0 0 1.068-.687L18.36 9.175s-.354-1.061-1.414-2.122c-1.06-1.06-2.122-1.414-2.122-1.414L4.677 15.786a3 3 0 0 0-.687 1.068zm12.249-12.63 1.383-1.383c.248-.248.579-.406.925-.348.487.08 1.232.322 1.934 1.025.703.703.945 1.447 1.025 1.934.058.346-.1.677-.348.925L19.774 7.76s-.353-1.06-1.414-2.12c-1.06-1.062-2.121-1.415-2.121-1.415z" />
                    </svg>
                  </button>
                </div>
                <form v-if="isEditing(grant, client)" class="authorization-manager__alias-editor" @submit.prevent="saveAlias(grant, client)">
                  <div class="input-wrapper authorization-manager__alias-input">
                    <input ref="aliasInput" v-model="alias" class="no-border" :aria-label="t('ui.authorization.device_alias')" maxlength="64" required @keydown.esc="editing = null" />
                  </div>
                  <InlineEditActions
                    :confirm-label="t('ui.app.text.user_center_nickname_save')"
                    :cancel-label="t('ui.app.text.user_center_nickname_cancel')"
                    @confirm="saveAlias(grant, client)" @cancel="editing = null"
                  />
                </form>
              </div>
            </td>
            <td v-if="index === 0" class="authorization-manager__revoke-cell" :rowspan="grant.clients.length">
              <button
                class="authorization-manager__revoke add-slot-hint-anchor"
                :class="{ 'is-last': !grant.shared && grant.id === ownId && grants.length === 1 }"
                type="button"
                :disabled="busy"
                :data-power-control="grant.shared ? '' : undefined"
                :aria-label="t(grant.shared ? 'ui.authorization.shared_revoke' : 'ui.authorization.revoke')"
                @click="remove(grant)"
              >
                <svg viewBox="0 0 18 18" aria-hidden="true"><path d="M4.6 4.6 13.4 13.4M13.4 4.6 4.6 13.4" /></svg>
                <span v-if="grant.shared" class="exclamation-icon" aria-hidden="true">
                  <svg viewBox="0 0 12 12"><path d="M6 3v3.5M6 9h.01" /></svg>
                </span>
              </button>
            </td>
            <td class="authorization-manager__timestamp authorization-manager__last-active">
              {{ displayTimestamp(client.last_used_at) }}
            </td>
          </tr>
        </tbody>
      </table>
      <div
        v-if="highlightBox"
        class="authorization-manager__highlight jump-highlight-outline"
        :style="highlightBox"
        aria-hidden="true"
      ></div>
    </div>
    <a v-if="grants.some(grant => grant.clients.some(client => client.location))" class="authorization-manager__credit" href="https://db-ip.com" target="_blank" rel="noopener noreferrer">
      {{ t('ui.authorization.location_credit') }}
    </a>
  </section>
</template>

<style scoped>
.authorization-manager { padding: 18px 8px 10px; border: 1px solid var(--border-color); border-radius: 14px; background: var(--bg-card); box-shadow: var(--shadow-card); }
.authorization-manager header { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 14px; }
.authorization-manager header, .authorization-manager__error, .authorization-manager__credit { margin-inline: 10px; }
.authorization-manager h2 { margin: 0; color: var(--text-primary); font-size: 18px; font-weight: 650; line-height: 20px; }
.authorization-manager__issue {
  height: 18px;
  border: 1px solid currentColor;
  border-radius: 5px;
  padding: 0 8px;
  background: transparent;
  color: color-mix(in srgb, var(--accent-green) 72%, var(--text-primary));
  font: inherit;
  font-size: 11px;
  line-height: 16px;
  white-space: nowrap;
  cursor: pointer;
}
.authorization-manager__issue:hover:enabled { background: color-mix(in srgb, currentColor 10%, transparent); }
.authorization-manager__tooltip { white-space: pre-line; }
.authorization-manager__error { color: var(--accent-red); }
.authorization-manager__credit { display: inline-block; margin-top: 8px; color: var(--text-secondary); font-size: 11px; }
.authorization-manager__list {
  --authorization-last-active-width: 104px;
  position: relative;
  overflow-x: auto;
  border: 1px solid var(--border-color);
  border-radius: 9px;
}
.authorization-manager__highlight { position: absolute; z-index: 1; border-width: 1px; border-style: solid; border-radius: 8px; pointer-events: none; }
.authorization-manager table {
  /* 新列单独增加表格总宽，前五列仍使用原来的可见宽度。 */
  width: calc(100% + var(--authorization-last-active-width));
  table-layout: fixed;
  border-collapse: separate;
  border-spacing: 0;
  text-align: left;
}
.authorization-manager__last-active-col { width: var(--authorization-last-active-width); }
.authorization-manager th, .authorization-manager td { padding: 7px clamp(4px, 1vw, 10px); vertical-align: middle; overflow-wrap: anywhere; }
.authorization-manager th { padding-block: 5px; background: color-mix(in srgb, var(--text-primary) 5%, var(--bg-card)); color: var(--text-secondary); font-size: 12px; font-weight: 600; }
.authorization-manager td { color: var(--text-primary); font-size: 11px; }
.authorization-manager tbody tr:first-child > td { border-top: 1px solid var(--border-color); }
.authorization-manager tbody.is-shared {
  --authorization-shared-red: color-mix(in srgb, var(--accent-red) 24%, transparent);
  animation: authorization-row-warning 2s ease-in-out infinite;
}
@keyframes authorization-row-warning {
  0%, 100% { background-color: transparent; }
  35%, 60% { background-color: var(--authorization-shared-red); }
}
.authorization-manager th:first-child { width: 52px; border-start-start-radius: 8px; }
.authorization-manager th:nth-child(2) { width: 80px; }
.authorization-manager th:nth-child(5) { width: 46px; }
.authorization-manager th:last-child { border-start-end-radius: 8px; }
.authorization-manager :is(th:first-child, th:nth-child(5), .authorization-manager__sequence, .authorization-manager__revoke-cell) { padding-inline: 3px; text-align: center; }
.authorization-manager :is(th:nth-child(2), th:nth-child(6), .authorization-manager__timestamp) { padding-inline: 5px; }
.authorization-manager__timestamp { white-space: pre; font-variant-numeric: tabular-nums; }
.authorization-manager tbody tr + tr > :is(.authorization-manager__device, .authorization-manager__alias, .authorization-manager__last-active) { position: relative; }
.authorization-manager tbody tr + tr > :is(.authorization-manager__device, .authorization-manager__alias, .authorization-manager__last-active)::before {
  position: absolute;
  inset-block-start: 0;
  inset-inline: 0;
  border-block-start: 1px solid var(--border-color);
  content: '';
  pointer-events: none;
}
.authorization-manager tbody tr + tr > .authorization-manager__device::before { inset-inline-start: 8px; }
.authorization-manager tbody tr + tr > .authorization-manager__alias::before { inset-inline-end: 8px; }
.authorization-manager tbody tr + tr > .authorization-manager__last-active::before { inset-inline: 5px; }
.authorization-manager small { display: block; margin-top: 3px; color: var(--text-secondary); font-size: 10px; }
.authorization-manager__current { display: table; margin: 3px auto 0; padding: 1px 3px; border: 1px solid var(--accent-gold); border-radius: 4px; background: var(--accent-gold); color: #17120a; font-size: 10px; }
.authorization-manager td.authorization-manager__alias { padding-inline-end: 0; }
.authorization-manager__alias-layout { position: relative; }
.authorization-manager__alias-value { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: center; gap: 2px; line-height: 18px; }
.authorization-manager__alias-value.is-editing { visibility: hidden; }
.authorization-manager__alias-editor { position: absolute; inset: 0; display: flex; align-items: center; gap: 2px; }
.authorization-manager__alias-input { flex: 1; min-width: 0; height: 100%; padding-inline: 4px; }
.authorization-manager__alias-input input.no-border { font-size: 10px; line-height: 1; }
.authorization-manager__alias-editor :deep(.inline-edit-actions) { gap: 0; }
.authorization-manager__alias-editor :deep(.inline-edit-actions__button) { width: 16px; height: 16px; padding: 0; }
.authorization-manager__alias-editor :deep(.inline-edit-actions__button svg) { width: 14px; height: 14px; }
.authorization-manager__edit, .authorization-manager__revoke { display: inline-grid; flex: none; place-items: center; width: 26px; height: 26px; padding: 3px; border: 0; border-radius: 5px; background: transparent; cursor: pointer; }
.authorization-manager__edit { width: 18px; height: 18px; margin-inline-end: -4px; padding: 2px; color: var(--text-secondary); opacity: 0; }
.authorization-manager__alias:hover .authorization-manager__edit, .authorization-manager__edit:focus-visible { opacity: 1; }
.authorization-manager__edit:hover { background: color-mix(in srgb, currentColor 10%, transparent); }
.authorization-manager__edit svg { width: 13px; }
.authorization-manager__revoke > svg { width: 17px; }
.authorization-manager__revoke { color: var(--accent-red); }
.authorization-manager__revoke > svg { transition: transform 120ms ease; }
.authorization-manager__revoke:hover:enabled > svg { transform: scale(1.15); }
.authorization-manager__revoke.is-last { color: var(--text-secondary); }
.authorization-manager__revoke svg path { stroke: currentColor; stroke-width: 2.4; stroke-linecap: round; }
.authorization-manager__revoke .exclamation-icon svg { width: 10px; }
@media (prefers-reduced-motion: reduce) {
  .authorization-manager tbody.is-shared { animation: none; background-color: var(--authorization-shared-red); }
  .authorization-manager__revoke .exclamation-icon { animation: none; }
}
@media (hover: none) { .authorization-manager__edit { opacity: 1; } }
</style>
