<!-- src/components/plans/PlanSettingsModal.vue -->
<script setup>
import { tGlobal } from '@/i18n'
import { ref, watch, computed } from 'vue'
import api from '@/services/api/client'
import { confirmCpmPnlSpotCosts, cpmSpotCostErrorMessage } from '../slots/cpmSpotCost'
import FloatingTooltip from '@/components/shared/FloatingTooltip.vue'
import { usePlanStore } from '@/composables/plan/usePlanStore'
import { TRAY_FIELD, TRAY_KIND } from '@/composables/plan/usePlanStore'
import { SettingsSaveFooter, clonePlan, useSettingsSaveFlow } from '../base/Base_PlanSettings.vue'

// ===== Module: cpmSettings =====
// ===== Inputs =====
const props = defineProps({
  plan: { type: Object, required: true },
  liveParams: { type: Object, default: null },
  liveTask: { type: Object, default: null },
  globalTasks: { type: Object, default: () => ({}) }, // 用于公式验证时识别已派发的警报
})

// ===== Outputs =====
const emit = defineEmits(['close'])

const { localPlans } = usePlanStore()
const saveFlow = useSettingsSaveFlow(props, localPlans, emit)
const checkingSpotCosts = ref(false)
const isSaveDisabled = computed(() => saveFlow.isTerminal.value || checkingSpotCosts.value)

const localPlan = ref(clonePlan(props.plan))
// CPM 专属状态
const cpmTriggerType = ref('PNL')
// 分离符号和绝对值，解决输入时符号被重置的问题
const pnlSign = ref('+')
const pnlAbsVal = ref('')

const cpmFormulaInput = ref('')
const cpmFormulaConfirmed = ref(false)
const formulaInputRef = ref(null)
const cpmPositionPollSmart = ref(true)
const cpmPositionPollSecondsInput = ref('')

const formulaParserError = ref(false)
const formulaParserMsg = ref('')
const CPM_ALERT_TRAY_START_INDEX = 1
const CPM_POSITION_POLL_MAX_SECONDS = 3600

const cpmSettingsGetAlertTaskIndex = (task, fallback = Number.NaN) => {
  const localIdx = Number.parseInt(task?.params?.[TRAY_FIELD.taskIndex], 10)
  if (Number.isFinite(localIdx)) return localIdx

  const taskId = task?.task_id
  const remoteIdx = Number.parseInt(props.globalTasks?.[taskId]?.params?.[TRAY_FIELD.taskIndex], 10)
  if (Number.isFinite(remoteIdx)) return remoteIdx

  return fallback
}

const cpmSettingsCollectAlertTrayIndices = () => {
  const indices = new Set()

  const collectFromSlot = (slot) => {
    if (!slot || Number.parseInt(slot.index, 10) !== 0 || !Array.isArray(slot.tasks)) return
    slot.tasks.forEach((task, visualIndex) => {
      const idx = cpmSettingsGetAlertTaskIndex(task, CPM_ALERT_TRAY_START_INDEX + visualIndex)
      if (Number.isFinite(idx) && idx > 0) indices.add(idx)
    })
  }

  collectFromSlot(localPlan.value?.slots?.find((s) => Number.parseInt(s.index, 10) === 0))
  collectFromSlot(props.plan?.slots?.find((s) => Number.parseInt(s.index, 10) === 0))

  const remoteTrays = props.liveTask?.plan_state?.tr
  if (Array.isArray(remoteTrays)) {
    remoteTrays.forEach((tray) => {
      const s = Number.parseInt(tray?.s, 10)
      const i = Number.parseInt(tray?.i, 10)
      const k = String(tray?.k || '')
      if ((s === 0 || k === TRAY_KIND.CPM_ALERT) && Number.isFinite(i) && i > 0) {
        indices.add(i)
      }
    })
  }

  // 默认清理当前 CPM 警报组的首个占位
  if (indices.size === 0) {
    indices.add(CPM_ALERT_TRAY_START_INDEX)
  }

  return [...indices].sort((a, b) => a - b)
}

const cpmSettingsNormalizeFormulaInput = (value) =>
  String(value ?? '')
    .replace(/（/g, '(')
    .replace(/）/g, ')')
    .replace(/！/g, '!')

const CPM_SETTINGS_FORMULA_PATTERN = /^(?:\s*(?:\d+|&&|\|\||!|\(|\))\s*)+$/

const cpmSettingsBuildFormulaEvalExpression = (formulaStr, substituteValue = 'true') =>
  cpmSettingsNormalizeFormulaInput(formulaStr).replace(/\b\d+\b/g, ` ${substituteValue} `)

