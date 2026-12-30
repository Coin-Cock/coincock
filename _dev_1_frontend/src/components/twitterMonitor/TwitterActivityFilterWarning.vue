<script setup>
defineProps({
  filterLabel: { type: String, required: true },
  freeDeleteEvent: Boolean,
  highlightFilter: Boolean,
})
</script>

<template>
  <div class="tt-note" style="color: var(--accent-red)">
    <i18n-t v-if="highlightFilter" keypath="ui.app.text.twitter_monitor_activity_local_filter_charge_warning"
      tag="span" scope="global">
      <template #filter><strong class="filter-label">{{ filterLabel }}</strong></template>
    </i18n-t>
    <template v-else>
      {{ $t('ui.app.text.twitter_monitor_activity_local_filter_charge_warning', { filter: filterLabel }) }}
    </template>
    <div v-if="freeDeleteEvent">{{ $t('ui.app.text.twitter_monitor_history_activity_delete_free') }}</div>
  </div>
</template>

<style scoped>
.filter-label {
  color: var(--text-primary);
  font-size: inherit;
}
</style>
