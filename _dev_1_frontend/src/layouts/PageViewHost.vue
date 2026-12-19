<script setup>
import { onErrorCaptured, provide } from 'vue'
import { createPageRefreshScope, PAGE_REFRESH_SCOPE } from '@/composables/app/usePageRefresh'

const props = defineProps({
  view: { type: [Object, Function], required: true },
  refreshing: { type: Boolean, default: false },
  revision: { type: Number, required: true },
})
const emit = defineEmits(['ready'])
const scope = createPageRefreshScope(props.refreshing)
provide(PAGE_REFRESH_SCOPE, scope)
let completed = false

onErrorCaptured((error) => {
  if (scope.isRefreshing()) {
    scope.fail(error)
    return false
  }
})

const handleResolved = async () => {
  if (completed) return
  completed = true
  const error = await scope.finish()
  emit('ready', { revision: props.revision, error })
}
</script>

<template>
  <Suspense @resolve="handleResolved">
    <KeepAlive>
      <component :is="view" />
    </KeepAlive>
    <template #fallback>
      <div class="page-loading" role="status" :aria-label="$t('ui.app.text.page_loading')">
        <span class="page-loading__anchor" aria-hidden="true">
          <span class="page-loading__text">{{ $t('ui.app.text.page_loading') }}</span>
          <span class="page-loading__dots">{{ $t('ui.app.text.page_loading_dots') }}</span>
        </span>
      </div>
    </template>
  </Suspense>
</template>

<style scoped>
.page-loading {
  --loading-outline: color-mix(in srgb, var(--text-primary) 30%, var(--bg-body));
  --loading-highlight: rgb(255 255 255 / 55%);
  --loading-shadow: rgb(46 60 80 / 12%);
  display: grid;
  place-items: center;
  min-height: calc(100svh - var(--app-shell-bottom-bar-height) - 20px);
  padding: 32px 0;
}

:global([data-theme='dark'] .page-loading),
:global([data-theme='hyperliquid'] .page-loading) {
  --loading-highlight: rgb(227 238 255 / 12%);
  --loading-shadow: rgb(0 0 0 / 30%);
}

.page-loading__anchor {
  position: relative;
  font-size: clamp(48px, 6vw, 88px);
  line-height: 1.4;
  white-space: nowrap;
}

.page-loading__text {
  display: block;
  font-family: 'STCaiyun', 'SourceHanSans', sans-serif;
  font-weight: 900;
  letter-spacing: 0.12em;
  /* 抵消末字的字距，让文字本身保持居中。 */
  margin-right: -0.12em;
  color: transparent;
  -webkit-text-stroke: 0.85px var(--loading-outline);
  filter:
    drop-shadow(-0.4px -0.5px 0 var(--loading-highlight))
    drop-shadow(0.6px 0.8px 0.5px var(--loading-shadow));
}

.page-loading__dots {
  position: absolute;
  left: calc(100% + 0.12em);
  bottom: 0;
  width: 3ch;
  color: var(--loading-outline);
  font-family: Consolas, monospace;
  font-weight: 700;
  animation: page-loading-dots 1.5s steps(1, end) infinite;
}

@keyframes page-loading-dots {
  0%, 100% { clip-path: inset(0 2ch 0 0); }
  33.333% { clip-path: inset(0 1ch 0 0); }
  66.666% { clip-path: inset(0); }
}

@media (prefers-reduced-motion: reduce) {
  .page-loading__dots {
    animation: none;
  }
}
</style>
