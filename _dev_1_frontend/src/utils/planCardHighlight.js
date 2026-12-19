export const PLAN_CARD_HIGHLIGHT_EVENT = 'trade-plan-card-highlight'

export const dispatchPlanCardHighlight = (planId = '', tone = '', relayRoles = []) => {
  if (typeof window === 'undefined') return
  const normalizedRelayRoles = Array.isArray(relayRoles)
    ? relayRoles
      .map((role) => String(role || '').trim())
      .filter(Boolean)
    : []
  window.dispatchEvent(
    new CustomEvent(PLAN_CARD_HIGHLIGHT_EVENT, {
      detail: {
        planId: String(planId || '').trim(),
        tone: String(tone || '').trim(),
        relayRoles: normalizedRelayRoles,
      },
    }),
  )
}
