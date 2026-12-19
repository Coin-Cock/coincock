<script setup>
import { computed, onUnmounted, ref } from 'vue'
import { onPageRefreshMounted as onMounted } from '@/composables/app/usePageRefresh'
import { useI18n } from 'vue-i18n'
import InfoIcon from '@/components/shared/InfoIcon.vue'
import { useSettingsSaveTemplates } from '@/composables/user/useSettingsSaveTemplates'

const { t } = useI18n()
const {
  templates,
  templatesLoading,
  templateActionLoading,
  deletingTemplateId,
  restoringDefaults,
  lastAppliedTemplateAlias,
  templateStatusMode,
  templateStatusAlias,
  refreshTemplateList,
  getTemplateExportPayload,
  importTemplateFromPayload,
  saveCurrentTemplate,
  applyTemplate,
  deleteTemplate,
  restoreAllDefaultSettings,
} = useSettingsSaveTemplates()

const containerRef = ref(null)
const dropdownOpen = ref(false)
const importInputRef = ref(null)
const isBusy = computed(
  () =>
    templatesLoading.value ||
    templateActionLoading.value ||
    restoringDefaults.value ||
    templateStatusMode.value === 'applying_template' ||
    templateStatusMode.value === 'restoring_defaults',
)

const triggerLabel = computed(() => {
  if (templateStatusMode.value === 'applying_template') {
    return t('ui.app.text.settings_save_templates_applying_label_param0', {
      p0: templateStatusAlias.value,
    })
  }
  if (templateStatusMode.value === 'restoring_defaults') {
    return t('ui.app.text.settings_save_templates_restoring_defaults_label')
  }
  if (templateStatusMode.value === 'restored_defaults') {
    return t('ui.app.text.settings_save_templates_restored_defaults_label')
  }
  if (templateStatusMode.value === 'imported_template') {
    return t('ui.app.text.settings_save_templates_imported_label_param0', {
      p0: templateStatusAlias.value,
    })
  }

  const appliedAlias = String(templateStatusAlias.value || lastAppliedTemplateAlias.value || '').trim()
  if (templateStatusMode.value === 'applied_template' && appliedAlias) {
    return t('ui.app.text.settings_save_templates_applied_label_param0', {
      p0: appliedAlias,
    })
  }

  return t('ui.app.text.settings_save_templates_blank_option')
})

const toggleDropdown = () => {
  if (isBusy.value) return
  dropdownOpen.value = !dropdownOpen.value
}

const closeMenus = () => {
  dropdownOpen.value = false
}

const handleClickOutside = (event) => {
  if (containerRef.value && !containerRef.value.contains(event.target)) {
    closeMenus()
  }
}

const handleApplyTemplate = async (templateId, alias = '') => {
  if (isBusy.value) return
  const id = String(templateId || '').trim()
  if (!id) {
    closeMenus()
    return
  }
  closeMenus()
  try {
    await applyTemplate(id, { alias })
  } catch (error) {
    alert(error?.response?.data?.detail || error?.message || t('ui.app.text.settings_save_templates_apply_failed'))
  }
}

