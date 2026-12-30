<script setup>
import { tradingPanelPreferences } from '@/composables/user/tradingPanelPreferences'
import HotkeyTaskIcon from '@/components/hotkeys/HotkeyTaskIcon.vue'
import CopyIcon from '@/components/shared/CopyIcon.vue'
import InstantOrderIcon from '@/components/shared/InstantOrderIcon.vue'
import CloseAllActions from '@/components/strategies/closeall/CloseAllActions.vue'
import LadderActions from '@/components/strategies/ladder/LadderActions.vue'
import TaskCardAction_ManualActivate from '@/components/strategies/taskCardActions/TaskCardAction_ManualActivate.vue'
import InstantOrderTooltip from '@/components/shared/InstantOrderTooltip.vue'
import { computed } from 'vue'
import { isWebhookTask } from '@/components/strategies/alert/objects/webhook/webhookDisplay'
import { formatStrategyName } from '@/components/tasks/taskDisplayFormatters'
import { getTaskDisplayStrategyName } from '@/components/strategies/taskStrategyDisplayType'
import {
  getPmTaskProviderId,
  isPredictionMarketTask,
} from '@/components/tasks/TaskCard_Parts/TaskCard_StrategyDetails/TaskCard_Detail_PM.helpers'
import { getCompactTradingCardTypeLabel } from '@/components/shared/tradingCardCompactTypeLabel'
import { getAlertParts } from './TaskCard_Header.helpers'
import TaskCard_ToolDrawer from '@/components/tasks/TaskCard_Parts/TaskCard_ToolDrawer.vue'
import FloatingTooltip from '@/components/shared/FloatingTooltip.vue'
import { getDisplayRecordId, shouldShowTaskId } from '@/utils/recordId'

const props = defineProps({
  task: { type: Object, required: true },
  isSubSlot: { type: Boolean, default: false },
  allowDelete: { type: Boolean, default: false },
  isPinned: { type: Boolean, default: false },
  isCpmAlertTask: { type: Boolean, default: false },
  hideAlertCopy: { type: Boolean, default: false },
  isCpmAlertTrayTask: { type: Boolean, default: false },
  isSignalLocked: { type: Boolean, default: false },
  isAlertCompositeChildControlLocked: { type: Boolean, default: false },
  alertCompositeChildControlLockTooltip: { type: String, default: '' },
  isCancellingActive: { type: Boolean, default: false },
  statusClass: { type: String, default: '' },
  statusText: { type: String, default: '' },
  isExpanded: { type: Boolean, default: false },
  isThumbnail: { type: Boolean, default: false },
  isFiveTileColumns: { type: Boolean, default: false },
  showAliasInput: { type: Boolean, default: false },
  aliasInputValue: { type: String, default: '' },
  effectiveTaskAlias: { type: String, default: '' },
  effectiveAliasSegments: { type: Array, default: () => [] },
  drawerExtraActionCount: { type: Number, default: 0 },
})

const emit = defineEmits([
  'toggle-expand',
  'toggle-pin',
  'pause-task',
  'copy-task',
  'delete-entry',
  'cancel-task',
  'open-alias',
  'close-alias',
  'save-alias',
  'update:aliasInputValue',
])

const ALERT_PAUSEABLE_STATUSES = ['RUNNING', 'PAUSED']
const ALERT_TRAY_ACTIONABLE_STATUSES = [
  'RUNNING',
  'WAITING_DISPATCH',
  'PENDING',
  'PAUSED',
  'FAILED',
  'CANCELLED',
  'EMPTY',
  'LOADING',
]
const ALERT_ACTIONABLE_STATUSES = ['RUNNING', 'WAITING', 'PENDING', 'PAUSED', 'WAITING_DISPATCH', 'LOADING']
const SIGNAL_PAUSEABLE_STATUSES = ['RUNNING', 'WAITING', 'PAUSED']
const DELETEABLE_TERMINAL_STATUSES = ['COMPLETED', 'FAILED', 'CANCELLED', 'PARTIAL']
const SUB_SLOT_DELETEABLE_STATUSES = ['EMPTY', 'FAILED', 'CANCELLED']
const REGULAR_ACTIONABLE_STATUSES = [
  'EX_WAITING',
  'RUNNING',
  'WAITING',
  'PENDING',
  'PAUSED',
  'WAITING_DISPATCH',
  'SETTLING',
  'LOADING',
]
const REGULAR_CANCEL_ENABLED_STATUSES = [
  'EX_WAITING',
  'RUNNING',
  'PENDING',
  'SETTLING',
  'WAITING',
  'PAUSED',
  'WAITING_DISPATCH',
  'LOADING',
]
const REGULAR_CANCEL_TEXT_STATUSES = ['WAITING', 'PENDING', 'PAUSED', 'WAITING_DISPATCH', 'LOADING']
const SUPPORTED_EXCHANGES = new Set(['binance', 'okx', 'bybit', 'bitget', 'gate', 'hyperliquid', 'polymarket'])
const EXCHANGE_TITLE_MAP = {
  binance: 'Binance',
  okx: 'OKX',
  bybit: 'Bybit',
  bitget: 'Bitget',
  gate: 'Gate',
  hyperliquid: 'Hyperliquid',
  polymarket: 'Polymarket',
}
const svgToDataUri = (svg) =>
  `url("data:image/svg+xml,${encodeURIComponent(
    svg
      .replaceAll('currentColor', '#000000')
      .replace(/>\s+</g, '><')
      .trim(),
  )}")`
