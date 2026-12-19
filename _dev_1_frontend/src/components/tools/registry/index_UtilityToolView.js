import { defineAsyncComponent } from 'vue'
import {
  UTILITY_TOOL_ID_BULK_PARAMETERS,
  UTILITY_TOOL_ID_STABLECOIN_YIELD,
  UTILITY_TOOL_ID_PM_TOKEN_PARSER,
} from '@/constants/tools/utilityTools'

export const UTILITY_TOOL_VIEW_REGISTRY = Object.freeze({
  [UTILITY_TOOL_ID_BULK_PARAMETERS]: defineAsyncComponent(
    () => import('@/components/tools/bulkParameters/BulkParametersTool.vue'),
  ),
  [UTILITY_TOOL_ID_STABLECOIN_YIELD]: defineAsyncComponent(
    () => import('@/components/tools/stablecoinYield/StablecoinYieldCalculatorTool.vue'),
  ),
  [UTILITY_TOOL_ID_PM_TOKEN_PARSER]: defineAsyncComponent(
    () => import('@/components/tools/polymarketTokenParser/PolymarketTokenParserTool.vue'),
  ),
})
