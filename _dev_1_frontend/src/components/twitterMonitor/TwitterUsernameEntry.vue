<script setup>
import { ref } from 'vue'
import { tGlobal } from '@/i18n'

const props = defineProps({ label: String, disabled: Boolean })
const emit = defineEmits(['submit'])
const usernameDraft = ref('')

const submit = () => {
  if (props.disabled) return
  const username = usernameDraft.value.trim().replace(/^@+/, '').trim()
  if (!username) {
    window.alert(tGlobal('ui.app.text.twitter_monitor_card_username_required'))
    return
  }
  if (!/^[A-Za-z0-9_]{1,15}$/.test(username)) {
    window.alert(tGlobal('ui.app.text.twitter_monitor_card_username_invalid'))
    return
  }
  emit('submit', username)
}
</script>

<template>
  <div class="twitter-monitor-capture__controls">
    <label class="twitter-monitor-capture__username-shell">
      <span aria-hidden="true">@</span>
      <input
        v-model="usernameDraft"
        type="text"
        autocomplete="off"
        spellcheck="false"
        :placeholder="$t('ui.app.text.twitter_monitor_card_username_placeholder')"
        @keydown.enter.prevent="submit"
      />
    </label>
    <button
      type="button"
      class="twitter-monitor-capture__generate"
      :disabled="disabled"
      @click="submit"
    >
      {{ label }}
    </button>
  </div>
</template>