const buildExportFileName = (alias) => {
  const safeAlias =
    String(alias || '')
      .trim()
      .replace(/[\\/:*?"<>|]/g, '_') || 'template'
  return `${safeAlias}.trade-settings-template.json`
}

const handleExportTemplate = async (templateId, alias = '', event) => {
  event?.stopPropagation?.()
  if (isBusy.value) return
  const id = String(templateId || '').trim()
  if (!id) return

  try {
    const exportPayload = await getTemplateExportPayload(id)
    const blob = new Blob([JSON.stringify(exportPayload, null, 2)], {
      type: 'application/json;charset=utf-8',
    })
    const objectUrl = URL.createObjectURL(blob)
    const downloadLink = document.createElement('a')
    downloadLink.href = objectUrl
    downloadLink.download = buildExportFileName(alias)
    document.body.appendChild(downloadLink)
    downloadLink.click()
    downloadLink.remove()
    URL.revokeObjectURL(objectUrl)
    closeMenus()
  } catch (error) {
    alert(error?.response?.data?.detail || error?.message || t('ui.app.text.settings_save_templates_export_failed'))
  }
}

const handleImportClick = () => {
  if (isBusy.value) return
  closeMenus()
  importInputRef.value?.click()
}

const handleImportFileChange = async (event) => {
  const inputElement = event?.target
  const file = inputElement?.files?.[0]

  if (inputElement) {
    inputElement.value = ''
  }
  if (!file) return

  try {
    const rawText = await file.text()
    const payload = JSON.parse(rawText)
    await importTemplateFromPayload(payload)
    closeMenus()
  } catch (error) {
    alert(error?.response?.data?.detail || error?.message || t('ui.app.text.settings_save_templates_import_failed'))
  }
}

const isTemplateAliasExistsError = (error) => {
  if (Number(error?.response?.status) !== 409) return false
  const method = String(error?.config?.method || error?.response?.config?.method || '').toLowerCase()
  const url = String(error?.config?.url || error?.response?.config?.url || '')
  return method === 'post' && url.includes('/settings/save-templates')
}

const handleSaveTemplate = async () => {
  closeMenus()
  const alias = String(
    prompt(t('ui.app.text.settings_save_templates_save_prompt'), '') || '',
  ).trim()
  if (!alias) return

  try {
    await saveCurrentTemplate(alias)
  } catch (error) {
    const detail = error?.response?.data?.detail || error?.message || ''
    if (isTemplateAliasExistsError(error)) {
      const shouldOverwrite = confirm(
        t('ui.app.text.settings_save_templates_overwrite_confirm_param0', { p0: alias }),
      )
      if (!shouldOverwrite) return
      try {
        await saveCurrentTemplate(alias, { overwrite: true })
      } catch (overwriteError) {
        alert(
          overwriteError?.response?.data?.detail ||
            overwriteError?.message ||
            t('ui.app.text.settings_save_templates_save_failed'),
        )
      }
      return
    }
    alert(detail || t('ui.app.text.settings_save_templates_save_failed'))
  }
}

const handleDeleteTemplate = async (template, event) => {
  event?.stopPropagation?.()
  const alias = String(template?.alias || '').trim()
  if (!alias) return
  if (!confirm(t('ui.app.text.settings_save_templates_delete_confirm_param0', { p0: alias }))) {
    return
  }
  try {
    await deleteTemplate(template.id)
  } catch (error) {
    alert(error?.response?.data?.detail || error?.message || t('ui.app.text.settings_save_templates_delete_failed'))
  }
}

const handleRestoreDefaults = async () => {
  if (!confirm(t('ui.app.text.settings_save_templates_restore_defaults_confirm'))) return
  try {
    await restoreAllDefaultSettings()
    closeMenus()
  } catch (error) {
    alert(error?.response?.data?.detail || error?.message || t('ui.app.text.settings_save_templates_restore_defaults_failed'))
  }
}

onMounted(() => {
  document.addEventListener('click', handleClickOutside)
  return refreshTemplateList().catch((error) => {
    alert(error?.response?.data?.detail || error?.message || t('ui.app.text.settings_save_templates_load_failed'))
  })
})

onUnmounted(() => {
  document.removeEventListener('click', handleClickOutside)
})
</script>

<template>
  <section class="trade-panel settings-panel-preferences__panel">
    <section class="settings-panel-preferences__setting settings-save-templates" ref="containerRef">
      <div class="premium-setting-header settings-save-templates__header">
        <div class="settings-save-templates__title-row">
          <h3 class="premium-setting-title">
            {{ $t('ui.app.text.settings_save_templates_title') }}
          </h3>
          <InfoIcon width="360px" align="right">
            <div class="tt-desc">
              {{ $t('ui.app.text.settings_save_templates_info_desc') }}
            </div>
            <div class="tt-divider-small"></div>
            <div class="tt-item">{{ $t('ui.app.text.settings_save_templates_info_item_1') }}</div>
            <div class="tt-item">{{ $t('ui.app.text.settings_save_templates_info_item_2') }}</div>
            <div class="tt-item">{{ $t('ui.app.text.settings_save_templates_info_item_3') }}</div>
          </InfoIcon>
        </div>
        <p v-if="$t('ui.app.text.settings_save_templates_description')" class="premium-setting-desc">
          {{ $t('ui.app.text.settings_save_templates_description') }}
        </p>
      </div>

      <div class="settings-save-templates__controls">
        <div
          class="settings-save-templates__select"
          :class="{ 'is-open': dropdownOpen, 'is-disabled': isBusy }"
        >
          <button
            type="button"
            class="settings-save-templates__trigger"
            :disabled="isBusy"
            @click="toggleDropdown"
          >
            <span
              class="settings-save-templates__trigger-label"
              :class="{ 'is-placeholder': templateStatusMode === 'idle' && !lastAppliedTemplateAlias }"
            >
              {{ triggerLabel }}
            </span>
            <svg viewBox="0 0 1024 1024" width="10" height="10" aria-hidden="true">
              <path
                d="M831.68 340.688l-296 296a31.968 31.968 0 0 1-45.248 0l-296-296a32 32 0 0 1 45.248-45.248L513.04 564.752l273.408-273.408a32 32 0 0 1 45.248 45.248z"
                fill="currentColor"
              ></path>
            </svg>
          </button>

          <div v-if="dropdownOpen" class="settings-save-templates__menu">
            <button
              type="button"
              class="settings-save-templates__option settings-save-templates__option--blank"
              v-option-title
              :disabled="isBusy"
              @click="handleApplyTemplate('')"
            >
              <span class="settings-save-templates__option-label">
                {{ $t('ui.app.text.settings_save_templates_blank_option') }}
              </span>
            </button>

            <div
              v-for="template in templates"
              :key="template.id"
              class="settings-save-templates__option"
              v-option-title="template.alias"
              :class="{ 'is-disabled': isBusy }"
              @click="handleApplyTemplate(template.id, template.alias)"
            >
              <span class="settings-save-templates__option-label">{{ template.alias }}</span>
              <div class="settings-save-templates__option-actions" title="">
                <button
                  type="button"
                  class="settings-save-templates__icon-btn"
                  :disabled="isBusy"
                  :title="$t('ui.app.text.settings_save_templates_export_option_tooltip')"
                  @click="handleExportTemplate(template.id, template.alias, $event)"
                >
                  <svg viewBox="0 0 24 24" width="14" height="14" aria-hidden="true">
                    <path
                      d="M4 12C4 16.4183 7.58172 20 12 20C16.4183 20 20 16.4183 20 12"
                      stroke="currentColor"
                      stroke-width="1.5"
                      stroke-linecap="round"
                    />
                    <path
                      d="M12 14L12 4M12 4L15 7M12 4L9 7"
                      stroke="currentColor"
                      stroke-width="1.5"
                      stroke-linecap="round"
                      stroke-linejoin="round"
                    />
                  </svg>
                </button>
                <button
                  type="button"
                  class="settings-save-templates__delete-btn"
                  :disabled="isBusy || deletingTemplateId === template.id"
                  :title="$t('ui.app.text.settings_save_templates_delete_button')"
                  @click="handleDeleteTemplate(template, $event)"
                >
                  ×
                </button>
              </div>
            </div>
          </div>
        </div>

        <div class="settings-save-templates__actions">
          <button
            type="button"
            class="settings-save-templates__action-btn settings-save-templates__action-btn--compact"
            :disabled="isBusy"
            :title="$t('ui.app.text.settings_save_templates_import_button_tooltip')"
            @click="handleImportClick"
          >
            {{ $t('ui.app.text.settings_save_templates_import_button') }}
          </button>

          <button
            type="button"
            class="settings-save-templates__action-btn"
            :disabled="isBusy"
            @click="handleSaveTemplate"
          >
            {{ $t('ui.app.text.settings_save_templates_save_button') }}
          </button>

          <button
            type="button"
            class="settings-save-templates__action-btn"
            :disabled="isBusy"
            @click="handleRestoreDefaults"
          >
            {{ $t('ui.app.text.settings_save_templates_restore_defaults_button') }}
          </button>
        </div>
      </div>

      <input
        ref="importInputRef"
        class="settings-save-templates__file-input"
        type="file"
        accept="application/json,.json"
        @change="handleImportFileChange"
      />
    </section>
  </section>
</template>

<style scoped>
.settings-save-templates__header {
  gap: 6px;
}

.settings-save-templates__title-row {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}

.settings-save-templates__controls {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 8px;
  align-items: center;
}

.settings-save-templates__select {
  position: relative;
  width: 100%;
  min-width: 0;
}

.settings-save-templates__select.is-disabled {
  opacity: 0.72;
}

.settings-save-templates__trigger {
  width: 100%;
  min-height: 0;
  padding: 3px 10px;
  border: 1px solid var(--border-color);
  border-radius: 6px;
  background: var(--bg-input);
  color: var(--text-primary);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  cursor: pointer;
  font-size: 11px;
  line-height: 1.2;
  transition: all 0.2s;
}

.settings-save-templates__trigger:disabled {
  cursor: not-allowed;
}

.settings-save-templates__trigger-label {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  text-align: left;
}

.settings-save-templates__trigger-label.is-placeholder {
  color: var(--text-tertiary);
}

.settings-save-templates__menu {
  position: absolute;
  top: calc(100% + 4px);
  left: 0;
  right: 0;
  z-index: 30;
  display: flex;
  flex-direction: column;
  max-height: 220px;
  overflow-y: auto;
  border: 1px solid var(--border-color);
  border-radius: 6px;
  background: color-mix(in srgb, var(--bg-input) 92%, black 8%);
  box-shadow: 0 6px 14px rgba(0, 0, 0, 0.16);
  scrollbar-width: thin;
  scrollbar-color: var(--text-tertiary) transparent;
}

.settings-save-templates__menu::-webkit-scrollbar {
  width: 4px;
}

.settings-save-templates__menu::-webkit-scrollbar-track {
  background: transparent;
}

.settings-save-templates__menu::-webkit-scrollbar-thumb {
  background-color: var(--text-tertiary);
  border-radius: 4px;
}

.settings-save-templates__menu::-webkit-scrollbar-thumb:hover {
  background-color: var(--text-secondary);
}

.settings-save-templates__option {
  width: 100%;
  min-height: 28px;
  padding: 2px 6px 2px 10px;
  border: none;
  background: transparent;
  color: var(--text-primary);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  cursor: pointer;
  font-size: 11px;
  line-height: 1.2;
}

.settings-save-templates__option:hover:not(.is-disabled) {
  background: color-mix(in srgb, var(--bg-segment) 78%, var(--bg-input) 22%);
}

.settings-save-templates__option.is-disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.settings-save-templates__option--blank {
  border-bottom: 1px solid color-mix(in srgb, var(--border-color) 72%, transparent);
}

.settings-save-templates__option-label {
  flex: 1 1 auto;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.settings-save-templates__option-actions {
  flex: 0 0 auto;
  margin-left: auto;
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.settings-save-templates__delete-btn {
  width: 18px;
  height: 18px;
  border: none;
  border-radius: 4px;
  background: transparent;
  color: var(--text-secondary);
  cursor: pointer;
  flex-shrink: 0;
  padding: 0;
  font-size: 12px;
  line-height: 1;
}

.settings-save-templates__delete-btn:hover:not(:disabled) {
  color: var(--accent-red);
  background: color-mix(in srgb, var(--accent-red) 12%, transparent);
}

.settings-save-templates__actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.settings-save-templates__action-btn--compact {
  justify-self: start;
}

.settings-save-templates__action-btn {
  flex: 0 0 auto;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 0;
  width: auto;
  padding: 3px 10px;
  border-radius: 6px;
  border: 1px solid var(--border-color);
  background: var(--bg-input);
  color: var(--text-secondary);
  font-size: 11px;
  line-height: 1.2;
  white-space: nowrap;
  cursor: pointer;
  transition: all 0.2s;
}

.settings-save-templates__action-btn--compact {
  width: auto;
  min-width: 0;
  padding-inline: 8px;
}

.settings-save-templates__action-btn:hover:not(:disabled) {
  border-color: var(--accent-gold);
  color: var(--accent-gold);
  background-color: rgba(252, 213, 53, 0.1);
}

.settings-save-templates__action-btn:disabled {
  opacity: 0.55;
  color: var(--text-tertiary);
  cursor: not-allowed;
}

.settings-save-templates__icon-btn {
  width: 18px;
  height: 18px;
  border: none;
  border-radius: 4px;
  background: transparent;
  color: var(--text-secondary);
  cursor: pointer;
  flex-shrink: 0;
  padding: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.settings-save-templates__icon-btn:hover:not(:disabled) {
  color: var(--accent-gold);
  background: color-mix(in srgb, var(--accent-gold) 10%, transparent);
}

.settings-save-templates__icon-btn:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.settings-save-templates__file-input {
  display: none;
}

@media (max-width: 860px) {
  .settings-save-templates__controls {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
