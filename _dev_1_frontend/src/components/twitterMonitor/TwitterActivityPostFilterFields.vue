<script setup>
import { computed, useId } from 'vue'
import ConditionMultiSelect from '@/components/shared/ConditionMultiSelect.vue'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import TwitterActivityFilterWarning from './TwitterActivityFilterWarning.vue'
import { tGlobal } from '@/i18n'
import { getTwitterContentModeLabel, twitterContentModeOptions } from './twitterContentModes'
import { getTwitterMonitorTooltipTokenSegmentClass, getTwitterMonitorTooltipTokenSegments } from './twitterMonitorTooltipTokens'
import {
  TWITTER_ACTIVITY_IDENTITY_TYPES,
  TWITTER_ACTIVITY_POST_FILTER_I18N as prefix,
  TWITTER_ACTIVITY_POST_TYPE_LABEL_KEYS,
  TWITTER_ACTIVITY_POST_TYPES,
  canFilterTwitterActivityIdentity,
  getTwitterActivityPostTypes,
} from './twitterActivityPostFilter'

const props = defineProps({
  creation: Boolean,
  disabled: Boolean,
  keywordFilterEnabled: Boolean,
})
const filter = defineModel({ type: Object, required: true })
const identityId = useId()
const options = computed(() => twitterContentModeOptions.map(({ id }) => ({
  id,
  label: getTwitterContentModeLabel(id),
  dividerAfter: id === 'all',
})))
const postTypes = computed(() => getTwitterActivityPostTypes(filter.value.post_type))
const showIdentity = computed(() => canFilterTwitterActivityIdentity(filter.value.post_type))
const togglePostType = ({ id }) => {
  const selected = postTypes.value.includes('all') ? [] : postTypes.value
  const next = id === 'all' ? ['all'] : selected.includes(id)
    ? selected.filter((item) => item !== id)
    : [...selected, id]
  const postType = getTwitterActivityPostTypes(next.join(',')).join(',')
  filter.value = {
    ...filter.value,
    post_type: postType,
    identity_value: canFilterTwitterActivityIdentity(postType) ? filter.value.identity_value : '',
  }
}
const identityValue = computed({
  get: () => filter.value.identity_value,
  set: (value) => {
    filter.value = { ...filter.value, identity_value: value }
  },
})
const identityType = computed(() => filter.value.identity_type)
const identityTypeLabel = computed(() => ({
  username: '@',
  user_id: 'user_id',
  display_name: tGlobal(prefix + 'display_name'),
})[identityType.value])
const identityTarget = computed(() => tGlobal(prefix + 'target_' + (
  postTypes.value.length === 1 && !postTypes.value.includes('all') ? postTypes.value[0] : 'selected'
)))
const identityPrompt = computed(() => getTwitterMonitorTooltipTokenSegments(
  tGlobal(prefix + 'identity_' + identityType.value, { target: identityTarget.value }),
))
const identityScopeNote = computed(() => getTwitterMonitorTooltipTokenSegments(
  tGlobal(prefix + 'identity_all_note'),
))
const identityTypeNote = computed(() => getTwitterMonitorTooltipTokenSegments(
  tGlobal(prefix + 'identity_' + identityType.value + '_note'),
))
const cycleIdentityType = () => {
  const index = TWITTER_ACTIVITY_IDENTITY_TYPES.indexOf(identityType.value)
  filter.value = {
    ...filter.value,
    identity_type: TWITTER_ACTIVITY_IDENTITY_TYPES[(index + 1) % TWITTER_ACTIVITY_IDENTITY_TYPES.length],
    identity_value: '',
  }
}
</script>

