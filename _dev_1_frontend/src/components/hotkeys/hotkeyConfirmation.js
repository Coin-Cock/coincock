import { tGlobal } from '@/i18n'
import { buildTaskOrderConfirmation } from '@/components/strategies/registry/taskOrderConfirmation'
import { HOTKEY_PAGES } from './hotkeyPages'

export const buildHotkeyExecutionConfirmation = (item) => {
  let detail
  if (item.type === 'task') {
    detail = buildTaskOrderConfirmation(item.task)
  } else {
    const page = HOTKEY_PAGES.find((target) => target.value === item.page)
    if (!page) throw new Error('unknown_page')
    const target = page.parentKey
      ? tGlobal('ui.hotkeys.page_path', {
          page: tGlobal(page.parentKey),
          section: tGlobal(page.labelKey),
        })
      : tGlobal(page.labelKey)
    detail = tGlobal('ui.hotkeys.execute_page_detail', { page: target })
  }
  return [tGlobal('ui.hotkeys.execute_confirm', { name: item.name }), '', detail].join('\n')
}
