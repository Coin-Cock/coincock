import api from '@/services/api/client'
import { tGlobal } from '@/i18n'
import { useCloseTranscriptionPlanPreference } from '@/composables/user/useCloseTranscriptionPlanPreference'

export async function requestTerminalCloseTranscription(planId, executionMode) {
  const { closeTranscriptionPlanPreference } = useCloseTranscriptionPlanPreference()
  const targetPlanType = closeTranscriptionPlanPreference.value
  const url = `/plans/${planId}/terminal-close-transcription`
  const preview = await api.get(url)
  const mergePositions = preview.data.hasMergeableGroups === true && confirm(
    tGlobal('plan.plan_terminal_close_transcription.dialog.merge_positions_confirm'),
  )
  return api.post(url, { executionMode, targetPlanType, mergePositions })
}
