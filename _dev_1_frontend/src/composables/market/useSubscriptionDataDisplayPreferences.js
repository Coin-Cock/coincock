import { ref } from 'vue'

const SUBSCRIPTION_ANIMATION_STORAGE_KEY = 'trade_settings_subscription_animation_enabled'
const SUBSCRIPTION_ANIMATION_DEFAULT = true

const readSubscriptionAnimationEnabled = () => {
  try {
    const raw = localStorage.getItem(SUBSCRIPTION_ANIMATION_STORAGE_KEY)
    if (raw === null) return SUBSCRIPTION_ANIMATION_DEFAULT
    return raw === 'true'
  } catch {
    return SUBSCRIPTION_ANIMATION_DEFAULT
  }
}

const subscriptionAnimationEnabled = ref(readSubscriptionAnimationEnabled())

const setSubscriptionAnimationEnabled = (value) => {
  const nextValue = Boolean(value)
  subscriptionAnimationEnabled.value = nextValue
  try {
    localStorage.setItem(SUBSCRIPTION_ANIMATION_STORAGE_KEY, nextValue ? 'true' : 'false')
  } catch {
    // ignore localStorage persistence failures
  }
  return nextValue
}

export function useSubscriptionDataDisplayPreferences() {
  return {
    subscriptionAnimationEnabled,
    setSubscriptionAnimationEnabled,
  }
}
