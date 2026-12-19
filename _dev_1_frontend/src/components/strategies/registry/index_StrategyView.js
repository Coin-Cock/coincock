import StrategyViewChase from '../views/StrategyView_Chase.vue'
import StrategyViewCond from '../views/StrategyView_Cond.vue'
import StrategyViewControlProcess from '../views/StrategyView_ControlProcess.vue'
import StrategyViewLimit from '../views/StrategyView_Limit.vue'
import StrategyViewLadder from '../views/StrategyView_Ladder.vue'
import StrategyViewBreakEven from '../views/StrategyView_BreakEven.vue'
import StrategyViewTwap from '../views/StrategyView_Twap.vue'
import StrategyViewTwbp from '../views/StrategyView_Twbp.vue'
import StrategyViewTrail from '../views/StrategyView_Trail.vue'
import StrategyViewBTD from '../views/StrategyView_BTD.vue'
import StrategyViewWick from '../views/StrategyView_Wick.vue'
import StrategyViewStrangle from '../views/StrategyView_Strangle.vue'
import StrategyViewSignal from '../views/StrategyView_Signal.vue'
import StrategyViewFlip from '../views/StrategyView_Flip.vue'
import StrategyViewCloseAll from '../views/StrategyView_CloseAll.vue'
import StrategyViewAlert from '../views/StrategyView_Alert.vue'
import StrategyViewManualEntry from '../views/StrategyView_ManualEntry.vue'
import StrategyViewManualExit from '../views/StrategyView_ManualExit.vue'

export const STRATEGY_VIEW_MAP = {
  chase: StrategyViewChase,
  cond: StrategyViewCond,
  controlprocess: StrategyViewControlProcess,
  limit_in_exchange: StrategyViewLimit,
  ladder: StrategyViewLadder,
  break_even: StrategyViewBreakEven,
  twap: StrategyViewTwap,
  twbp: StrategyViewTwbp,
  trail: StrategyViewTrail,
  btd: StrategyViewBTD,
  wick: StrategyViewWick,
  strangle: StrategyViewStrangle,
  signal: StrategyViewSignal,
  flip: StrategyViewFlip,
  closeall: StrategyViewCloseAll,
  alert: StrategyViewAlert,
  manual_entry: StrategyViewManualEntry,
  manual_exit: StrategyViewManualExit,
}

export default STRATEGY_VIEW_MAP