// 辅助函数：解析公式 (前端 JS 版本)
const cpmSettingsParseFrontendFormula = (formula_str, alert_children) => {
  let cleaned_formula = cpmSettingsNormalizeFormulaInput(formula_str).trim()
  if (!cleaned_formula)
    return { valid: false, msg: tGlobal('plan.plan_settings_cpm.text.formula_cannot_empty') }

  if (!CPM_SETTINGS_FORMULA_PATTERN.test(cleaned_formula)) {
    return {
      valid: false,
      msg: tGlobal(
        'plan.plan_settings_cpm.text.formula_contains_invalid_characters_duplicate_operators',
      ),
    }
  }

  let paren_count = 0
  for (const char of cleaned_formula) {
    if (char === '(') paren_count++
    else if (char === ')') paren_count--
    if (paren_count < 0)
      return {
        valid: false,
        msg: tGlobal('plan.plan_settings_cpm.text.bracket_mismatch_extra_right_bracket'),
      }
  }
  if (paren_count !== 0)
    return {
      valid: false,
      msg: tGlobal('plan.plan_settings_cpm.text.bracket_mismatch_missing_closing_bracket'),
    }

  const nums_in_formula = [...new Set((cleaned_formula.match(/\d+/g) || []).map(Number))].sort(
    (a, b) => a - b,
  )

  if (nums_in_formula.length === 0) {
    return {
      valid: false,
      msg: tGlobal('plan.plan_settings_cpm.text.formula_not_include_alarm_numbers_eg_1_2'),
    }
  }

  const available_alert_indices = Object.keys(alert_children)
    .map(Number)
    .sort((a, b) => a - b)
  for (const num of nums_in_formula) {
    if (!available_alert_indices.includes(num)) {
      return {
        valid: false,
        msg: tGlobal(
          'plan.plan_settings_cpm.text.corresponding_alarm_task_alarm_number_param0_not_found',
          { p0: num },
        ),
      }
    }
  }

  try {
    const eval_expr = cpmSettingsBuildFormulaEvalExpression(cleaned_formula)
    const eval_result = new Function(`return (${eval_expr});`)()
    if (typeof eval_result !== 'boolean') throw new Error('invalid_formula_result')
  } catch {
    return {
      valid: false,
      msg: tGlobal(
        'plan.plan_settings_cpm.text.formula_contains_invalid_characters_duplicate_operators',
      ),
    }
  }

  let interpretation = tGlobal('plan.plan_settings_cpm.text.interpretation')
  let desc_template = cleaned_formula
    .replace(/&&/g, tGlobal('plan.plan_settings_cpm.text.and'))
    .replace(/\|\|/g, tGlobal('plan.plan_settings_cpm.text.or'))
  for (let i = 0; i < nums_in_formula.length; i++) {
    const num = nums_in_formula[i]
    desc_template = desc_template.replace(
      new RegExp(`\\b${num}\\b`, 'g'),
      tGlobal('plan.plan_settings_cpm.text.alert_param0_triggered', { p0: num }),
    )
  }
  interpretation += desc_template

  return {
    valid: true,
    msg: tGlobal('plan.plan_settings_cpm.text.formula_format_correct'),
    interpretation: interpretation,
  }
}

const cpmAlertChildren = computed(() => {
  if (props.plan.type !== 'plan_both_CPM') return {}

  const alerts = {}
  const planId = props.plan.plan_id

  // 1. [核心修复] 从 globalTasks 中查找已派发的警报任务
  // 后端通过 parent_id + tray meta(_si/_ti/_tk) 识别警报任务
  for (const task of Object.values(props.globalTasks || {})) {
    if (
      task.parent_id === planId &&
      task.strategy_name === 'alert' &&
      task.params?._tk === TRAY_KIND.CPM_ALERT &&
      !['CANCELLED', 'FAILED'].includes(task.status) // 排除已取消的警报，防止公式引用空槽位
    ) {
      const idx = cpmSettingsGetAlertTaskIndex(task, Number.NaN)
      if (!isNaN(idx) && idx > 0) {
        alerts[idx] = task
      }
    }
  }

  // 2. 读取本地 Slot 0 中的任务作为补充 (用于尚未派发到后端的警报)
  // 使用 localPlan.value.slots 而不是 props.plan.slots
  // 因为模态框内部的修改（如切换触发类型时动态添加 Slot 0）可能还没同步到 props.plan
  const localSlot = localPlan.value.slots?.find((s) => s.index === 0)
  if (localSlot && localSlot.tasks) {
    localSlot.tasks.forEach((task, idx) => {
      const trayIdx = cpmSettingsGetAlertTaskIndex(task, CPM_ALERT_TRAY_START_INDEX + idx)
      // 如果 globalTasks 里还没有这个序号对应的警报，用本地的补上
      if (!alerts[trayIdx] && task && !task.isPlaceholder && trayIdx > 0) {
        alerts[trayIdx] = task
      }
    })
  }

  return alerts
})

