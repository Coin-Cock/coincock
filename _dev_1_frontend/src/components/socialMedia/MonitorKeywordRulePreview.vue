<script setup>
import { computed } from 'vue'
import { buildKeywordRule, keywordRuleFields } from './socialMonitorKeywordRules.js'

const props = defineProps({
  blacklist: { type: Array, default: () => [] },
  whitelist: { type: Array, default: () => [] },
  blacklistText: { type: String, default: '' },
  whitelistText: { type: String, default: '' },
  compactTitle: Boolean,
  literalPlus: Boolean,
})

const rule = computed(() => buildKeywordRule(
  [...keywordRuleFields(props.blacklistText), ...props.blacklist],
  [...keywordRuleFields(props.whitelistText), ...props.whitelist],
  !props.literalPlus,
))
</script>

<template>
  <div class="monitor-keyword-rule-preview">
    <span class="monitor-keyword-rule-preview__label">
      {{ $t(compactTitle
        ? 'ui.app.text.social_monitor_keyword_rule_short_title'
        : 'ui.app.text.social_monitor_keyword_rule_preview') }}
    </span>
    <code v-if="rule.tokens.length" class="rule-expression">
      <span
        v-for="(token, index) in rule.tokens"
        :key="index"
        :class="token.operator ? 'rule-expression__operator' : 'rule-expression__term'"
      >{{ token.text }}</span>
    </code>
    <span v-else :class="{ 'is-invalid': rule.invalid }">
      {{ $t(rule.invalid
        ? 'ui.app.text.social_monitor_keyword_rule_invalid'
        : 'ui.app.text.social_monitor_keyword_rule_unrestricted') }}
    </span>
  </div>
</template>

<style scoped>
.monitor-keyword-rule-preview {
  display: grid;
  gap: 6px;
  min-width: 0;
  padding: 8px 10px;
  border: 1px solid var(--border-color);
  border-radius: 6px;
  background: var(--bg-input);
  color: var(--text-secondary);
  font-size: 12px;
}

.monitor-keyword-rule-preview__label {
  color: var(--text-primary);
  font-weight: 600;
}

.monitor-keyword-rule-preview .rule-expression {
  max-block-size: 12rem;
  overflow-y: auto;
}

.monitor-keyword-rule-preview .is-invalid { color: var(--accent-red); }
</style>
