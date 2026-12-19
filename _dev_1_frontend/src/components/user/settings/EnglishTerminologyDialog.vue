<script setup>
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import NavigationDialog from '@/components/shared/NavigationDialog.vue'

const open = defineModel({ type: Boolean, required: true })
const { t, tm, rt } = useI18n()

const abbreviationColumns = computed(() => {
  const entries = tm('ui.english_terminology.entries')
    .map(([abbreviation, fullTerm]) => [rt(abbreviation), rt(fullTerm)])
    .sort(([left], [right]) => {
      const periodOrder = Number(left.endsWith('.')) - Number(right.endsWith('.'))
      return periodOrder || left.localeCompare(right, 'en')
    })
  const midpoint = Math.ceil(entries.length / 2)
  return [entries.slice(0, midpoint), entries.slice(midpoint)]
})
</script>

<template>
  <NavigationDialog
    v-model="open"
    :title="t('ui.english_terminology.title')"
    :reopen-target="t('ui.english_terminology.reopen_target')"
  >
    <p class="terminology-intro">
      {{ t('ui.english_terminology.description') }}<br />
      {{ t('ui.english_terminology.list_intro') }}
    </p>

    <div class="terminology-columns">
      <dl v-for="(column, index) in abbreviationColumns" :key="index" class="terminology-list">
        <div v-for="[abbreviation, fullTerm] in column" :key="abbreviation" class="terminology-entry">
          <dt>{{ abbreviation }}</dt>
          <dd>{{ fullTerm }}</dd>
        </div>
      </dl>
    </div>
  </NavigationDialog>
</template>

<style scoped>
.terminology-intro {
  margin: 0 0 18px;
  line-height: 1.5;
}

.terminology-columns {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: clamp(10px, 3vw, 36px);
}

.terminology-list {
  min-width: 0;
  margin: 0;
}

.terminology-entry {
  display: flex;
  justify-content: space-between;
  gap: clamp(4px, 1.3vw, 14px);
  padding: 8px 0;
  border-bottom: 1px solid var(--border-color);
}

.terminology-entry dt,
.terminology-entry dd {
  overflow-wrap: anywhere;
}

.terminology-entry dt {
  font-weight: 600;
  text-align: left;
}

.terminology-entry dd {
  margin: 0;
  color: var(--text-secondary);
  text-align: right;
}
</style>