const cpmFormulaInterpretation = computed(() => {
  if (cpmTriggerType.value !== 'FORMULA' || !cpmFormulaInput.value)
    return tGlobal('plan.plan_settings_cpm.text.enter_alert_formula_above')
  const result = cpmSettingsParseFrontendFormula(cpmFormulaInput.value, cpmAlertChildren.value)
  if (result.valid) {
    return result.interpretation
  }
  return tGlobal('plan.plan_settings_cpm.text.formula_format_error_param0', { p0: result.msg })
})

const cpmFormulaPlaceholder = computed(
  () => `${tGlobal('plan.plan_settings_cpm.placeholder.example_prefix')}!(1||2)&&3`,
)

const cpmSettingsToBool = (value, fallback = true) => {
  if (value === undefined || value === null) return fallback
  if (typeof value === 'boolean') return value
  if (typeof value === 'number') return value !== 0
  const text = String(value).trim().toLowerCase()
  if (['true', '1', 'yes', 'y', 'on'].includes(text)) return true
  if (['false', '0', 'no', 'n', 'off'].includes(text)) return false
  return fallback
}

const cpmSettingsParsePollSeconds = (rawValue) => {
  const text = String(rawValue ?? '').trim()
  if (!text) return null
  if (!/^\d+(\.\d+)?$/.test(text)) return null
  const value = Number(text)
  if (!Number.isFinite(value) || value <= 0 || value > CPM_POSITION_POLL_MAX_SECONDS) return null
  if (Math.abs(value * 10 - Math.round(value * 10)) > 1e-8) return null
  return Number(value.toFixed(1))
}

const cpmSettingsFormatPollSeconds = (value, fallback = 1.0) => {
  const num = Number(value)
  if (!Number.isFinite(num) || num <= 0) return Number(fallback).toFixed(1)
  return num.toFixed(1)
}

const cpmSettingsGetParamValue = (key) => {
  const sources = [props.liveTask?.params, props.liveParams, props.plan?.params]
  for (const src of sources) {
    if (src && Object.prototype.hasOwnProperty.call(src, key)) {
      return src[key]
    }
  }
  return undefined
}

const cpmPositionPollRealtimeSeconds = computed(() => {
  const statsVal = cpmSettingsParsePollSeconds(
    props.liveTask?.realtime_stats?.position_poll_interval,
  )
  if (statsVal !== null) return statsVal
  const stateVal = cpmSettingsParsePollSeconds(props.liveTask?.plan_state?.position_poll_interval)
  if (stateVal !== null) return stateVal
  const paramsVal = cpmSettingsParsePollSeconds(
    props.liveTask?.params?.cpmPositionPollSeconds ??
      props.liveParams?.cpmPositionPollSeconds ??
      props.plan?.params?.cpmPositionPollSeconds,
  )
  if (paramsVal !== null) return paramsVal
  return 1.0
})

const cpmPositionPollSmartPlaceholder = computed(() =>
  tGlobal('plan.plan_settings_cpm.placeholder.current_param0s_once', {
    p0: cpmSettingsFormatPollSeconds(cpmPositionPollRealtimeSeconds.value),
  }),
)

const cpmSettingsHandlePollSecondsKeydown = (e) => {
  if (['e', 'E', '+', '-'].includes(e.key)) e.preventDefault()
}

const cpmSettingsNormalizePollSecondsInput = () => {
  const parsed = cpmSettingsParsePollSeconds(cpmPositionPollSecondsInput.value)
  if (parsed !== null) cpmPositionPollSecondsInput.value = cpmSettingsFormatPollSeconds(parsed)
}

const cpmSettingsHandlePollSecondsInput = (event) => {
  cpmPositionPollSecondsInput.value = event?.target?.value ?? ''
}

const cpmSettingsInitData = () => {
  if (!props.plan) return
  localPlan.value = clonePlan(props.plan)

  if (props.plan.type === 'plan_both_CPM') {
    const triggerTypeRaw = cpmSettingsGetParamValue('cpmTriggerType')
    cpmTriggerType.value = String(triggerTypeRaw || 'PNL').toUpperCase()

    // 解析 TriggerValue 到 符号 + 绝对值
    const rawVal = parseFloat(cpmSettingsGetParamValue('cpmTriggerValue') || 0)
    if (rawVal < 0) {
      pnlSign.value = '-'
      pnlAbsVal.value = Math.abs(rawVal)
    } else {
      pnlSign.value = '+'
      pnlAbsVal.value = rawVal === 0 ? '' : rawVal
    }

    cpmFormulaInput.value = cpmSettingsGetParamValue('cpmFormula') || ''
    cpmFormulaConfirmed.value = props.liveTask?.plan_state?.formula_confirmed === true
    cpmPositionPollSmart.value = cpmSettingsToBool(cpmSettingsGetParamValue('cpmPositionPollSmart'), true)
    const parsedPollSeconds = cpmSettingsParsePollSeconds(
      cpmSettingsGetParamValue('cpmPositionPollSeconds'),
    )
    cpmPositionPollSecondsInput.value =
      parsedPollSeconds !== null ? cpmSettingsFormatPollSeconds(parsedPollSeconds) : ''
  }
}