const EXCHANGE_LOGO_SVG_MAP = {
  binance: `
    <svg viewBox="0 0 126.611 126.611" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
      <polygon fill="currentColor" points="38.171,53.203 62.759,28.616 87.36,53.216 101.667,38.909 62.759,0 23.864,38.896" />
      <rect x="3.644" y="53.188" transform="matrix(0.7071 0.7071 -0.7071 0.7071 48.7933 8.8106)" fill="currentColor" width="20.233" height="20.234" />
      <polygon fill="currentColor" points="38.171,73.408 62.759,97.995 87.359,73.396 101.674,87.695 101.667,87.703 62.759,126.611 23.863,87.716 23.843,87.696" />
      <rect x="101.64" y="53.189" transform="matrix(-0.7071 0.7071 -0.7071 -0.7071 235.5457 29.0503)" fill="currentColor" width="20.234" height="20.233" />
      <polygon fill="currentColor" points="77.271,63.298 77.277,63.298 62.759,48.78 52.03,59.509 52.029,59.509 50.797,60.742 48.254,63.285 48.254,63.285 48.234,63.305 48.254,63.326 62.759,77.831 77.277,63.313 77.284,63.305" />
    </svg>
  `,
  okx: `
    <svg viewBox="0 0 300 300" xmlns="http://www.w3.org/2000/svg" preserveAspectRatio="xMidYMid meet" aria-hidden="true">
      <g transform="translate(0,300) scale(0.1,-0.1)" fill="currentColor" stroke="none">
        <path d="M682 2328 c-19 -19 -17 -521 2 -537 9 -8 91 -11 277 -9 l264 3 0 275 0 275 -265 3 c-198 2 -269 -1 -278 -10z" />
        <path d="M1802 2328 c-19 -19 -17 -521 2 -537 9 -8 91 -11 277 -9 l264 3 0 275 0 275 -265 3 c-198 2 -269 -1 -278 -10z" />
        <path d="M1242 1768 c-17 -17 -17 -507 1 -531 11 -16 37 -17 277 -15 l265 3 0 275 0 275 -265 3 c-198 2 -269 -1 -278 -10z" />
        <path d="M682 1208 c-17 -17 -17 -519 0 -536 14 -14 514 -17 536 -4 9 7 12 69 10 278 l-3 269 -265 3 c-198 2 -269 -1 -278 -10z" />
        <path d="M1802 1208 c-16 -16 -17 -500 -2 -529 10 -18 24 -19 268 -19 141 0 263 4 270 8 9 7 12 69 10 278 l-3 269 -265 3 c-198 2 -269 -1 -278 -10z" />
      </g>
    </svg>
  `,
  bybit: `
    <svg viewBox="0 0 866 650" xmlns="http://www.w3.org/2000/svg" preserveAspectRatio="xMidYMid meet" aria-hidden="true">
      <g transform="translate(0,650) scale(0.1,-0.1)" fill="currentColor" stroke="none">
        <path d="M1040 3006 l0 -846 418 0 c332 0 430 3 480 15 184 43 313 170 352 346 20 88 9 231 -23 301 -30 68 -92 137 -153 173 l-45 26 38 28 c138 100 196 256 159 429 -38 179 -151 294 -341 348 -51 15 -124 18 -472 22 l-413 4 0 -846z m763 533 c56 -15 112 -70 127 -124 27 -95 -10 -183 -95 -225 -48 -24 -60 -25 -252 -28 l-203 -3 0 195 0 196 193 0 c105 0 209 -5 230 -11z m50 -698 c69 -33 101 -85 105 -170 5 -108 -47 -183 -147 -211 -20 -5 -125 -10 -233 -10 l-198 0 0 203 c0 112 3 207 8 211 4 4 99 6 212 4 192 -3 208 -5 253 -27z" />
        <path d="M2480 3846 c0 -2 58 -114 128 -247 71 -134 188 -357 260 -495 l132 -251 0 -347 0 -346 170 0 170 0 0 346 0 347 182 346 c100 190 217 413 260 495 43 81 78 150 78 152 0 2 -82 4 -183 4 l-183 0 -149 -317 c-81 -175 -154 -329 -161 -343 -12 -24 -15 -18 -83 125 -40 83 -113 237 -164 342 l-92 193 -182 0 c-101 0 -183 -2 -183 -4z" />
        <path d="M4100 3006 l0 -846 413 0 c381 0 420 2 492 20 141 36 242 115 300 234 65 133 69 300 9 423 -30 62 -100 135 -156 164 l-39 20 48 32 c101 68 163 191 163 322 0 226 -131 394 -352 452 -52 13 -136 17 -470 20 l-408 5 0 -846z m791 517 c68 -35 99 -84 99 -161 0 -68 -19 -111 -65 -150 -53 -43 -107 -52 -310 -52 l-175 0 0 195 0 195 198 0 c197 0 199 0 253 -27z m9 -679 c25 -12 58 -35 73 -53 78 -93 50 -251 -55 -311 -42 -24 -50 -25 -260 -28 l-218 -3 0 211 0 212 208 -4 c184 -3 212 -6 252 -24z" />
        <rect x="5725" y="2660" width="333" height="1780" />
        <path d="M6370 3700 l0 -150 225 0 225 0 0 -695 0 -695 170 0 170 0 0 695 0 695 230 0 231 0 -3 148 -3 147 -622 3 -623 2 0 -150z" />
      </g>
    </svg>
  `,
  bitget: `
    <svg viewBox="0 0 225 225" xmlns="http://www.w3.org/2000/svg" preserveAspectRatio="xMidYMid meet" aria-hidden="true">
      <g transform="translate(0,225) scale(0.1,-0.1)" fill="currentColor" stroke="none">
        <path d="M627 1682 c-244 -245 -287 -292 -287 -317 0 -24 35 -64 222 -252 l222 -223 211 0 210 0 -233 233 c-127 127 -232 236 -232 240 0 4 136 142 303 307 l302 299 -215 1 -215 0 -288 -288z" />
        <path d="M1280 1125 l235 -235 -305 -305 -305 -305 215 0 215 0 288 288 c244 245 287 292 287 317 0 24 -35 64 -222 252 l-222 223 -211 0 -210 0 235 -235z" />
      </g>
    </svg>
  `,
  gate: `
    <svg viewBox="0 0 225 225" xmlns="http://www.w3.org/2000/svg" preserveAspectRatio="xMidYMid meet" aria-hidden="true">
      <g transform="translate(0,225) scale(0.1,-0.1)" fill="currentColor" stroke="none">
        <path d="M993 2239 c-243 -28 -472 -138 -651 -313 -450 -437 -450 -1165 0 -1602 284 -277 682 -383 1068 -284 382 97 702 418 800 799 16 64 40 221 40 269 0 9 -57 12 -249 12 l-250 0 -6 -47 c-22 -163 -76 -275 -185 -384 -192 -193 -465 -239 -709 -118 -180 89 -305 259 -338 461 -14 86 -14 104 0 189 23 136 78 242 176 339 109 109 221 163 384 185 l47 6 0 250 0 249 -27 -1 c-16 -1 -60 -5 -100 -10z" />
        <rect x="1110" y="1130" width="640" height="640" />
      </g>
    </svg>
  `,
  hyperliquid: `
    <svg viewBox="0 0 225 225" xmlns="http://www.w3.org/2000/svg" preserveAspectRatio="xMidYMid meet" aria-hidden="true">
      <g transform="translate(0,225) scale(0.1,-0.1)" fill="currentColor" stroke="none">
        <path d="M1613 1873 c-55 -19 -137 -93 -185 -167 -20 -32 -63 -108 -94 -170 -98 -192 -157 -261 -262 -309 -62 -27 -166 -29 -242 -3 -58 20 -136 91 -262 237 -117 136 -258 159 -370 61 -135 -120 -170 -505 -69 -781 67 -183 162 -260 288 -231 66 14 134 73 209 181 85 120 138 175 206 208 53 27 72 31 137 30 154 -1 239 -64 356 -264 126 -215 177 -274 275 -326 68 -36 166 -33 245 5 246 120 395 552 330 956 -58 352 -242 592 -455 589 -36 0 -84 -7 -107 -16z" />
      </g>
    </svg>
  `,
  polymarket: `
    <svg viewBox="0 0 512 512" xmlns="http://www.w3.org/2000/svg" preserveAspectRatio="xMidYMid meet" aria-hidden="true">
      <path fill="currentColor" transform="translate(370,96)" d="M0 0 C3.72536615 2.62967023 5.19381196 4.60615682 6 9 C6.09094689 10.72785752 6.12906314 12.45883628 6.13142776 14.18908405 C6.13526891 15.24471682 6.13911005 16.30034958 6.1430676 17.38797122 C6.14220112 18.5466114 6.14133463 19.70525159 6.14044189 20.89900208 C6.14489858 22.7465694 6.14489858 22.7465694 6.1494453 24.63146132 C6.15662637 28.05220033 6.15930467 31.47288911 6.16004276 34.89363205 C6.1618939 38.58221571 6.1694415 42.27078848 6.17617798 45.95936584 C6.18975897 54.02545594 6.19578554 62.09154107 6.20018864 70.1576407 C6.20295123 75.19373 6.20718859 80.22981738 6.21169281 85.26590538 C6.22388474 99.20845958 6.23418449 113.15101225 6.2375679 127.09357166 C6.23823325 129.79756312 6.2388947 132.50802881 6.24023438 137.94555664 L6.24090537 140.67000356 C6.24485404 155.24059403 6.26231048 169.81113452 6.2855939 184.38170568 C6.3093038 199.33984226 6.32176957 214.29795374 6.32293582 229.25610942 C6.32385274 237.65509462 6.32960935 246.05401468 6.34775543 254.45298195 C6.36315148 261.60428529 6.36827979 268.75550334 6.36001733 275.9068201 C6.35610917 279.55528445 6.35704842 283.20357702 6.37107468 286.85202026 C6.38614455 290.80810344 6.37795204 294.76394453 6.36749268 298.720047 L6.39190602 302.21079856 C6.35463462 308.22558341 6.05811928 312.75012414 3 318 C-1.78687456 321.19124971 -6.39090182 320.53555711 -12 320 C-18.05061667 318.77574474 -23.94476811 317.07916455 -29.875 315.375 C-39.87936371 312.57459923 -44.21109017 311.35011635 -48.54101562 310.11865234 C-56.04395396 307.98506575 -63.55239668 305.87133549 -71.06149864 303.75957489 C-81.58664297 300.79930515 -92.11049178 297.83447656 -102.6315918 294.85986328 C-125.53403734 288.38478244 -140.78195371 284.09140342 -156.03515625 279.81640625 C-166.78571669 276.80324661 -174.77806542 274.56409596 -182.77105713 272.32723999 C-196.45495471 268.49677096 -202.7327793 266.73130541 -209.00983429 264.96303082 C-213.81637519 263.61021908 -218.62624926 262.26995565 -223.43833065 260.93699265 C-226.67447171 260.03874354 -229.90841791 259.13276853 -233.14194679 258.22516632 C-237.70944786 256.95946503 -239.81120162 255.79231397 -244.00708008 255.20019531 C-247.60041809 254.20147705 -256.59252385 251.02349547 -259.18295288 247.29929638 C-260.29785623 244.1617867 -260.25519857 241.4289043 -260.26069641 238.09877014 C-260.28260605 233.67015183 -260.27862935 231.34509551 -260.2746582 229.01977539 C-260.30354623 219.48887397 -260.3041134 214.96005485 -260.30158257 210.43113637 C-260.32128671 190.17460551 -260.3217185 181.25785783 -260.31567383 172.34106445 C-260.30963237 163.13995375 -260.32194858 153.9389959 -260.3432439 144.73791128 C-260.36085211 136.83971877 -260.3668625 128.94157494 -260.36360615 121.04336351 C-260.36179195 116.32543212 -260.36444319 111.60760976 -260.37832069 106.88969612 C-260.39088177 102.45325342 -260.38897129 98.01704925 -260.37590981 93.58061028 C-260.38453293 88.6960144 -260.39497446 86.47313635 -260.3742218 82.0282135 L-260.37473011 78.2590189 C-259.96774782 74.71950357 -259.10354945 72.8422105 -257 70 C-249.83104074 64.8573984 -239.20946431 63.3468473 -230.78125 61.01953125 C-221.8355893 58.51749459 -208.42281054 54.79205397 -196.53198242 51.47119141 C-190.32117966 49.73629536 -184.11017754 48.00212728 -177.89823914 46.27130127 C-163.66262895 42.30476491 -149.43258974 38.31883802 -135.20703125 34.31640625 C-128.46564338 32.41983716 -124.63205336 31.34122031 -120.79850483 30.26245594 C-93.10553402 22.46994471 -65.40691443 14.69797045 -37.6875 7 C-31.21093746 5.20129818 -28.14266092 4.35035483 -25.07421875 3.5 C-22.41488647 2.76223755 -19.9987793 2.09375 -17.93217468 1.52148438 C-11.90400896 -0.10548769 -6.25958187 -0.76962072 0 0 Z M-31.33959961 36.74633789 C-44.99336243 40.58169556 -58.1822052 44.28792953 -71.98535156 48.1652832 C-89.23806763 53.01109314 -116.54969604 60.67917767 -130.20703125 64.5078125 C-157.57199097 72.17922974 -184.22800752 79.65138935 -203 85 C-199.78882403 87.14078398 -197.25393718 87.90960276 -193.54443359 88.94165039 C-175.78245613 93.89465301 -153.42895508 100.11572266 -136.16835022 104.92987061 C-121.74795019 108.94819715 -107.33518721 112.99322159 -92.92578125 117.05078125 C-78.74863404 121.04160244 -62.7411499 125.55105591 -48.68974876 129.50629234 C-41.15558761 131.63030963 -30.90982266 134.5107385 -24 136 C-24 102.67 -24 69.34 -24 35 C-26.41038932 35 -29.06405379 36.10690094 -31.33959961 36.74633789 Z M-230 110 C-230 143 -230 176 -230 210 C-224.04424016 208.80884803 -218.43163969 207.66018953 -212.63867188 206.02661133 C-195.73420755 201.26639913 -172.59716797 194.74365234 -152.67033958 189.13225174 C-135.23235034 184.21782568 -117.78894634 179.3227281 -100.34470749 174.43053913 C-83.98893166 169.84076595 -64.82443535 164.46123768 -52 161 C-52 160.34 -52 159.68 -52 159 C-64.33811761 155.56167094 -83.68148804 150.16772461 -95.17617798 146.96264648 C-116.88509221 140.9102809 -138.58945723 134.84234284 -160.28034782 128.72566032 C-184.68926583 121.84648683 -207.65758514 115.35951424 -219.85424805 111.9140625 C-224.73182319 110.53817062 -227.07779755 110 -230 110 Z M-31.59570312 185.80639648 C-45.83537292 189.78123474 -62.5 194.4375 -68.23110962 196.03936768 C-92.1386261 202.72473145 -126.93963051 212.44596195 -151.74757957 219.37555599 C-166.63769531 223.53219604 -180.65764809 227.45073128 -192.85424805 230.85888672 C-198.05321965 232.31643524 -200.27078612 233.18052408 -203 235 C-163.89707892 246.04303023 -124.7905716 257.07337668 -85.67108154 268.05758667 C-62.4102726 274.59170532 -46.57618374 279.04531706 -24 285 C-24 251.67 -24 218.34 -24 184 C-26.48048785 184 -29.25646685 185.15334688 -31.59570312 185.80639648 Z" />
    </svg>
  `,
}

