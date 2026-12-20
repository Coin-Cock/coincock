<script setup>
import { OFFICIAL_NOTICE_PRIORITIES } from '@/views/guide/notifications/officialNotifications'
import {
  noticePopupPriorities, setNoticePopupPriorities,
} from '@/views/guide/notifications/noticePopupPreferences'

function togglePriority(priority, checked) {
  const selected = noticePopupPriorities.value
  setNoticePopupPriorities(checked ? [...selected, priority] : selected.filter((item) => item !== priority))
}
</script>

<template>
  <section class="trade-panel settings-panel-preferences__panel">
    <section class="settings-panel-preferences__setting" aria-labelledby="notice-popup-settings-title">
      <div class="premium-setting-header">
        <h3 id="notice-popup-settings-title" class="premium-setting-title">
          {{ $t('ui.notification_center.popup_settings_title') }}
        </h3>
      </div>
      <div class="settings-panel-preferences__chip-row">
        <template v-for="priority in OFFICIAL_NOTICE_PRIORITIES" :key="priority">
          <input
            :id="`notice-popup-${priority}`"
            class="account-radio-input"
            type="checkbox"
            :checked="noticePopupPriorities.includes(priority)"
            @change="togglePriority(priority, $event.target.checked)"
          />
          <label :for="`notice-popup-${priority}`" class="account-radio-label settings-panel-preferences__chip-label">
            {{ $t(`ui.notification_center.priority_${priority}`) }}
          </label>
        </template>
      </div>
    </section>
  </section>
</template>
