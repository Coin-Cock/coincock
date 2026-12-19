<script setup>
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import NavigationDialog from '@/components/shared/NavigationDialog.vue'
import { useReadingCountdown } from '@/composables/shared/useReadingCountdown'
import { getApiAccountExchangeOption } from './apiAccountDefinitions'
import { getApiAccountModeGuideRows } from './apiAccountModeGuide'

const props = defineProps({
  exchangeId: { type: String, required: true },
  automatic: { type: Boolean, required: true },
  requireReading: { type: Boolean, required: true },
})
const emit = defineEmits(['dismiss'])

const READING_SECONDS = 5
const { tm, rt } = useI18n()
const open = ref(true)
const secondsLeft = useReadingCountdown(props.requireReading ? READING_SECONDS : 0)
const exchange = computed(() => getApiAccountExchangeOption(props.exchangeId))
const rows = computed(() => getApiAccountModeGuideRows(props.exchangeId))
const exchangeKey = computed(() => `ui.api_account_mode_guide.exchanges.${props.exchangeId}`)
const prohibitedModes = computed(() => tm(`${exchangeKey.value}.prohibited`).map((item) => rt(item)))

const dismiss = () => {
  if (!open.value || secondsLeft.value > 0) return
  open.value = false
  emit('dismiss')
}
</script>

<template>
  <NavigationDialog
    :model-value="open"
    :title="$t('ui.api_account_mode_guide.title', { exchange: exchange.name })"
    :reopen-target="$t('ui.api_account_mode_guide.reopen_target')"
    :dismissible="!requireReading"
    @update:model-value="!$event && dismiss()"
  >
    <div class="api-account-mode-guide">
      <aside class="api-account-mode-guide__notice">
        <strong>{{ $t('ui.api_account_mode_guide.notice_title') }}</strong>
        <p>{{ $t('ui.api_account_mode_guide.notice_body', { exchange: exchange.name }) }}</p>
      </aside>

      <div class="api-account-mode-guide__columns">
        <section class="api-account-mode-guide__settings">
          <h3>{{ $t('ui.api_account_mode_guide.settings_title') }}</h3>
          <dl class="api-account-mode-guide__rows">
            <div v-for="[field, status] in rows" :key="field" class="api-account-mode-guide__row">
              <dt>
                {{ $t(`ui.api_account_mode_guide.fields.${field}`) }}
                <span class="api-account-mode-guide__badge" :class="`is-${status}`">
                  {{ $t(`ui.api_account_mode_guide.status.${status}`) }}
                </span>
              </dt>
              <dd>
                <strong>{{ $t(`${exchangeKey}.${field}.value`) }}</strong>
                <p>{{ $t(`${exchangeKey}.${field}.detail`) }}</p>
              </dd>
            </div>
          </dl>
        </section>

        <div class="api-account-mode-guide__side">
          <section class="api-account-mode-guide__prohibited">
            <h3>{{ $t('ui.api_account_mode_guide.prohibited_title') }}</h3>
            <ul>
              <li v-for="mode in prohibitedModes" :key="mode">{{ mode }}</li>
            </ul>
          </section>

          <section class="api-account-mode-guide__rationale">
            <h3>{{ $t('ui.api_account_mode_guide.rationale_title') }}</h3>
            <p>{{ $t(`${exchangeKey}.rationale`) }}</p>
            <p v-if="exchangeId !== 'hyperliquid'">
              {{ $t('ui.api_account_mode_guide.derivatives_rationale') }}
            </p>
          </section>
        </div>
      </div>
    </div>

    <template v-if="automatic" #footer>
      <footer class="navigation-dialog-confirmation">
        <div class="navigation-dialog-confirmation__countdown">
          <span
            v-if="secondsLeft > 0"
            id="api-account-mode-guide-countdown"
            role="timer"
          >
            {{ $t('ui.api_account_mode_guide.countdown', { duration: READING_SECONDS, seconds: secondsLeft }) }}
          </span>
        </div>
        <button
          type="button"
          class="navigation-dialog-confirmation__button"
          :disabled="secondsLeft > 0"
          :aria-describedby="secondsLeft > 0 ? 'api-account-mode-guide-countdown' : undefined"
          @click="dismiss"
        >
          {{ $t('ui.api_account_mode_guide.confirm') }}
        </button>
      </footer>
    </template>
  </NavigationDialog>