const shouldShowAlertCopy = computed(
  () =>
    !props.isSubSlot &&
    !props.task?.parent_id &&
    !props.isCpmAlertTask &&
    !(props.hideAlertCopy && props.task?.strategy_name === 'alert'),
)
const shouldShowDrawerCopyButton = computed(
  () =>
    shouldShowAlertCopy.value &&
    tradingPanelPreferences.taskCardDrawerActions.model.value.includes('COPY'),
)

const isOptimisticTask = computed(() =>
  Boolean(
    props.task?.is_optimistic ||
      props.task?._is_frontend_optimistic_task ||
      props.task?._is_optimistic_slot_task,
  ),
)
const isAlertPauseActionable = computed(() => ALERT_PAUSEABLE_STATUSES.includes(props.task?.status))

const isAlertCancelActionable = computed(() =>
  props.isCpmAlertTrayTask
    ? ALERT_TRAY_ACTIONABLE_STATUSES.includes(props.task?.status)
    : ALERT_ACTIONABLE_STATUSES.includes(props.task?.status),
)

const shouldShowSignalPause = computed(
  () =>
    !isCancellingControlLocked.value &&
    props.task?.strategy_name === 'signal' && SIGNAL_PAUSEABLE_STATUSES.includes(props.task?.status),
)
const shouldShowAlertCompositeChildLock = computed(
  () =>
    String(props.task?.strategy_name || '').trim() === 'alert' &&
    !isOptimisticTask.value &&
    props.isAlertCompositeChildControlLocked &&
    (isAlertPauseActionable.value || isAlertCancelActionable.value),
)

