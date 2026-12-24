<script setup>
import { ref } from 'vue'
import api from '@/services/api/client'
import RefreshBtn from '@/components/shared/RefreshBtn.vue'
import { SlotIconCopy } from '@/components/plans/base/Base_PlanSlot.vue'
import { webhookText } from '@/components/strategies/alert/objects/webhook/webhookDisplay'

const props = defineProps({ taskId: { type: String, required: true } })
const busy = ref(false)

const endpoint = (action) => `/alerts/webhook/${encodeURIComponent(props.taskId)}/${action}`

const copy = async () => {
  if (busy.value) return
  busy.value = true
  try {
    const clipboard = navigator.clipboard
    if (!clipboard) throw new Error()
    const url = api.get(endpoint('link')).then(({ data }) => data.url)
    if (clipboard.write && typeof ClipboardItem === 'function') {
      const content = url.then(value => new Blob([value], { type: 'text/plain' }))
      void content.catch(() => {})
      try {
        await clipboard.write([new ClipboardItem({ 'text/plain': content })])
      } catch {
        await clipboard.writeText(await url)
      }
    } else {
      await clipboard.writeText(await url)
    }
  } catch (error) {
    alert(webhookText(error.response?.status === 404 ? 'link_unavailable' : 'copy_failed'))
  } finally {
    busy.value = false
  }
}

const rotate = async () => {
  if (busy.value || !window.confirm(webhookText('rotate_url_confirm'))) return
  busy.value = true
  try {
    await api.post(endpoint('rotate'))
    alert(webhookText('rotate_url_done'))
  } catch (error) {
    alert(webhookText(error.response?.status === 404 ? 'link_unavailable' : 'rotate_url_failed'))
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <button type="button" class="task-detail-alert__link-caption" :disabled="busy" @click.stop="copy">
    {{ webhookText('hidden_link_copy') }}
  </button>
  <button type="button" class="task-detail-alert__copy-btn copy-press-feedback"
    :title="webhookText('copy_url')" :aria-label="webhookText('copy_url')" :disabled="busy"
    @click.stop="copy">
    <SlotIconCopy />
  </button>
  <button type="button" class="task-detail-alert__copy-btn"
    :title="webhookText('rotate_url')" :aria-label="webhookText('rotate_url')" :disabled="busy"
    @click.stop="rotate">
    <RefreshBtn inline :title="webhookText('rotate_url')" />
  </button>
</template>

<style scoped>
.task-detail-alert__link-caption {
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--text-secondary);
  font: inherit;
  cursor: pointer;
}
.task-detail-alert__link-caption:hover {
  color: var(--accent-gold);
}
</style>