</template>

<style scoped src="@/assets/styles/navigation-dialog-confirm.css"></style>
<style scoped>
.api-account-mode-guide {
  --guide-required: color-mix(in srgb, var(--accent-gold) 62%, var(--text-primary));
  --guide-supported: color-mix(in srgb, var(--accent-green-base) 62%, var(--text-primary));
  --guide-fixed: color-mix(in srgb, var(--accent-blue-base) 70%, var(--text-primary));
  --guide-prohibited: color-mix(in srgb, var(--accent-red-base) 72%, var(--text-primary));
  width: min(100%, 1080px);
  margin-inline: auto;
  display: grid;
  gap: clamp(18px, 3vw, 28px);
  line-height: 1.6;
}

.api-account-mode-guide p {
  margin: 0;
  color: var(--text-secondary);
}

.api-account-mode-guide__notice {
  display: grid;
  gap: 6px;
  padding: clamp(14px, 2vw, 22px);
  border-inline-start: 3px solid var(--accent-gold);
  border-radius: 6px;
  background: color-mix(in srgb, var(--accent-gold) 8%, var(--bg-card));
}

.api-account-mode-guide__notice strong {
  font-size: clamp(16px, 2vw, 20px);
}

.api-account-mode-guide__columns {
  display: grid;
  grid-template-columns: minmax(0, 1.65fr) minmax(0, 1fr);
  align-items: start;
  gap: clamp(16px, 3vw, 28px);
}

.api-account-mode-guide__settings,
.api-account-mode-guide__side {
  display: grid;
  gap: 12px;
}

.api-account-mode-guide h3 {
  margin: 0;
  font-size: 1.05em;
}

.api-account-mode-guide__rows {
  margin: 0;
  border: 1px solid var(--border-color);
  border-radius: 10px;
}

.api-account-mode-guide__row {
  display: grid;
  grid-template-columns: minmax(135px, 1fr) minmax(0, 3fr);
  gap: 10px 20px;
  padding: 16px 18px;
}

.api-account-mode-guide__row + .api-account-mode-guide__row {
  border-top: 1px solid var(--border-color);
}

.api-account-mode-guide__row dt {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  align-content: start;
  gap: 5px 8px;
  color: var(--text-secondary);
}

.api-account-mode-guide__row dd {
  display: grid;
  gap: 4px;
  margin: 0;
}

.api-account-mode-guide__badge {
  --badge-color: var(--guide-fixed);
  padding-inline: 7px;
  border: 1px solid color-mix(in srgb, var(--badge-color) 40%, var(--border-color));
  border-radius: 999px;
  background: color-mix(in srgb, var(--badge-color) 9%, var(--bg-card));
  color: var(--badge-color);
  font-size: 11px;
  font-weight: 700;
}

.api-account-mode-guide__badge.is-required {
  --badge-color: var(--guide-required);
}

.api-account-mode-guide__badge.is-supported {
  --badge-color: var(--guide-supported);
}

.api-account-mode-guide__prohibited {
  display: grid;
  gap: 8px;
  padding: 14px 16px;
  border: 1px solid color-mix(in srgb, var(--guide-prohibited) 34%, var(--border-color));
  border-radius: 10px;
  background: color-mix(in srgb, var(--guide-prohibited) 7%, var(--bg-card));
}

.api-account-mode-guide__prohibited h3,
.api-account-mode-guide__prohibited li::marker {
  color: var(--guide-prohibited);
}

.api-account-mode-guide__prohibited ul {
  display: grid;
  gap: 3px;
  margin: 0;
  padding-inline-start: 1.2em;
}

.api-account-mode-guide__rationale {
  display: grid;
  gap: 8px;
  padding: 14px 16px;
  border: 1px solid var(--border-color);
  border-radius: 10px;
}

@media (max-width: 760px) {
  .api-account-mode-guide__columns {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 480px) {
  .api-account-mode-guide__row {
    grid-template-columns: 1fr;
  }
}
</style>
