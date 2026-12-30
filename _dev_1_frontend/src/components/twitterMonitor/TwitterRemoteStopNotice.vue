<script setup>
import { ref, watch } from 'vue'

const props = defineProps({ pending: Boolean })
const visible = ref(false)
const noticeDelayMs = 6000

watch(() => props.pending, (pending, _, onCleanup) => {
  if (!pending) {
    visible.value = false
    return
  }
  const timer = window.setTimeout(() => { visible.value = true }, noticeDelayMs)
  onCleanup(() => window.clearTimeout(timer))
}, { immediate: true, flush: 'sync' })
</script>

<template>
  <p v-if="visible" class="twitter-remote-stop-note" role="status">
    {{ $t('ui.app.text.twitter_monitor_remote_stop_pending_hint') }}
  </p>
</template>

<style scoped>
.twitter-remote-stop-note {
  margin: 0;
  color: var(--accent-red);
  font-size: 11px;
  line-height: 1.5;
}
</style>
