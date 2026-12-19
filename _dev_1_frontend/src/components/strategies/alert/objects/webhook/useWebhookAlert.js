import { computed, onActivated, onBeforeUnmount, onDeactivated, onMounted, ref, watch } from 'vue'
import api, { releaseWebhookReservation } from '@/services/api/client'
import { webhookAliasError, webhookText } from './webhookDisplay'
import { alertSubmitBlockReason } from '@/utils/submitValidation'

export function useWebhookAlert(props, emit, form) {
  const alias = ref('')
  const reservation = ref(null)
  const loading = ref(false)
  const portConflict = ref(false)
  const dots = ref('.')
  let key = crypto.randomUUID()
  const reservationKeys = new Set([key])
  let active = true
  let deadlineTimer
  let dotsTimer
  let generation = 0
  let embeddedSubmitted = false

  const clearLink = () => {
    clearTimeout(deadlineTimer)
    reservation.value = null
  }
  const releaseKey = (owner, keepalive = false) => {
    reservationKeys.delete(owner)
    return releaseWebhookReservation(owner, keepalive).catch(() => {})
  }
  const leave = () => {
    active = false
    generation += 1
    if (!embeddedSubmitted) {
      for (const owner of reservationKeys) releaseKey(owner, true)
    }
    clearLink()
    loading.value = false
    portConflict.value = false
    clearInterval(dotsTimer)
  }
  const refresh = async () => {
    if (loading.value || props.isSubmitting) return
    active = true
    embeddedSubmitted = false
    const previousKey = key
    key = crypto.randomUUID()
    const owner = key
    reservationKeys.add(owner)
    const current = ++generation
    clearLink()
    loading.value = true
    portConflict.value = false
    dots.value = '.'
    const currentDotsTimer = setInterval(() => {
      dots.value = dots.value.length === 3 ? '.' : `${dots.value}.`
    }, 350)
    dotsTimer = currentDotsTimer
    try {
      const source = props.presetParams || {}
      const taskId = props.mode === 'EMBEDDED' ? source.task_id : undefined
      const { data } = await api.post('/alerts/webhook/reserve', {
        key: owner, previous_key: previousKey, task_id: taskId,
      })
      reservationKeys.delete(previousKey)
      if (!active || current !== generation) {
        await releaseKey(owner)
        return
      }
      reservation.value = data
      deadlineTimer = setTimeout(() => {
        clearLink()
        releaseKey(owner)
      }, Math.max(0, data.expires_at * 1000 - Date.now()))
    } catch (error) {
      await releaseKey(owner)
      await releaseKey(previousKey)
      if (active && current === generation) {
        const code = error.response?.data?.detail?.code
        if (code === 'WEBHOOK_PORT_443_IN_USE') {
          portConflict.value = true
        } else {
          alert(webhookText(code === 'WEBHOOK_PUBLIC_IP_UNAVAILABLE' ? 'public_ip_unavailable' : 'link_failed'))
        }
      }
    } finally {
      if (current === generation) loading.value = false
      clearInterval(currentDotsTimer)
    }
  }
  const activateLink = async () => {
    if (loading.value) return
    if (!reservation.value) return refresh()
    try {
      await navigator.clipboard.writeText(reservation.value.url)
    } catch {
      alert(webhookText('copy_failed'))
    }
  }
  const blockedReason = computed(() => {
    if (portConflict.value) return webhookText('port_443_in_use')
    const aliasError = webhookAliasError(alias.value)
    if (aliasError) return aliasError
    if (form.alertTriggerCountReason) return form.alertTriggerCountReason
    if (!reservation.value) return webhookText('url_required')
    if (form.triggerFreq === '' || !Number.isFinite(Number(form.triggerFreq)) || Number(form.triggerFreq) < 0) {
      return webhookText('invalid_cooldown')
    }
    if (form.expiry === 'CUSTOM' && (
      !Number.isFinite(Date.parse(form.expiryTimeISO)) || Date.parse(form.expiryTimeISO) <= Date.now()
    )) return webhookText('invalid_expiry')
    return ''
  })
  const submit = () => {
    if (alertSubmitBlockReason(blockedReason.value) || props.isSubmitting) return
    if (Date.now() >= reservation.value.expires_at * 1000) {
      clearLink()
      return alertSubmitBlockReason(webhookText('reservation_expired'))
    }
    embeddedSubmitted = props.mode === 'EMBEDDED'
    emit('submitTask', {
      strategy_name: 'alert', alertMode: 'WEBHOOK', symbol: '',
      taskAlias: alias.value.trim(), requested_task_id: reservation.value.task_id,
      webhookReservationKey: key, webhookUrl: reservation.value.url,
      triggerFreq: form.alertEffectiveIsOnce ? 0 : Number(form.triggerFreq),
      isOnce: form.alertEffectiveIsOnce, triggerCondition: '>=', triggerPrice: '0',
      feedMode: 'NONE', feed_mode: 'NONE', marketFeedMode: 'NONE', market_feed_mode: 'NONE',
      expiry: form.expiry, expiryTimeISO: form.expiry === 'CUSTOM' ? form.expiryTimeISO : undefined,
      enableAudio: form.enableAudio, enableNotify: form.enableNotify, audioFile: form.selectedAudio,
    })
  }
  const onSubmitSuccess = () => {
    clearLink()
    reservationKeys.delete(key)
    key = crypto.randomUUID()
  }
  watch(() => props.presetData || props.presetParams, raw => {
    const data = raw ? { ...raw, ...raw.params, ...raw.args } : null
    if (data?.alertMode === 'WEBHOOK') alias.value = data.taskAlias || ''
  }, { immediate: true })
  onMounted(() => {
    window.addEventListener('pagehide', leave)
    window.addEventListener('beforeunload', leave)
  })
  onBeforeUnmount(() => {
    leave()
    window.removeEventListener('pagehide', leave)
    window.removeEventListener('beforeunload', leave)
  })
  onDeactivated(leave)
  onActivated(() => { active = true })
  return { alias, reservation, loading, portConflict, dots, refresh, activateLink, blockedReason, submit, onSubmitSuccess }
}