cpmSettingsInitData()

const cpmSettingsConfirmFormula = () => {
  const result = cpmSettingsParseFrontendFormula(cpmFormulaInput.value, cpmAlertChildren.value)
  if (!result.valid) {
    formulaParserError.value = true
    formulaParserMsg.value = result.msg
    cpmFormulaConfirmed.value = false
    return
  }
  formulaParserError.value = false
  formulaParserMsg.value = tGlobal('plan.plan_settings_cpm.text.formula_verification_successful')
  cpmFormulaConfirmed.value = true
}

watch(cpmFormulaInput, () => {
  cpmFormulaConfirmed.value = false
  formulaParserError.value = false
  formulaParserMsg.value = ''
})

let skipNextTriggerWatch = false
const cpmSettingsCheckPnlCosts = async () => {
  checkingSpotCosts.value = true
  try {
    const result = await confirmCpmPnlSpotCosts(props.plan.plan_id)
    if (!result.accepted) return false
    const removedIds = new Set(result.cancelledTaskIds)
    for (const target of [localPlan.value, props.plan, saveFlow.findLocalTargetPlan(), props.liveTask]) {
      for (const slot of target?.slots || []) {
        slot.tasks = (slot.tasks || []).filter((task) => !removedIds.has(task.task_id))
      }
    }
    for (const [taskId, status] of Object.entries(result.taskStatuses || {})) {
      if (props.globalTasks?.[taskId]) props.globalTasks[taskId].status = status
    }
    return true
  } catch (error) {
    alert(cpmSpotCostErrorMessage(error) || saveFlow.formatSaveError(error))
    return false
  } finally {
    checkingSpotCosts.value = false
  }
}

watch(cpmTriggerType, async (newVal, oldVal) => {
  if (skipNextTriggerWatch) {
    skipNextTriggerWatch = false
    return
  }
  if (newVal === 'PNL' && oldVal === 'FORMULA') {
    if (!await cpmSettingsCheckPnlCosts()) {
      skipNextTriggerWatch = true
      cpmTriggerType.value = oldVal
    }
    return
  }
  if (newVal === 'FORMULA' && oldVal === 'PNL') {
    alert(
      tGlobal('plan.plan_settings_cpm.dialog.save_changes_first') +
        tGlobal('plan.plan_settings_cpm.dialog.configure_alarm_conditions_alert_group') +
        tGlobal(
          'plan.plan_settings_cpm.dialog.finally_return_page_enter_formula_click_confirm_save_changes_again',
        ),
    )
  }
})