const shouldShowAlertPause = computed(
  () =>
    !isCancellingControlLocked.value &&
    isAlertPauseActionable.value &&
    !shouldShowAlertCompositeChildLock.value,
)

const shouldShowAlertCancel = computed(
  () =>
    (isOptimisticTask.value || isAlertCancelActionable.value) &&
    !shouldShowAlertCompositeChildLock.value,
)

const shouldShowDeleteButton = computed(
  () =>
    (SUB_SLOT_DELETEABLE_STATUSES.includes(props.task?.status) && props.isSubSlot) ||
    (props.allowDelete && DELETEABLE_TERMINAL_STATUSES.includes(props.task?.status)),
)
const deleteButtonTitle = computed(() =>
  props.isSubSlot || props.allowDelete
    ? 'ui.task_card.text.allow_delete'
    : 'ui.task_card.text.delete_invalid_tasks_reconfigure',
)
const deleteButtonText = computed(() =>
  props.isSubSlot || props.allowDelete ? 'ui.task_card.text.allow_delete_2' : 'ui.task_card.text.delete',
)

const isCancellingControlLocked = computed(
  () =>
    props.isCancellingActive ||
    String(props.statusClass || '').toLowerCase() === 'cancelling' ||
    ['CANCELLING', 'CANCELING'].includes(String(props.task?.status || '').toUpperCase()),
)

