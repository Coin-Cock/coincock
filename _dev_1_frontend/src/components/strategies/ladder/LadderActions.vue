<script setup>
import { ref } from 'vue'
import api from '@/services/api/client'
import { ladderText as text } from './useLadderForm'
const props = defineProps({ task: { type: Object, required: true } })
const busy = ref(false)
const finish = async () => {
  if (busy.value || !confirm(text('finish_confirm'))) return
  busy.value = true
  try { await api.post(`/tasks/${props.task.task_id}/ladder/finalize`) }
  catch { alert(text('finish_failed')); busy.value = false }
}
</script>
<template>
  <button v-if="task.strategy_name === 'ladder' && ['WAITING', 'RUNNING'].includes(task.status)" class="force-trigger-btn" :disabled="busy" @click.stop="finish">{{ text('finish') }}</button>
</template>