const cpmSettingsHandleSave = async () => {
  if (saveFlow.abortIfTerminal() || checkingSpotCosts.value) return

  const prevTriggerType = String(
    props.liveParams?.cpmTriggerType || props.plan.params?.cpmTriggerType || 'PNL',
  ).toUpperCase()
  const nextTriggerType = String(cpmTriggerType.value || 'PNL').toUpperCase()
  const isTriggerTypeSwitched = prevTriggerType !== nextTriggerType
  if (nextTriggerType === 'PNL' && isTriggerTypeSwitched && !await cpmSettingsCheckPnlCosts()) {
    skipNextTriggerWatch = true
    cpmTriggerType.value = prevTriggerType
    return
  }
  const alertTrayIndicesBeforeSwitch =
    props.plan.type === 'plan_both_CPM' && nextTriggerType === 'PNL' && isTriggerTypeSwitched
      ? cpmSettingsCollectAlertTrayIndices()
      : []

  // 1. CPM 结构动态调整
  if (props.plan.type === 'plan_both_CPM') {
    if (nextTriggerType === 'FORMULA') {
      const hasAlertSlot = localPlan.value.slots.some((s) => s.index === 0)
      if (!hasAlertSlot) {
        localPlan.value.slots.unshift({
          index: 0,
          role: 'ALERT_GROUP',
          isLocked: false,
          quota: 0,
          tasks: [
            {
              task_id: `alert_ph_1_${Date.now()}`,
              isPlaceholder: true,
              strategy_name: 'alert',
              params: {
                expiry: 'FOREVER',
                triggerFreq: 1,
                isOnce: true,
                enableAudio: false,
                enableNotify: false,
                [TRAY_FIELD.slotIndex]: 0,
                [TRAY_FIELD.taskIndex]: CPM_ALERT_TRAY_START_INDEX,
                [TRAY_FIELD.kind]: TRAY_KIND.CPM_ALERT,
              },
            },
          ],
          title: tGlobal('plan.plan_settings_cpm.tooltip.alarm_group'),
        })
      }
    } else if (nextTriggerType === 'PNL') {
      const alertSlotIdx = localPlan.value.slots.findIndex((s) => s.index === 0)
      if (alertSlotIdx !== -1) {
        localPlan.value.slots.splice(alertSlotIdx, 1)
      }
    }
  }

  // 切换触发模式后，清理对侧配置痕迹
  if (isTriggerTypeSwitched) {
    if (nextTriggerType === 'FORMULA') {
      pnlSign.value = '+'
      pnlAbsVal.value = ''
    } else if (nextTriggerType === 'PNL') {
      cpmFormulaInput.value = ''
      cpmFormulaConfirmed.value = false
      formulaParserError.value = false
      formulaParserMsg.value = ''
    }
  }

  const finalPnlAbsVal = parseFloat(pnlAbsVal.value || 0)
  const finalPnlValue =
    nextTriggerType === 'PNL' ? (pnlSign.value === '-' ? -finalPnlAbsVal : finalPnlAbsVal) : 0
  const finalFormula = nextTriggerType === 'FORMULA' ? cpmFormulaInput.value : ''
  const finalFormulaConfirmed = nextTriggerType === 'FORMULA' ? cpmFormulaConfirmed.value : false
  const parsedManualPollSeconds = cpmSettingsParsePollSeconds(cpmPositionPollSecondsInput.value)
  if (
    nextTriggerType === 'PNL' &&
    !cpmPositionPollSmart.value &&
    parsedManualPollSeconds === null
  ) {
    alert(tGlobal('plan.plan_settings_cpm.dialog.position_poll_frequency_invalid'))
    return
  }
  const finalPositionPollSmart = cpmPositionPollSmart.value === true
  const fallbackPollSeconds = parsedManualPollSeconds ?? cpmPositionPollRealtimeSeconds.value
  const finalPositionPollSeconds = finalPositionPollSmart
    ? fallbackPollSeconds
    : (parsedManualPollSeconds ?? fallbackPollSeconds)

  const cpmSettingsPatchFrontendCache = (target) => {
    if (!target || typeof target !== 'object') return
    if (!target.params) target.params = {}
    target.params.cpmTriggerType = nextTriggerType
    target.params.cpmTriggerValue = finalPnlValue
    target.params.cpmFormula = finalFormula
    target.params.cpmPositionPollSmart = finalPositionPollSmart
    target.params.cpmPositionPollSeconds = finalPositionPollSeconds

    if (!target.plan_state) target.plan_state = {}
    target.plan_state.formula_confirmed = finalFormulaConfirmed
    target.plan_state.position_poll_interval = finalPositionPollSeconds

    if (!target.realtime_stats) target.realtime_stats = {}
    target.realtime_stats.current_pnl = null
    target.realtime_stats.position_poll_interval = finalPositionPollSeconds

    if (nextTriggerType === 'PNL') {
      if (Array.isArray(target.slots)) {
        target.slots = target.slots.filter((slot) => Number.parseInt(slot?.index, 10) !== 0)
      }
      if (target.plan_state && Array.isArray(target.plan_state.slots)) {
        target.plan_state.slots = target.plan_state.slots.filter(
          (slot) => Number.parseInt(slot?.index, 10) !== 0,
        )
      }
      if (target.plan_state && Array.isArray(target.plan_state.tr)) {
        target.plan_state.tr = target.plan_state.tr.filter((tray) => {
          const slotIndex = Number.parseInt(tray?.s, 10)
          const kind = String(tray?.k || '')
          return slotIndex !== 0 && kind !== TRAY_KIND.CPM_ALERT
        })
      }
    }
  }

  // 2. 校验逻辑
  try {
    const payload = {}

    if (props.plan.type === 'plan_both_CPM') {
      payload.cpmTriggerType = nextTriggerType
      payload.cpmTriggerValue = finalPnlValue
      payload.cpmFormula = finalFormula
      payload.formula_confirmed = finalFormulaConfirmed
      payload.cpmPositionPollSmart = finalPositionPollSmart
      payload.cpmPositionPollSeconds = finalPositionPollSeconds

      payload.slots = localPlan.value.slots.map((s) => ({
        index: parseInt(s.index),
        role: s.role,
        isLocked: !!s.isLocked,
      }))

      const alertSlot =
        nextTriggerType === 'FORMULA' ? localPlan.value.slots.find((s) => s.index === 0) : null
      if (alertSlot?.tasks) {
        const childUpdates = []
        alertSlot.tasks.forEach((task, visualIndex) => {
          if (!task.isPlaceholder && task.task_id) {
            const trayIndex = cpmSettingsGetAlertTaskIndex(
              task,
              CPM_ALERT_TRAY_START_INDEX + visualIndex,
            )
            childUpdates.push({
              task_id: task.task_id,
              params: {
                [TRAY_FIELD.slotIndex]: 0,
                [TRAY_FIELD.taskIndex]: trayIndex,
                [TRAY_FIELD.kind]: TRAY_KIND.CPM_ALERT,
              },
            })
          }
        })

        if (childUpdates.length > 0) {
          payload.child_updates = childUpdates
        }
      }

      if (
        nextTriggerType === 'PNL' &&
        isTriggerTypeSwitched &&
        alertTrayIndicesBeforeSwitch.length > 0
      ) {
        payload.tu = alertTrayIndicesBeforeSwitch.map((trayIndex) => ({
          o: 'd',
          s: 0,
          i: trayIndex,
          k: TRAY_KIND.CPM_ALERT,
        }))
      }
    }

    await api.patch(`/plans/${props.plan.plan_id}/params`, payload)

    if (props.plan.type === 'plan_both_CPM') {
      const localTarget = saveFlow.findLocalTargetPlan()
      if (localTarget) {
        localTarget.slots = JSON.parse(JSON.stringify(localPlan.value.slots))
        cpmSettingsPatchFrontendCache(localTarget)
      }
      cpmSettingsPatchFrontendCache(props.plan)
      cpmSettingsPatchFrontendCache(props.globalTasks?.[props.plan.plan_id])
      cpmSettingsPatchFrontendCache(props.liveTask)
    }
    saveFlow.closeSettings()

  } catch (e) {
    alert(cpmSpotCostErrorMessage(e) || saveFlow.formatSaveError(e))
    if (cpmSpotCostErrorMessage(e)) {
      skipNextTriggerWatch = cpmTriggerType.value !== prevTriggerType
      cpmSettingsInitData()
    }
  }
}
</script>