const shouldShowRegularCancel = computed(
  () =>
    props.task?.strategy_name !== 'alert' &&
    (isCancellingControlLocked.value || REGULAR_ACTIONABLE_STATUSES.includes(props.task?.status)),
)

const isRegularCancelDisabled = computed(
  () =>
    isCancellingControlLocked.value || !REGULAR_CANCEL_ENABLED_STATUSES.includes(props.task?.status),
)

const regularCancelButtonText = computed(() =>
  REGULAR_CANCEL_TEXT_STATUSES.includes(props.task?.status)
    ? 'ui.task_card.status.cancel'
    : 'ui.task_card.status.stop',
)
const isTwapFamilyTask = computed(() =>
  ['twap', 'twbp', 'pm_twap', 'pm_twbp'].includes(
    String(props.task?.strategy_name || '')
      .trim()
      .toLowerCase(),
  ),
)
const regularCancelButtonTitle = computed(() =>
  isTwapFamilyTask.value ? 'ui.task_card.tooltip.twap_stop_skip_tail' : '',
)

const displayTaskId = computed(() =>
  shouldShowTaskId(props.task) ? getDisplayRecordId(props.task?.task_id) : '',
)
const normalizeTaskExchangeId = (value) => {
  const normalized = String(value || '')
    .trim()
    .toLowerCase()
  if (!normalized) return ''
  if (normalized === 'gateio') return 'gate'
  return SUPPORTED_EXCHANGES.has(normalized) ? normalized : ''
}
const isPmTask = computed(() => isPredictionMarketTask(props.task))
const taskExchangeId = computed(() => {
  const exchangeId = normalizeTaskExchangeId(props.task?.params?.exchange)
  if (exchangeId) return exchangeId
  return isPmTask.value ? normalizeTaskExchangeId(getPmTaskProviderId(props.task)) || 'polymarket' : ''
})
const taskExchangeTitle = computed(() => EXCHANGE_TITLE_MAP[taskExchangeId.value] || '')
const taskExchangeLogoMaskStyle = computed(() => {
  const svg = EXCHANGE_LOGO_SVG_MAP[taskExchangeId.value]
  if (!svg) return null
  return {
    '--task-exchange-logo-mask': svgToDataUri(svg),
  }
})
const displayStrategyName = computed(() => getTaskDisplayStrategyName(props.task))
const displayStrategyTagText = computed(() => formatStrategyName(displayStrategyName.value))
const compactStrategyTagText = computed(() =>
  props.isThumbnail && props.isFiveTileColumns
    ? getCompactTradingCardTypeLabel(displayStrategyTagText.value)
    : displayStrategyTagText.value,
)
const shouldUsePmStrategyTagColor = computed(
  () => isPmTask.value && props.task?.strategy_name !== 'alert',
)
const alertParts = computed(() => getAlertParts(props.task))
const shouldUseCollapsedAlertHeader = computed(
  () => props.task?.strategy_name === 'alert' && !isWebhookTask(props.task) && !props.isExpanded && !props.isThumbnail,
)
const shouldShowHeaderIdentity = computed(() => !shouldUseCollapsedAlertHeader.value && !props.isThumbnail)
const optimisticIdentityClass = computed(() => [
  props.effectiveTaskAlias ? 'alias-text' : 'id-text',
  'fake-identity-text',
])