<template>
  <div
    class="activity-post-filter"
    :class="{ 'activity-post-filter--creation': props.creation }"
  >
    <div class="activity-post-filter__type">
      <div class="activity-post-filter__label-row">
        <span>{{ $t(prefix + 'type_label') }}</span>
        <InfoIcon align="right" width="420px">
          <div class="tt-desc activity-post-filter__notes">
            <p v-for="type in TWITTER_ACTIVITY_POST_TYPES" :key="type">
              <strong>{{ $t(TWITTER_ACTIVITY_POST_TYPE_LABEL_KEYS[type]) }}</strong>
              <span>{{ $t(prefix + 'text_separator') }}</span>
              {{ $t(prefix + (props.keywordFilterEnabled ? 'text_' : 'classification_') + type) }}
            </p>
          </div>
          <TwitterActivityFilterWarning :filter-label="$t(prefix + 'type_label')" />
        </InfoIcon>
      </div>
      <ConditionMultiSelect
        class="activity-post-filter__control"
        :options="options"
        :selected-ids="postTypes"
        selection-separator=", "
        :disabled="props.disabled"
        @toggle-item="togglePostType"
      />
    </div>
    <div v-if="showIdentity" class="activity-post-filter__identity">
      <div class="activity-post-filter__label-row">
        <label :for="identityId">{{ $t(prefix + 'identity_label') }}</label>
        <InfoIcon align="right" width="420px">
          <div class="tt-desc activity-post-filter__notes">
            <p v-if="postTypes.includes('all') || postTypes.includes('post')">
              <span
                v-for="(segment, index) in identityScopeNote"
                :key="index"
                :class="getTwitterMonitorTooltipTokenSegmentClass(segment)"
              >{{ segment.text }}</span>
            </p>
            <p>
              <span
                v-for="(segment, index) in identityPrompt"
                :key="index"
                :class="getTwitterMonitorTooltipTokenSegmentClass(segment)"
              >{{ segment.text }}</span>
            </p>
            <p>
              <span
                v-for="(segment, index) in identityTypeNote"
                :key="index"
                :class="getTwitterMonitorTooltipTokenSegmentClass(segment)"
              >{{ segment.text }}</span>
            </p>
            <p>{{ $t(prefix + 'identity_optional') }}</p>
          </div>
          <TwitterActivityFilterWarning :filter-label="$t(prefix + 'identity_label')" />
        </InfoIcon>
      </div>
      <div class="input-wrapper activity-post-filter__control" :class="{ disabled: props.disabled }">
        <button
          type="button"
          data-order-entry-unit
          class="activity-post-filter__identity-mode"
          :title="identityTypeLabel + ' · ' + $t(prefix + 'identity_switch')"
          :aria-label="$t(prefix + 'identity_switch') + ' ' + identityTypeLabel"
          :disabled="props.disabled"
          @click="cycleIdentityType"
        >{{ identityTypeLabel }}</button>
        <input
          :id="identityId"
          v-model="identityValue"
          class="no-border"
          type="text"
          :inputmode="identityType === 'user_id' ? 'numeric' : 'text'"
          autocomplete="off"
          :placeholder="$t(prefix + 'placeholder_' + identityType)"
          :disabled="props.disabled"
        />
      </div>
    </div>
  </div>
</template>

<style scoped>
.activity-post-filter {
  display: flex;
  flex-wrap: wrap;
  gap: 11px 14px;
}

.activity-post-filter > div {
  display: grid;
  grid-template-rows: minmax(var(--order-entry-label-height, 18px), auto) 40px;
  row-gap: var(--order-entry-label-gap, 4px);
  flex: 1 1 180px;
  min-width: 0;
}

.activity-post-filter--creation { display: contents; }
.activity-post-filter--creation > div { grid-column: 1 / span 2; }
.activity-post-filter--creation .activity-post-filter__type { grid-row: 2; }
.activity-post-filter--creation .activity-post-filter__identity { grid-row: 3; }

.activity-post-filter__label-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  min-height: var(--order-entry-label-height, 18px);
  line-height: var(--order-entry-label-height, 18px);
  color: var(--text-secondary);
  font-size: 12px;
}

.activity-post-filter__label-row > label {
  margin: 0;
}

.activity-post-filter__control {
  height: 40px;
  min-width: 0;
}

.activity-post-filter__identity-mode {
  margin-inline-end: 8px;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--text-secondary);
  cursor: pointer;
}

.activity-post-filter__identity-mode:hover { color: var(--accent-gold); }
.activity-post-filter__notes { line-height: 1.55; }
.activity-post-filter__notes p { margin: 0; }
.activity-post-filter__notes p + p { margin-top: 6px; }
.activity-post-filter__notes strong { color: var(--text-primary); font-weight: 700; }
.activity-post-filter__notes strong + span { white-space: pre; }

</style>
<style scoped src="./twitter-monitor-tooltip-tokens.css"></style>