<template>
  <div class="plan-settings-body" :class="{ 'cpm-formula-mode': cpmTriggerType === 'FORMULA' }">
    <template v-if="plan.type === 'plan_both_CPM'">
      <div class="setting-block">
        <div class="sb-header">
          <span class="setting-label">{{
            $t('plan.plan_settings_cpm.text.trigger_conditions_joint_opening_closing_positions')
          }}</span>
        </div>
        <div class="radio-options-group">
          <label v-if="plan.params?.cpmMode !== 'OPEN'">
            <input
              type="radio"
              value="PNL"
              :disabled="checkingSpotCosts"
              v-model="cpmTriggerType"
              @change="cpmFormulaConfirmed = false"
            />
            {{ $t('plan.plan_settings_cpm.text.total_p_l_based_imported_positions') }}
          </label>
          <label>
            <input
              type="radio"
              value="FORMULA"
              :disabled="checkingSpotCosts"
              v-model="cpmTriggerType"
              @change="cpmFormulaConfirmed = false"
            />
            {{ $t('plan.plan_settings_cpm.text.alert_combinations_formula_based') }}
          </label>
        </div>
      </div>

      <div class="setting-divider cpm-main-divider"></div>

      <div class="setting-block cpm-combined-setting-block" v-if="cpmTriggerType === 'PNL'">
        <div class="cpm-two-col-grid">
          <div class="half-col cpm-grid-left-label">
            <div class="sb-header cpm-inline-header">
              <span class="setting-label">{{
                $t('plan.plan_settings_cpm.text.exchanges_position_polling_frequency')
              }}</span>
            </div>
          </div>
          <div
            class="vertical-divider cpm-column-divider cpm-column-divider-single"
            aria-hidden="true"
          ></div>
          <div class="half-col cpm-grid-right-label">
            <div class="sb-header cpm-inline-header">
              <span class="setting-label">{{
                $t('plan.plan_settings_cpm.text.total_profit_loss_triggered_close_position_u')
              }}</span>
            </div>
          </div>

          <div class="half-col cpm-grid-left-control">
            <div class="split-inputs-row cpm-poll-row">
              <div
                class="input-wrapper suffix-input cpm-poll-input"
                :class="{ disabled: cpmPositionPollSmart }"
              >
                <input
                  type="text"
                  :value="cpmPositionPollSmart ? '' : cpmPositionPollSecondsInput"
                  class="no-border"
                  :placeholder="cpmPositionPollSmart ? cpmPositionPollSmartPlaceholder : ''"
                  :disabled="cpmPositionPollSmart"
                  inputmode="decimal"
                  autocomplete="off"
                  @input="cpmSettingsHandlePollSecondsInput"
                  @keydown="cpmSettingsHandlePollSecondsKeydown"
                  @blur="cpmSettingsNormalizePollSecondsInput"
                  @paste="
                    (e) => {
                      const text = (e.clipboardData || window.clipboardData).getData('text').trim()
                      if (!/^\d+(\.\d+)?$/.test(text)) e.preventDefault()
                    }
                  "
                />
                <span v-if="!cpmPositionPollSmart" class="suffix">{{
                  $t('ui.app.text.settings_general_rest_api_frequency_suffix')
                }}</span>
              </div>
              <div class="cpm-poll-smart-wrapper">
                <FloatingTooltip
                  placement="top"
                  align="end"
                  tooltip-class="cpm-poll-smart-floating-tooltip"
                  width="280px"
                >
                  <button
                    type="button"
                    class="smart-btn cpm-poll-smart-btn"
                    :class="{ active: cpmPositionPollSmart }"
                    @click="cpmPositionPollSmart = !cpmPositionPollSmart"
                  >
                    {{ $t('plan.plan_settings_cpm.text.smart') }}
                  </button>
                  <template #content>
                  <div class="tt-desc">
                    {{ $t('plan.plan_settings_cpm.tooltip.position_poll_smart') }}
                  </div>
                  </template>
                </FloatingTooltip>
              </div>
            </div>
          </div>

          <div class="half-col flex-row cpm-pnl-control-row cpm-grid-right-control">
            <div class="read-only-symbol">
              {{ pnlSign === '+' ? '≥' : '≤' }}
            </div>

            <button
              class="condition-btn"
              @click="pnlSign = pnlSign === '+' ? '-' : '+'"
              style="width: 40px; height: 32px; font-size: 14px; padding-bottom: 2px"
            >
              {{ pnlSign }}
            </button>

            <div class="input-wrapper pnl-input-wrapper">
              <input
                v-number-input
                type="number"
                autocomplete="off"
                v-model="pnlAbsVal"
                placeholder="0"
                class="no-border"
                min="0"
                @keydown="(e) => ['e', 'E', '+', '-'].includes(e.key) && e.preventDefault()"
                @paste="
                  (e) => {
                    const text = (e.clipboardData || window.clipboardData).getData('text')
                    if (!/^\d*\.?\d*$/.test(text)) e.preventDefault()
                  }
                "
              />
            </div>
          </div>
        </div>

        <div class="cpm-pnl-desc-line">
          <template v-if="!pnlAbsVal || parseFloat(pnlAbsVal) === 0">
            <span class="pnl-desc" style="color: var(--text-tertiary)">{{
              $t('plan.plan_settings_cpm.text.not_enabled')
            }}</span>
          </template>
          <template v-else>
            <span class="pnl-desc">
              {{ $t('plan.plan_settings_cpm.text.total_entered_positions') }}
              <span
                :class="pnlSign === '+' ? 'green-text' : 'red-text'"
                style="font-weight: bold; margin: 0 2px"
              >
                {{
                  pnlSign === '+'
                    ? $t('plan.plan_settings_cpm.text.net_profit')
                    : $t('plan.plan_settings_cpm.text.net_loss')
                }}
                ≥
                {{ parseFloat(pnlAbsVal).toFixed(2) }} U
              </span>
              {{ $t('plan.plan_settings_cpm.text.joint_opening_closing_positions_triggered') }}
            </span>
          </template>
        </div>
      </div>

      <!-- 公式输入区域 -->
      <div class="setting-block cpm-formula-setting-block" v-else-if="cpmTriggerType === 'FORMULA'">
        <div class="sb-header">
          <span class="setting-label">{{
            $t('plan.plan_settings_cpm.text.alarm_group_formula')
          }}</span>

          <span class="note-text cpm-operator-note">
            <span>{{ $t('plan.plan_settings_cpm.text.operator_and_or') }}</span>
            <span class="cpm-operator-symbols" aria-hidden="true">
              <span>(</span>
              <span>)</span>
              <span>&amp;&amp;</span>
              <span>||</span>
              <span>!</span>
            </span>
          </span>
        </div>
        <div class="input-wrapper formula-input-wrapper">
          <input
            ref="formulaInputRef"
            type="text"
            autocomplete="off"
            v-model="cpmFormulaInput"
            @input="cpmFormulaInput = cpmSettingsNormalizeFormulaInput(cpmFormulaInput)"
            :placeholder="cpmFormulaPlaceholder"
            class="no-border"
            :class="{ 'input-error': formulaParserError }"
          />
          <span class="formula-status" :class="{ error: formulaParserError }"
            >{{ formulaParserMsg }}
          </span>
          <!-- 内嵌确认按钮 -->
          <button class="inline-confirm-btn" @click="cpmSettingsConfirmFormula">
            {{ $t('plan.plan_settings_cpm.text.confirm') }}
          </button>
        </div>
        <div
          class="formula-interpretation"
          :class="{ 'error-text': formulaParserError, 'confirmed-text': cpmFormulaConfirmed }"
        >
          {{ cpmFormulaInterpretation }}
        </div>
      </div>
    </template>

    <SettingsSaveFooter :disabled="isSaveDisabled" @save="cpmSettingsHandleSave" />
  </div>
