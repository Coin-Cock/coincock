<script>
import MarkdownIt from 'markdown-it'

// 发布日志中的原始 HTML 禁用，链接协议由 MarkdownIt 校验。
const markdown = new MarkdownIt({ html: false, breaks: true })
</script>

<script setup>
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

const props = defineProps({
  logs: { type: Object, required: true },
})
const { locale } = useI18n({ useScope: 'global' })
const html = computed(() => markdown.render(props.logs[locale.value === 'zh-MY' ? 'zh-MY' : 'en'] ?? ''))
</script>

<template>
  <div v-if="html" class="release-notes" v-html="html"></div>
  <p v-else class="release-notes release-notes--empty">
    {{ $t('ui.app.text.usage_guide_changelog_empty') }}
  </p>
</template>

<style scoped>
.release-notes {
  width: 100%;
  margin: 0;
  padding-inline-start: 18px;
  color: var(--text-primary);
  font-family: inherit;
  font-size: 13px;
  line-height: 1.8;
  overflow-wrap: anywhere;
}

.release-notes :deep(h1),
.release-notes :deep(h2),
.release-notes :deep(h3) {
  margin: 0.85em 0 0.4em;
  color: var(--text-primary);
}

.release-notes :deep(h1) { font-size: 18px; }
.release-notes :deep(h2) { font-size: 15px; }
.release-notes :deep(ul),
.release-notes :deep(ol) { padding-inline-start: 1.6em; }
.release-notes :deep(ul) { list-style-type: disc; }
.release-notes :deep(ol) { list-style-type: decimal; }
.release-notes :deep(a) { color: var(--accent-gold); text-decoration: underline; }
.release-notes :deep(pre) { overflow: auto; }
.release-notes--empty { color: var(--text-secondary); }
</style>
