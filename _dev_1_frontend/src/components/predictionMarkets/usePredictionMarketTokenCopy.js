import { tGlobal } from '@/i18n'
import { useToast } from '@/composables/shared/useToast'

export const resolvePredictionMarketTokenId = (source) => {
  if (typeof source === 'string' || typeof source === 'number') {
    return String(source || '').trim()
  }
  return String(
    source?.tokenId ||
      source?.token_id ||
      source?.rawAssetId ||
      source?.raw_asset_id ||
      source?.selectedTokenId ||
      source?.selected_token_id ||
      source?.symbol ||
      '',
  ).trim()
}

export const usePredictionMarketTokenCopy = () => {
  const { addToast } = useToast()

  const copyPredictionMarketTokenId = async (source) => {
    const tokenId = resolvePredictionMarketTokenId(source)
    if (!tokenId) return false
    try {
      if (!navigator?.clipboard?.writeText) throw new Error()
      await navigator.clipboard.writeText(tokenId)
      addToast({
        title: tGlobal('ui.app.text.position_stats_token_id_copied_title'),
        message: '',
        type: 'success',
        size: 'small',
        force: true,
      })
      return true
    } catch {
      addToast({
        title: tGlobal('ui.app.text.position_stats_token_id_copy_failed_title'),
        type: 'error',
        size: 'small',
      })
      return false
    }
  }

  return {
    copyPredictionMarketTokenId,
    resolvePredictionMarketTokenId,
  }
}