</template>

<style scoped>
@import '@/components/plans/base/plancard.css';

:global(body .floating-tooltip.cpm-poll-smart-floating-tooltip .tt-desc) {
  font-size: 11px;
  line-height: 1.4;
  margin-bottom: 0;
}


.cpm-operator-note {
  margin-left: auto;
  opacity: 0.7;
  display: inline-flex;
  align-items: center;
  gap: 8px;
}

.cpm-operator-symbols {
  display: inline-flex;
  align-items: center;
  gap: 12px;
  letter-spacing: 0;
}

.cpm-poll-row {
  align-items: center;
  width: 100%;
  gap: 8px;
}

.cpm-poll-input {
  flex: 1;
  min-width: 0;
  height: 32px;
  position: relative;
  padding-right: 22px;
}

.cpm-poll-input :deep(input.no-border) {
  padding-right: 14px;
}

.cpm-poll-input :deep(.suffix) {
  right: 8px;
  margin-left: 0;
  font-size: 12px;
  line-height: 1;
}

.cpm-poll-smart-wrapper {
  margin-left: 0 !important;
  flex-shrink: 0;
}

.cpm-poll-smart-btn {
  width: 40px;
  height: 32px;
  min-width: 40px;
  border-radius: 6px;
  font-size: 12px;
  padding: 0;
  font-weight: 500;
  display: flex;
  align-items: center;
  justify-content: center;
  line-height: 1;
  border-color: var(--border-color);
  color: var(--text-secondary);
  background: var(--bg-input);
}