const emitToggleExpand = () => emit('toggle-expand')
const emitTogglePin = () => emit('toggle-pin')
const stopEvent = (event) => {
  event?.stopPropagation?.()
}
const emitPauseTask = (e) => {
  stopEvent(e)
  if (isCancellingControlLocked.value) return
  emit('pause-task', e)
}
const emitCopyTask = (e) => {
  stopEvent(e)
  emit('copy-task', e)
}
const emitDeleteEntry = (e) => {
  stopEvent(e)
  emit('delete-entry', e)
}
const emitCancelTask = (e) => {
  stopEvent(e)
  if (isCancellingControlLocked.value) return
  emit('cancel-task', e)
}
</script>

<template>
  <div
    class="header trading-card-header"
    :class="{ 'has-alias-popup': showAliasInput, 'is-thumbnail': isThumbnail }"
    @click="emitToggleExpand"
  >
    <div class="left">
      <div class="task-type-group">
        <span
          v-if="taskExchangeLogoMaskStyle"
          class="task-header-exchange-logo"
          :class="`is-${taskExchangeId}`"
          :title="taskExchangeTitle"
          :style="taskExchangeLogoMaskStyle"
        ></span>
        <span
          class="tag strat"
          :class="{
            'alert-tag': task.strategy_name === 'alert',
            'pm-task-strategy-tag': shouldUsePmStrategyTagColor,
          }"
        >
          {{ compactStrategyTagText }}
        </span>
      </div>
      <template v-if="isThumbnail">
        <span class="tag status" :class="statusClass">{{ statusText }}</span>
        <HotkeyTaskIcon v-if="task.params?.hotkey_id" />
        <InstantOrderTooltip v-if="task.params?.instant === true" task><InstantOrderIcon /></InstantOrderTooltip>
      </template>
      <TaskCard_ToolDrawer
        v-else
        :task="task"
        :task-alias="effectiveTaskAlias"
        :is-sub-slot="isSubSlot"
        :is-pinned="isPinned"
        :status-class="statusClass"
        :status-text="statusText"
        :show-alias-in-fallback="!shouldUseCollapsedAlertHeader"
        :show-alias-input="showAliasInput"
        :alias-input-value="aliasInputValue"
        :drawer-extra-action-count="drawerExtraActionCount + (shouldShowDrawerCopyButton ? 1 : 0)"
        @toggle-pin="emitTogglePin"
        @open-alias="$emit('open-alias')"
        @close-alias="$emit('close-alias')"
        @save-alias="$emit('save-alias')"
        @update:alias-input-value="$emit('update:aliasInputValue', $event)"
      >
        <template #drawer-extra-actions>
          <button
            v-if="shouldShowDrawerCopyButton"
            class="tool-icon-btn copy-task-btn"
            :title="$t('ui.task_card.tooltip.copy_this_alert')"
            @click="emitCopyTask"
          >
            <CopyIcon width="15" height="15" />
          </button>
          <slot name="drawer-extra-actions" />
        </template>
      </TaskCard_ToolDrawer>
      <FloatingTooltip
        v-if="shouldUseCollapsedAlertHeader"
        trigger-tag="div"
        trigger-class="alert-text-container alert-tooltip-wrap"
        placement="bottom"
        align="start"
        tooltip-class="alert-hover-floating-tooltip"
      >
        <div class="alert-text-row">
          <span class="alert-main text-ellipsis">
            <template
              v-for="(segment, segmentIndex) in alertParts.mainSegments"
              :key="`${task.task_id}-alert-main-${segmentIndex}`"
            >
              <span :class="segment.className">{{ segment.text }}</span>
            </template>
          </span>
          <span class="alert-stats">{{ alertParts.stats }}</span>
        </div>
        <template #content>
          <template
            v-for="(segment, segmentIndex) in alertParts.tooltipSegments"
            :key="`${task.task_id}-alert-tip-${segmentIndex}`"
          >
            <span :class="segment.className">{{ segment.text }}</span>
          </template>
        </template>
      </FloatingTooltip>
    </div>

    <div class="right trading-card-header-actions" style="--trading-card-header-action-gap: 10px">
      <template v-if="shouldShowHeaderIdentity">
        <span v-if="isOptimisticTask" :class="optimisticIdentityClass">
          {{ $t('ui.task_card.text.fake') }}
        </span>
        <span v-else-if="effectiveTaskAlias" class="alias-text" :title="displayTaskId ? 'ID: ' + displayTaskId : ''">
          <template
            v-for="(segment, segmentIndex) in effectiveAliasSegments"
            :key="`${task.task_id}-alias-seg-${segmentIndex}`"
          >
            <span :class="segment.hit ? 'spot-symbol-hit' : ''">{{ segment.text }}</span>
          </template>
        </span>
        <span v-else-if="displayTaskId" class="id-text">
          <span>ID: </span>
          <span :class="{ 'alert-id-value': task.strategy_name === 'alert' }">
            {{ displayTaskId }}
          </span>
        </span>
      </template>

      <template v-if="!isThumbnail && !isCancellingControlLocked">
        <slot name="header-right-actions" />
      </template>
      <span
        v-if="!isThumbnail && shouldShowAlertCompositeChildLock"
        class="icon-btn pause-btn alert-composite-child-lock-btn"
        :title="alertCompositeChildControlLockTooltip"
        @click.stop.prevent
      >
        <svg
          xmlns="http://www.w3.org/2000/svg"
          width="16"
          height="16"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="2"
          stroke-linecap="round"
          stroke-linejoin="round"
        >
          <rect x="5" y="11" width="14" height="10" rx="2" ry="2"></rect>
          <path d="M8 11V8a4 4 0 0 1 8 0v3"></path>
        </svg>
      </span>
      <button
        v-else-if="!isThumbnail && task.strategy_name === 'alert' && shouldShowAlertPause"
        class="icon-btn pause-btn"
        :title="
          task.status === 'PAUSED'
            ? $t('ui.task_card.status.resume_operation')
            : $t('ui.task_card.status.pause_monitoring')
        "
        :disabled="isCpmAlertTrayTask"
        :style="isCpmAlertTrayTask ? 'opacity: 0.5; cursor: not-allowed' : ''"
        @click="emitPauseTask"
      >
        <svg
          v-if="task.status === 'PAUSED'"
          xmlns="http://www.w3.org/2000/svg"
          width="18"
          height="18"
          viewBox="0 0 24 24"
          fill="currentColor"
          stroke="none"
        >
          <polygon points="5 3 19 12 5 21 5 3"></polygon>
        </svg>
        <svg
          v-else
          xmlns="http://www.w3.org/2000/svg"
          width="18"
          height="18"
          viewBox="0 0 24 24"
          fill="currentColor"
          stroke="none"
        >
          <rect x="6" y="4" width="4" height="16"></rect>
          <rect x="14" y="4" width="4" height="16"></rect>
        </svg>
      </button>
      <button
        v-else-if="!isThumbnail && shouldShowSignalPause"
        class="icon-btn pause-btn"
        :disabled="isSignalLocked"
        @click="emitPauseTask"
      >
        <svg
          v-if="task.status === 'PAUSED'"
          xmlns="http://www.w3.org/2000/svg"
          width="18"
          height="18"
          viewBox="0 0 24 24"
          fill="currentColor"
          stroke="none"
        >
          <polygon points="5 3 19 12 5 21 5 3"></polygon>
        </svg>
        <svg
          v-else
          xmlns="http://www.w3.org/2000/svg"
          width="18"
          height="18"
          viewBox="0 0 24 24"
          fill="currentColor"
          stroke="none"
        >
          <rect x="6" y="4" width="4" height="16"></rect>
          <rect x="14" y="4" width="4" height="16"></rect>
        </svg>
      </button>
      <span
        v-if="!isThumbnail && task.strategy_name !== 'alert' && task.params?._is_automated"
        class="auto-bot-icon"
        :title="$t('ui.task_card.tooltip.automatically_spawn_tasks')"
        >🤖</span
      >
      <TaskCardAction_ManualActivate
        v-if="!isThumbnail && !isCancellingControlLocked"
        :task="task"
      />
      <CloseAllActions v-if="!isThumbnail && !isCancellingControlLocked" :task="task" />
      <LadderActions v-if="!isThumbnail && !isCancellingControlLocked" :task="task" />
      <button
        v-if="!isThumbnail && shouldShowDeleteButton"
        class="stop-btn delete-btn"
        :title="$t(deleteButtonTitle)"
        @click="emitDeleteEntry"
      >
        {{ $t(deleteButtonText) }}
      </button>
      <button
        v-else-if="!isThumbnail && task.strategy_name === 'alert' && shouldShowAlertCancel"
        class="stop-btn"
        :disabled="isCancellingControlLocked"
        :style="isCancellingControlLocked ? 'opacity: 0.3; cursor: not-allowed' : ''"
        @click="emitCancelTask"
      >
        {{ $t('ui.task_card.text.is_cpm_alert_tray_task') }}
      </button>
      <button
        v-else-if="!isThumbnail && shouldShowRegularCancel"
        class="stop-btn"
        :title="regularCancelButtonTitle ? $t(regularCancelButtonTitle) : ''"
        :disabled="isRegularCancelDisabled"
        @click="emitCancelTask"
      >
        {{ $t(regularCancelButtonText) }}
      </button>
    </div>
  </div>
