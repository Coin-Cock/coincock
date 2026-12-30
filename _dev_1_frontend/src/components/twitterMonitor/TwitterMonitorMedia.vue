<script setup>
import { onMounted, onUnmounted, ref } from 'vue'
import { fetchTwitterMonitorMedia } from './twitterMonitorTaskService'
import { tGlobal } from '@/i18n'

const props = defineProps({
  recordId: { type: String, required: true },
  index: { type: Number, required: true },
  item: { type: Object, required: true },
  avatar: Boolean,
})

const button = ref(null)
const preview = ref('')
const unavailable = ref(false)
const downloading = ref(false)
const controller = new AbortController()
let observer

const loadPreview = async () => {
  observer.disconnect()
  try {
    const blob = await fetchTwitterMonitorMedia(props.recordId, props.index, true, controller.signal)
    if (!controller.signal.aborted) preview.value = URL.createObjectURL(blob)
  } catch {
    unavailable.value = true
  }
}

onMounted(() => {
  if (!props.item.twitter_has_preview) return
  observer = new IntersectionObserver(([entry]) => {
    if (entry.isIntersecting) loadPreview()
  }, { rootMargin: '200px' })
  observer.observe(button.value)
})

onUnmounted(() => {
  observer?.disconnect()
  controller.abort()
  if (preview.value) URL.revokeObjectURL(preview.value)
})

const download = async () => {
  if (downloading.value) return
  downloading.value = true
  try {
    const blob = await fetchTwitterMonitorMedia(props.recordId, props.index, false, controller.signal)
    if (controller.signal.aborted) return
    const link = document.createElement('a')
    link.href = URL.createObjectURL(blob)
    link.download = props.item.twitter_media_file_name
    link.click()
    setTimeout(() => URL.revokeObjectURL(link.href), 30000)
  } catch {
    if (!controller.signal.aborted) window.alert(tGlobal('ui.app.text.twitter_monitor_media_download_failed'))
  } finally {
    downloading.value = false
  }
}
</script>

<template>
  <button
    ref="button"
    type="button"
    class="twitter-media"
    :class="{ avatar }"
    :disabled="downloading"
    :aria-label="$t('ui.app.text.twitter_monitor_media_download')"
    :title="$t('ui.app.text.twitter_monitor_media_download')"
    @click="download"
  >
    <img v-if="preview && !unavailable" :src="preview" alt="" @error="unavailable = true" />
    <span v-else>{{ $t('ui.app.text.twitter_monitor_media_download') }}</span>
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path d="M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5" />
    </svg>
  </button>
</template>

<style scoped>
.twitter-media {
  position: relative;
  display: flex;
  align-items: center;
  max-width: 100%;
  min-height: 44px;
  padding: 0;
  overflow: hidden;
  border: 0;
  border-radius: 12px;
  background: var(--bg-input);
  color: var(--text-primary);
  cursor: pointer;
}
.twitter-media span { padding: 10px 44px 10px 12px; }
.twitter-media img { display: block; max-width: min(100%, 420px); max-height: 220px; }
.twitter-media.avatar img { width: 112px; }
.twitter-media svg {
  position: absolute;
  bottom: 7px;
  right: 7px;
  width: 28px;
  height: 28px;
  box-sizing: border-box;
  border-radius: 50%;
  padding: 6px;
  background: rgb(0 0 0 / 60%);
  fill: none;
  stroke: white;
  stroke-width: 1.8;
  stroke-linecap: round;
  stroke-linejoin: round;
}
.twitter-media:hover svg { color: var(--accent-gold); stroke: currentColor; }
.twitter-media:disabled { opacity: 0.65; cursor: progress; }
</style>