.cpm-poll-smart-btn:hover {
  border-color: var(--text-tertiary);
  color: var(--text-primary);
}

.cpm-poll-smart-btn.active {
  border-color: var(--text-primary);
  color: var(--text-primary);
  background-color: var(--bg-segment);
  font-weight: 600;
}

.cpm-combined-setting-block {
  margin-bottom: 4px;
  gap: 2px;
}

.cpm-inline-header {
  margin-bottom: 0;
}

.cpm-inline-header .setting-label {
  font-size: 12px;
}

.cpm-pnl-control-row {
  align-items: center;
  gap: 6px;
}

.cpm-two-col-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 1px minmax(0, 1fr);
  column-gap: 14px;
  row-gap: 4px;
  align-items: center;
  width: 100%;
}

.cpm-two-col-grid > .half-col {
  width: 100%;
  min-width: 0;
}

.cpm-grid-left-label {
  grid-column: 1;
  grid-row: 1;
}

.cpm-grid-right-label {
  grid-column: 3;
  grid-row: 1;
}

.cpm-grid-left-control {
  grid-column: 1;
  grid-row: 2;
}

.cpm-grid-right-control {
  grid-column: 3;
  grid-row: 2;
}

.cpm-pnl-control-row .read-only-symbol {
  width: 14px;
  min-width: 14px;
}

.cpm-column-divider {
  align-self: stretch;
  margin: 0;
  opacity: 0.8;
}

.cpm-column-divider-single {
  grid-column: 2;
  grid-row: 1 / span 2;
}

.cpm-main-divider {
  margin: 8px 0;
}

.cpm-pnl-desc-line {
  margin-top: 2px;
  margin-bottom: -16px;
  min-height: 0;
  line-height: 1.2;
}

.plan-settings-body.cpm-formula-mode :deep(.modal-footer) {
  padding-top: 10px;
}

.plan-settings-body.cpm-formula-mode .formula-interpretation {
  margin-bottom: 0;
}

.cpm-formula-setting-block {
  gap: 3px;
}

.cpm-formula-setting-block .sb-header {
  margin-bottom: -2px;
}

.cpm-formula-setting-block .formula-interpretation {
  margin-top: 0px;
}

.cpm-formula-setting-block :deep(.formula-input-wrapper) {
  min-height: 34px;
  padding-top: 5px;
  padding-bottom: 5px;
}

.cpm-formula-setting-block :deep(.formula-input-wrapper input) {
  min-height: 20px;
}
</style>