</template>

<style scoped src="@/assets/styles/tasklist.css"></style>
<style scoped>
.copy-task-btn {
  position: relative;
  z-index: 1;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 13px;
  height: 13px;
  padding: 0;
  margin: 0;
  cursor: pointer;
  border: none !important;
  background: transparent !important;
  box-shadow: none;
  outline: none;
  border-radius: 0;
  appearance: none;
  color: var(--text-tertiary) !important;
  transform: none;
  flex-shrink: 0;
}

.copy-task-btn:hover {
  color: var(--text-primary) !important;
  transform: scale(1.1);
}

.copy-task-btn svg {
  width: 11px;
  height: 11px;
  flex-shrink: 0;
  pointer-events: none;
}

.task-type-group {
  display: flex;
  align-items: center;
  gap: 4.5px;
  flex: 0 0 auto;
  min-width: 0;
}

.task-type-group > .tag {
  display: inline-flex;
  align-items: center;
  box-sizing: border-box;
  height: 20px;
  line-height: 1;
}

.pm-task-strategy-tag {
  color: var(--pm-task-strategy-tag-color, #9bd8ff);
}

:global([data-theme='light']) {
  --pm-task-strategy-tag-color: #1d4f91;
}

.task-header-exchange-logo {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: 0 0 auto;
  width: var(--task-logo-box-width, 18px);
  height: var(--task-logo-box-height, 18px);
  margin-top: var(--task-logo-offset-top, 0px);
  margin-left: calc(var(--task-logo-inline-tighten, -4px) + var(--task-logo-offset-left, 0px));
  margin-right: calc(var(--task-logo-inline-tighten, -4px) + var(--task-logo-offset-right, 0px));
  opacity: 0.96;
  background:
    linear-gradient(
      135deg,
      rgba(255, 255, 255, 0.96) 0%,
      rgba(214, 220, 228, 0.94) 24%,
      rgba(168, 176, 187, 0.9) 52%,
      rgba(116, 124, 136, 0.86) 76%,
      rgba(228, 233, 240, 0.9) 100%
    );
  -webkit-mask-image: var(--task-exchange-logo-mask);
  mask-image: var(--task-exchange-logo-mask);
  -webkit-mask-repeat: no-repeat;
  mask-repeat: no-repeat;
  -webkit-mask-position: center;
  mask-position: center;
  -webkit-mask-size: var(--task-logo-mask-size, contain);
  mask-size: var(--task-logo-mask-size, contain);
  filter:
    drop-shadow(0 0 0.55px rgba(255, 255, 255, 0.55))
    drop-shadow(0 1px 1px rgba(0, 0, 0, 0.58))
    drop-shadow(0 0 8px rgba(255, 255, 255, 0.08));
}

.task-header-exchange-logo.is-binance {
  --task-logo-offset-top: -0.5px;
  --task-logo-offset-left: 0.5px;
  --task-logo-offset-right: 0px;
  --task-logo-mask-size: 77% auto;
}

.task-header-exchange-logo.is-bybit {
  --task-logo-box-width: 20px;
  --task-logo-offset-top: -1px;
  --task-logo-offset-left: -0.5px;
  --task-logo-offset-right: -0.5px;
  --task-logo-mask-size: 100% auto;
}

.task-header-exchange-logo.is-bitget {
  --task-logo-box-width: 19px;
  --task-logo-offset-top: -0.5px;
  --task-logo-offset-left: 0px;
  --task-logo-offset-right: 0px;
  --task-logo-mask-size: 93% auto;
}

.task-header-exchange-logo.is-okx {
  --task-logo-box-width: 20px;
  --task-logo-offset-top: -0.5px;
  --task-logo-offset-left: -0.5px;
  --task-logo-offset-right: -0.5px;
  --task-logo-mask-size: 92% auto;
}

.task-header-exchange-logo.is-gate {
  --task-logo-offset-top: 0px;
  --task-logo-offset-left: -0.5px;
  --task-logo-offset-right: 0px;
  --task-logo-mask-size: 73% auto;
}

.task-header-exchange-logo.is-hyperliquid {
  --task-logo-offset-top: -0.5px;
  --task-logo-offset-left: -0.5px;
  --task-logo-offset-right: 0px;
  --task-logo-mask-size: 80% auto;
}

.task-header-exchange-logo.is-polymarket {
  --task-logo-box-width: 21px;
  --task-logo-offset-top: -0.5px;
  --task-logo-offset-left: -0.5px;
  --task-logo-offset-right: -1.5px;
  --task-logo-mask-size: 104% auto;
  filter:
    drop-shadow(0 0 0.45px rgba(255, 255, 255, 0.72))
    drop-shadow(0 0 0.7px rgba(255, 255, 255, 0.38))
    drop-shadow(0 1px 1px rgba(0, 0, 0, 0.58))
    drop-shadow(0 0 8px rgba(255, 255, 255, 0.08));
}

.header .left {
  overflow: visible;
}

.alert-tooltip-wrap {
  position: relative;
  overflow: visible;
  cursor: help;
  transition: margin-left 0.14s ease;
}

.status-action-group:is(:hover, .is-drawer-hover-open, :has(:focus-visible, .alias-popup:focus-within)) + .alert-tooltip-wrap {
  margin-left: 14px;
}

.alert-text-row {
  display: flex;
  align-items: center;
  flex: 1;
  min-width: 0;
  overflow: hidden;
}

:global(body .floating-tooltip.alert-hover-floating-tooltip) {
  max-width: min(760px, calc(100vw - 48px));
  padding: 7px 10px;
  border-radius: 6px;
  border: 1px solid rgba(215, 186, 105, 0.8);
  background: rgba(28, 31, 38, 0.96);
  box-shadow:
    0 8px 20px rgba(0, 0, 0, 0.35),
    0 0 0 1px rgba(255, 255, 255, 0.03) inset;
  color: var(--text-primary);
  font-size: 12px;
  line-height: 1.45;
  white-space: nowrap;
}

:global([data-theme='light'] .floating-tooltip.alert-hover-floating-tooltip) {
  border-color: color-mix(in srgb, var(--accent-gold) 72%, var(--tooltip-border));
  background: var(--tooltip-bg);
  box-shadow: var(--tooltip-shadow);
  color: var(--tooltip-text-primary);
}

.alert-market-type-text {
  color: var(--text-secondary);
}

.alert-composite-child-lock-btn {
  cursor: help;
  opacity: 0.72;
}

.alert-composite-child-lock-btn:hover {
  color: var(--text-secondary);
  border-color: var(--border-color);
}

.header .right > .stop-btn {
  order: 20;
}

.auto-bot-icon {
  font-size: 16px;
  margin-left: 6px;
  cursor: help;
  line-height: 1;
}

.alias-text {
  font-weight: 600;
  color: var(--text-primary);
  font-size: 13px;
  margin-right: 0;
  letter-spacing: 0.5px;
  background: rgba(255, 255, 255, 0.05);
  padding: 1px 6px;
  border-radius: 4px;
}

.fake-identity-text.alias-text,
.fake-identity-text.id-text {
  color: var(--accent-gold);
}

.id-text .alert-id-value {
  color: var(--text-primary);
}
</style>
