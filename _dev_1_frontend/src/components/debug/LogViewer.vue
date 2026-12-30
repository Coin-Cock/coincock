<template>
  <div
    v-show="isWindowVisible"
    class="log-viewer-container"
    :class="{ 'log-viewer-container--lightweight': isLightweightMode, 'log-viewer-container--inline': props.inline }"
  >
    <!-- Header -->
    <div class="log-header">
      <div class="header-title">
        <div class="log-source-selector" :class="{ 'is-open': inlineSourceMenuOpen }"
          @focusout="props.inline && !$event.currentTarget.contains($event.relatedTarget) && (inlineSourceMenuOpen = false)"
          @keydown.esc="inlineSourceMenuOpen = false">
          <button
            type="button"
            class="log-source-selector__trigger"
            :aria-label="$t('ui.log_viewer.text.log_source_select')"
            :aria-expanded="props.inline ? inlineSourceMenuOpen : undefined"
            @click="props.inline && (inlineSourceMenuOpen = !inlineSourceMenuOpen)"
          >
            <span class="log-source-selector__triangle" aria-hidden="true"></span>
            <span>{{ currentLogSourceTitle }}</span>
          </button>
          <div class="log-source-selector__menu">
            <button
              v-for="source in availableLogSources"
              :key="source.id"
              type="button"
              class="log-source-selector__option"
              v-option-title
              :class="{ 'is-active': source.id === currentLogSourceId }"
              @click="inlineSourceMenuOpen = false; selectLogSource(source.id)"
            >
              {{ $t(source.titleKey) }}
            </button>
          </div>
        </div>
        <div v-if="!props.inline || currentLogSourceConfig.supportsFilters" class="log-action-group log-action-group-left">
          <!-- Toggle Meta Button -->
          <button
            v-if="!props.inline"
            @click="showMeta = !showMeta"
            class="meta-toggle-btn"
            :class="{ active: showMeta }"
            :title="$t('ui.log_viewer.tooltip.show_slash_hide_details')"
          >
            <!-- Calendar Icon -->
            <svg
              xmlns="http://www.w3.org/2000/svg"
              width="14"
              height="14"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="2"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <rect x="3" y="4" width="18" height="18" rx="2" ry="2"></rect>
              <line x1="16" y1="2" x2="16" y2="6"></line>
              <line x1="8" y1="2" x2="8" y2="6"></line>
              <line x1="3" y1="10" x2="21" y2="10"></line>
            </svg>
          </button>
          <template v-if="currentLogSourceConfig.supportsFilters">
            <span v-if="!props.inline" class="log-header-bus-divider" aria-hidden="true"></span>
            <button
              type="button"
              @click="showAuthLogs = !showAuthLogs"
              class="meta-toggle-btn auth-filter-btn"
              :class="{ active: showAuthLogs }"
              :aria-pressed="showAuthLogs"
              :title="
                showAuthLogs
                  ? $t('ui.log_viewer.tooltip.hide_auth_logs')
                  : $t('ui.log_viewer.tooltip.show_auth_logs')
              "
            >
              <svg
                class="header-auth-icon"
                xmlns="http://www.w3.org/2000/svg"
                viewBox="1 0 14 16"
                preserveAspectRatio="none"
                fill="currentColor"
                aria-hidden="true"
              >
                <path
                  d="m 8.074219 0 c -1.203125 -0.0117188 -2.40625 0.285156 -3.492188 0.890625 c -0.480469 0.269531 -0.652343 0.878906 -0.382812 1.359375 c 0.269531 0.484375 0.878906 0.65625 1.359375 0.386719 c 1.550781 -0.867188 3.4375 -0.847657 4.972656 0.050781 c 1.53125 0.898438 2.46875 2.535156 2.46875 4.3125 v 1 c 0 0.550781 0.449219 1 1 1 s 1 -0.449219 1 -1 v -1 c 0 -0.019531 0 -0.039062 -0.003906 -0.054688 c -0.019532 -2.460937 -1.332032 -4.738281 -3.457032 -5.984374 c -1.070312 -0.628907 -2.265624 -0.9492192 -3.46875 -0.960938 z m -5.199219 2.832031 c -0.066406 0 -0.132812 0.007813 -0.195312 0.023438 c -0.257813 0.058593 -0.484376 0.21875 -0.625 0.445312 c -0.6875 1.109375 -1.054688 2.390625 -1.054688 3.699219 v 5.0625 c 0 0.550781 0.449219 1 1 1 s 1 -0.449219 1 -1 v -5.0625 c 0 -0.933594 0.261719 -1.851562 0.753906 -2.644531 c 0.292969 -0.46875 0.148438 -1.082031 -0.320312 -1.375 c -0.167969 -0.105469 -0.363282 -0.15625 -0.558594 -0.148438 z m 5.125 0.167969 c -2.199219 0 -4 1.800781 -4 4 v 1 c 0 0.550781 0.449219 1 1 1 s 1 -0.449219 1 -1 v -1 c 0 -1.117188 0.882812 -2 2 -2 s 2 0.882812 2 2 v 5 s 0.007812 0.441406 0.175781 0.941406 s 0.5 1.148438 1.117188 1.765625 c 0.390625 0.390625 1.023437 0.390625 1.414062 0 s 0.390625 -1.023437 0 -1.414062 c -0.382812 -0.382813 -0.550781 -0.734375 -0.632812 -0.984375 s -0.074219 -0.308594 -0.074219 -0.308594 v -5 c 0 -2.199219 -1.800781 -4 -4 -4 z m 0 3 c -0.550781 0 -1 0.449219 -1 1 v 5 s 0 0.59375 0.144531 1.320312 c 0.144531 0.726563 0.414063 1.652344 1.148438 2.386719 c 0.390625 0.390625 1.023437 0.390625 1.414062 0 s 0.390625 -1.023437 0 -1.414062 c -0.265625 -0.265625 -0.496093 -0.839844 -0.601562 -1.363281 c -0.105469 -0.523438 -0.105469 -0.929688 -0.105469 -0.929688 v -5 c 0 -0.550781 -0.449219 -1 -1 -1 z m -3 4 c -0.550781 0 -1 0.449219 -1 1 v 3 c 0 0.550781 0.449219 1 1 1 s 1 -0.449219 1 -1 v -3 c 0 -0.550781 -0.449219 -1 -1 -1 z m 9 0 c -0.550781 0 -1 0.449219 -1 1 s 0.449219 1 1 1 s 1 -0.449219 1 -1 s -0.449219 -1 -1 -1 z m 0 0"
                />
              </svg>
            </button>
            <button
              v-if="!props.inline"
              @click="showSettingsLogs = !showSettingsLogs"
              class="meta-toggle-btn settings-filter-btn"
              :class="{ active: showSettingsLogs }"
              :title="
                showSettingsLogs
                  ? $t('ui.log_viewer.tooltip.hide_settings_logs')
                  : $t('ui.log_viewer.tooltip.show_settings_logs')
              "
            >
              <SettingsIcon class="header-settings-icon" />
            </button>
            <button
              @click="showFeedLogs = !showFeedLogs"
              class="meta-toggle-btn feed-filter-btn"
              :class="{ active: showFeedLogs }"
              :title="
                showFeedLogs
                  ? $t('ui.log_viewer.tooltip.hide_feed_subscription_logs')
                  : $t('ui.log_viewer.tooltip.show_feed_subscription_logs')
              "
            >
            <svg
              xmlns="http://www.w3.org/2000/svg"
              width="16"
              height="16"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="1.9"
              stroke-linecap="round"
              stroke-linejoin="round"
              class="feed-sprout-icon"
            >
              <path d="M12 20v-8.2"></path>
              <path d="M12 12c0-4.1 3.1-7.4 7.3-7.8-.3 4.4-3.4 7.8-7.3 7.8"></path>
              <path d="M12 12.6c0-3.1-2.5-5.8-6-6.2.2 3.5 2.8 6.2 6 6.2"></path>
              <path d="M8.8 20h6.4"></path>
            </svg>
            </button>
            <button
              @click="showOrdersLogs = !showOrdersLogs"
              class="meta-toggle-btn orders-filter-btn"
              :class="{ active: showOrdersLogs }"
              :title="
                showOrdersLogs
                  ? $t('ui.log_viewer.tooltip.hide_orders_logs')
                  : $t('ui.log_viewer.tooltip.show_orders_logs')
              "
            >
            <svg
              xmlns="http://www.w3.org/2000/svg"
              width="15"
              height="15"
              viewBox="0 0 1024 1024"
              fill="currentColor"
              class="orders-clipboard-icon"
            >
              <path d="M300 462.4h424.8v48H300v-48zM300 673.6H560v48H300v-48z" />
              <path
                d="M818.4 981.6H205.6c-12.8 0-24.8-2.4-36.8-7.2-11.2-4.8-21.6-11.2-29.6-20-8.8-8.8-15.2-18.4-20-29.6-4.8-12-7.2-24-7.2-36.8V250.4c0-12.8 2.4-24.8 7.2-36.8 4.8-11.2 11.2-21.6 20-29.6 8.8-8.8 18.4-15.2 29.6-20 12-4.8 24-7.2 36.8-7.2h92.8v47.2H205.6c-25.6 0-47.2 20.8-47.2 47.2v637.6c0 25.6 20.8 47.2 47.2 47.2h612c25.6 0 47.2-20.8 47.2-47.2V250.4c0-25.6-20.8-47.2-47.2-47.2H725.6v-47.2h92.8c12.8 0 24.8 2.4 36.8 7.2 11.2 4.8 21.6 11.2 29.6 20 8.8 8.8 15.2 18.4 20 29.6 4.8 12 7.2 24 7.2 36.8v637.6c0 12.8-2.4 24.8-7.2 36.8-4.8 11.2-11.2 21.6-20 29.6-8.8 8.8-18.4 15.2-29.6 20-12 5.6-24 8-36.8 8z"
              />
              <path
                d="M747.2 297.6H276.8V144c0-32.8 26.4-59.2 59.2-59.2h60.8c21.6-43.2 66.4-71.2 116-71.2 49.6 0 94.4 28 116 71.2h60.8c32.8 0 59.2 26.4 59.2 59.2l-1.6 153.6z m-423.2-47.2h376.8V144c0-6.4-5.6-12-12-12H595.2l-5.6-16c-11.2-32.8-42.4-55.2-77.6-55.2-35.2 0-66.4 22.4-77.6 55.2l-5.6 16H335.2c-6.4 0-12 5.6-12 12v106.4z"
              />
            </svg>
          </button>
          <button
            @click="showPositionLogs = !showPositionLogs"
            class="meta-toggle-btn position-filter-btn"
            :class="{ active: showPositionLogs }"
            :title="
              showPositionLogs
                ? $t('ui.log_viewer.tooltip.hide_position_update_logs')
                : $t('ui.log_viewer.tooltip.show_position_update_logs')
            "
          >
            <svg
              xmlns="http://www.w3.org/2000/svg"
              width="14"
              height="14"
              viewBox="0 0 256 256"
              fill="none"
              stroke="currentColor"
              stroke-width="14"
              stroke-linecap="round"
              stroke-linejoin="round"
              class="position-stack-icon"
            >
              <path
                d="M192.14062 42.54736C174.94238 33.1665 152.16357 28 128 28S81.05762 33.1665 63.85938 42.54736C45.894 52.34668 36 65.64746 36 80v96c0 14.35254 9.894 27.65332 27.85938 37.45264C81.05762 222.834 103.83643 228 128 228s46.94238-5.166 64.14062-14.54736C210.106 203.65332 220 190.35254 220 176V80c0-14.35254-9.894-27.65332-27.85938-37.45264ZM67.68994 49.57031C83.7334 40.81934 105.15186 36 128 36s44.2666 4.81934 60.31006 13.57031C203.58691 57.90332 212 68.71 212 80s-8.41309 22.09668-23.68994 30.42969C172.2666 119.18066 150.84814 124 128 124s-44.2666-4.81934-60.31006-13.57031C52.41309 102.09668 44 91.29 44 80s8.41309-22.09668 23.68994-30.42969ZM212 176c0 11.29-8.41309 22.09668-23.68994 30.42969C172.2666 215.18066 150.84814 220 128 220s-44.2666-4.81934-60.31006-13.57031C52.41309 198.09668 44 187.29 44 176v-26.51807c4.69214 5.93213 11.374 11.34229 19.85938 15.97071C81.05762 174.834 103.83643 180 128 180s46.94238-5.166 64.14062-14.54736C200.626 160.82422 207.30786 155.41406 212 149.48193Zm0-48c0 11.29-8.41309 22.09668-23.68994 30.42969C172.2666 167.18066 150.84814 172 128 172s-44.2666-4.81934-60.31006-13.57031C52.41309 150.09668 44 139.29 44 128v-26.51807c4.69214 5.93213 11.374 11.34229 19.85938 15.97071C81.05762 126.8335 103.83643 132 128 132s46.94238-5.1665 64.14062-14.54736C200.626 112.82422 207.30786 107.41406 212 101.48193Z"
              />
            </svg>
          </button>
          <button
            v-if="!props.inline"
            @click="showSlotConfigLogs = !showSlotConfigLogs"
            class="meta-toggle-btn slot-filter-btn"
            :class="{ active: showSlotConfigLogs }"
            :title="
              showSlotConfigLogs
                ? $t('ui.log_viewer.tooltip.hide_position_slot_config_logs')
                : $t('ui.log_viewer.tooltip.show_position_slot_config_logs')
            "
          >
            <svg
              xmlns="http://www.w3.org/2000/svg"
              width="13"
              height="13"
              viewBox="0 0 36 36"
              fill="none"
              stroke="currentColor"
              stroke-width="3"
              stroke-linecap="round"
              stroke-linejoin="round"
              class="slot-puzzle-icon"
            >
              <path
                d="M26.093 4.612c-.498.498-.629.839-.728 1.029c-.66 1.266-1.455 1.676-2.78.351c-.13-.13-4.087-4.267-4.741-5.017c-.427-.49-1.081-.64-1.584-.262c-.38.286-4.035 3.273-5.035 4.507c-.774.955-.8 2.134-.079 2.856c.326.326.727.449 1.151.578c.552.169 1.763.068 2.47.775c1.133 1.133.54 2.924-.917 4.421c-1.497 1.457-3.288 2.05-4.421.917c-.708-.708-.606-1.918-.775-2.47c-.129-.424-.252-.824-.578-1.151c-.721-.721-1.9-.694-2.856.079c-1.235 1-4.221 4.655-4.507 5.035c-.379.503-.228 1.156.262 1.584c.75.654 4.887 4.611 5.017 4.741c1.324 1.324.915 2.12-.351 2.78c-.19.099-.53.229-1.029.728a3.744 3.744 0 0 0 5.295 5.295c.498-.498.629-.839.728-1.029c.66-1.266 1.455-1.676 2.78-.351c.13.13 4.087 4.267 4.741 5.017c.427.49 1.081.64 1.584.262c.38-.286 4.035-3.273 5.035-4.507c.774-.955.8-2.134.079-2.856c-.326-.326-.727-.449-1.151-.578c-.552-.169-1.763-.068-2.47-.775c-1.133-1.133-.54-2.924.917-4.421c1.497-1.457 3.288-2.05 4.421-.917c.708.708.606 1.918.775 2.47c.129.424.252.824.578 1.151c.721.721 1.9.694 2.856-.079c1.235-1 4.221-4.655 4.507-5.035c.379-.503.228-1.156-.262-1.584c-.75-.654-4.887-4.611-5.017-4.741c-1.324-1.324-.915-2.12.351-2.78c.19-.099.53-.229 1.029-.728a3.744 3.744 0 0 0-5.295-5.295z"
              ></path>
            </svg>
          </button>
          <button
            @click="showWickLogs = !showWickLogs"
            class="meta-toggle-btn wick-filter-btn"
            :class="{ active: showWickLogs }"
            :title="
              showWickLogs
                ? $t('ui.log_viewer.tooltip.hide_wick_logs')
                : $t('ui.log_viewer.tooltip.show_wick_logs')
            "
          >
            <span class="strategy-letter-icon wick-letter-icon">W</span>
          </button>
          <button
            @click="showTwapLogs = !showTwapLogs"
            class="meta-toggle-btn twap-filter-btn"
            :class="{ active: showTwapLogs }"
            :title="
              showTwapLogs
                ? $t('ui.log_viewer.tooltip.hide_twap_logs')
                : $t('ui.log_viewer.tooltip.show_twap_logs')
            "
          >
            <span class="strategy-letter-icon twap-letter-icon">T</span>
          </button>
          <button
            @click="showHistoryLogs = !showHistoryLogs"
            class="meta-toggle-btn history-filter-btn"
            :class="{ active: showHistoryLogs }"
            :title="
              showHistoryLogs
                ? $t('ui.log_viewer.tooltip.hide_history_logs')
                : $t('ui.log_viewer.tooltip.show_history_logs')
            "
          >
            <svg
              xmlns="http://www.w3.org/2000/svg"
              width="15"
              height="15"
              viewBox="0 0 24 24"
              fill="none"
              class="history-clock-icon"
            >
              <path
                d="M12 8V12L14.5 14.5"
                stroke="currentColor"
                stroke-width="2.5"
                stroke-linecap="round"
                stroke-linejoin="round"
              />
              <path
                d="M5.60423 5.60423L5.0739 5.0739V5.0739L5.60423 5.60423ZM4.33785 6.87061L3.58786 6.87438C3.58992 7.28564 3.92281 7.61853 4.33408 7.6206L4.33785 6.87061ZM6.87963 7.63339C7.29384 7.63547 7.63131 7.30138 7.63339 6.88717C7.63547 6.47296 7.30138 6.13549 6.88717 6.13341L6.87963 7.63339ZM5.07505 4.32129C5.07296 3.90708 4.7355 3.57298 4.32129 3.57506C3.90708 3.57715 3.57298 3.91462 3.57507 4.32882L5.07505 4.32129ZM3.75 12C3.75 11.5858 3.41421 11.25 3 11.25C2.58579 11.25 2.25 11.5858 2.25 12H3.75ZM16.8755 20.4452C17.2341 20.2378 17.3566 19.779 17.1492 19.4204C16.9418 19.0619 16.483 18.9393 16.1245 19.1468L16.8755 20.4452ZM19.1468 16.1245C18.9393 16.483 19.0619 16.9418 19.4204 17.1492C19.779 17.3566 20.2378 17.2341 20.4452 16.8755L19.1468 16.1245ZM5.14033 5.07126C4.84598 5.36269 4.84361 5.83756 5.13505 6.13191C5.42648 6.42626 5.90134 6.42862 6.19569 6.13719L5.14033 5.07126ZM18.8623 5.13786C15.0421 1.31766 8.86882 1.27898 5.0739 5.0739L6.13456 6.13456C9.33366 2.93545 14.5572 2.95404 17.8017 6.19852L18.8623 5.13786ZM5.0739 5.0739L3.80752 6.34028L4.86818 7.40094L6.13456 6.13456L5.0739 5.0739ZM4.33408 7.6206L6.87963 7.63339L6.88717 6.13341L4.34162 6.12062L4.33408 7.6206ZM5.08784 6.86684L5.07505 4.32129L3.57507 4.32882L3.58786 6.87438L5.08784 6.86684ZM12 3.75C16.5563 3.75 20.25 7.44365 20.25 12H21.75C21.75 6.61522 17.3848 2.25 12 2.25V3.75ZM12 20.25C7.44365 20.25 3.75 16.5563 3.75 12H2.25C2.25 17.3848 6.61522 21.75 12 21.75V20.25ZM16.1245 19.1468C14.9118 19.8483 13.5039 20.25 12 20.25V21.75C13.7747 21.75 15.4407 21.2752 16.8755 20.4452L16.1245 19.1468ZM20.25 12C20.25 13.5039 19.8483 14.9118 19.1468 16.1245L20.4452 16.8755C21.2752 15.4407 21.75 13.7747 21.75 12H20.25ZM6.19569 6.13719C7.68707 4.66059 9.73646 3.75 12 3.75V2.25C9.32542 2.25 6.90113 3.32791 5.14033 5.07126L6.19569 6.13719Z"
                fill="currentColor"
              />
            </svg>
          </button>
          </template>
          <span v-if="!props.inline" class="log-header-bus-divider" aria-hidden="true"></span>
          <!-- Hide Logs Button -->
          <button
            v-if="!props.inline"
            @click="toggleHideLogs"
            class="meta-toggle-btn hide-btn"
            :class="{ active: hiddenCheckpointKey !== null }"
            :title="
              hiddenCheckpointKey !== null
                ? $t('ui.log_viewer.text.unhide_log')
                : $t('ui.log_viewer.text.hide_current_log')
            "
          >
            <!-- Eye (Show) / Eye Off (Hide) -->
            <svg
              v-if="hiddenCheckpointKey === null"
              xmlns="http://www.w3.org/2000/svg"
              width="14"
              height="14"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="2"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"></path>
              <circle cx="12" cy="12" r="3"></circle>
            </svg>
            <svg
              v-else
              xmlns="http://www.w3.org/2000/svg"
              width="14"
              height="14"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="2"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <path
                d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"
              ></path>
              <line x1="1" y1="1" x2="23" y2="23"></line>
            </svg>
          </button>
        </div>
        <div class="log-action-group log-action-group-right">
          <button
            @click="handleCopyVisibleLogs"
            @dblclick="handleCopyAllLogs"
            class="meta-toggle-btn copy-btn"
            :title="$t('ui.log_viewer.tooltip.copy_current_visible_logs')"
          >
            <svg
              xmlns="http://www.w3.org/2000/svg"
              width="14"
              height="14"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="2"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <rect x="9" y="9" width="13" height="13" rx="2" ry="2"></rect>
              <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path>
            </svg>
          </button>
          <!-- Clear Logs Button -->
          <button
            v-if="canClearLogs"
            @click="handleClearLogs"
            class="meta-toggle-btn clear-btn"
            :title="$t(clearLogsLabel)"
            :aria-label="$t(clearLogsLabel)"
          >
            <svg
              xmlns="http://www.w3.org/2000/svg"
              width="14"
              height="14"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="2"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <polyline points="3 6 5 6 21 6"></polyline>
              <path
                d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"
              ></path>
              <line x1="10" y1="11" x2="10" y2="17"></line>
              <line x1="14" y1="11" x2="14" y2="17"></line>
            </svg>
          </button>
          <button
            v-if="props.inline"
            type="button"
            class="meta-toggle-btn"
            :aria-label="$t('ui.entity_log_window.tooltip.close')"
            @click="closeViewer"
          >
            <svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none"
              stroke="currentColor" stroke-width="2" stroke-linecap="round">
              <path d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>
      </div>
      <button v-if="!props.inline" @click="closeViewer" class="close-btn">
        <svg
          xmlns="http://www.w3.org/2000/svg"
          width="16"
          height="16"
          fill="none"
          viewBox="0 0 24 24"
          stroke="currentColor"
        >
          <path
            stroke-linecap="round"
            stroke-linejoin="round"
            stroke-width="2"
            d="M6 18L18 6M6 6l12 12"
          />
        </svg>
      </button>
    </div>

    <!-- Logs Area -->
    <div ref="logsContainer" class="logs-area log-scrollbar" @scroll="handleLogsScroll">
      <div
        v-for="log in displayedLogs"
        :key="log._uid || `${log.seq}-${log.time}-${log.tag}`"
        class="log-line"
        :class="{ 'is-restart': log.isRestart }"
      >
        <template v-if="showLogDetails">
          <span class="log-time">[{{ formatTime(log) }}]</span>
          <button
            type="button"
            class="log-tag log-tag-button"
            :class="[log._tagClass, { active: selectedTagFilter === log._normalizedTag }]"
            :title="
              selectedTagFilter === log._normalizedTag
                ? $t('ui.log_viewer.tooltip.cancel_filter_current_identifier_param0', { p0: log.tag })
                : $t('ui.log_viewer.tooltip.only_show_current_identifier_param0', { p0: log.tag })
            "
            @click="toggleTagFilter(log.tag)"
          >
            [{{ log.tag }}]
          </button>
        </template>
        <!-- Bullet point for clean mode -->
        <span v-else-if="!log.isRestart" class="log-bullet">&bull;</span>
        <span
          class="log-msg"
          :class="{ 'log-msg--update-error': log.tag === 'UPDATE' && /\b(?:error|fatal|failed|failure)\b|失败|致命|错误/i.test(log.msg) }"
        ><span
            v-for="(segment, index) in getLogMessageSegments(log)"
            :key="index"
            :class="{ 'log-market-rule-reference': segment.isMarketRule, 'log-hotkey-reference': segment.isHotkey }"
          >{{ segment.text }}</span></span>
      </div>

      <div v-if="errorMessage" class="error-state">
        {{ errorMessage }}
      </div>
      <div v-else-if="logs.length === 0 && !hasReceivedLogs" class="empty-state">
        {{ $t('ui.log_viewer.text.waiting_log_generated') }}
      </div>

      <!-- Terminal Cursor Effect -->
      <div v-if="props.connectionStatus !== 'disconnected'" class="terminal-cursor-line">
        <span v-if="props.connectionStatus === 'connected'" class="cursor-blink">_</span>
        <span v-else class="cursor-loading">|</span>
      </div>

      <!-- Extra scroll space -->
      <div class="scroll-spacer"></div>
    </div>

    <button
      @click="handleJumpToBottom"
      class="floating-jump-bottom-btn"
      :title="$t('ui.log_viewer.tooltip.bottom')"
      aria-label="jump-to-bottom"
    >
      <svg
        xmlns="http://www.w3.org/2000/svg"
        width="14"
        height="14"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        stroke-width="2"
        stroke-linecap="round"
        stroke-linejoin="round"
      >
        <line x1="12" y1="4" x2="12" y2="16"></line>
        <polyline points="7 11 12 16 17 11"></polyline>
        <line x1="5" y1="20" x2="19" y2="20"></line>
      </svg>
    </button>

    <!-- Restart Markers Timeline -->
    <div
      v-if="currentLogSourceConfig.supportsRestartMarkers && restartMarkers.length > 0"
      class="log-timeline"
    >
      <div class="timeline-track-line"></div>
      <div
        v-for="(marker, idx) in restartMarkers"
        :key="idx"
        class="timeline-marker"
        :style="{ top: marker.top }"
        @click.stop="scrollToLog(marker.index)"
        :title="$t('ui.log_viewer.tooltip.click_jump_restart_location')"
      ></div>
    </div>
  </div>
</template>

<script setup>
import { tGlobal } from '@/i18n'
import { isWebsiteDemo } from '@/websiteDemo/mode'
import { clearDemoLogs, demoLogs, wereDemoLogsCleared } from '@/websiteDemo/logData'
import { useDemoLogLanguage } from '@/websiteDemo/language'
import { publishTradeLogs } from './entityLogs/entityLogData'
import {
  deleteLogBodyCache,
  readLogBodyCache,
  TRADE_LOG_SOURCE as LOG_SOURCE_TRADE,
  writeLogBodyCache,
} from './logBodyCache'
import { ref, onMounted, onUnmounted, nextTick, computed, toRaw, watch } from 'vue'
import api from '@/services/api/client'
import SettingsIcon from '@/components/sidebar/icons/SettingsIcon.vue'
import {
  FRONTEND_POLLING_KEYS,
  FRONTEND_POLLING_SETTINGS_UPDATED_EVENT,
  getFrontendPollingIntervalMs,
} from '@/composables/app/useFrontendPollingSettings'
import { useLogViewerFilterSettings } from '@/composables/app/useLogViewerFilterSettings'
import { formatTimeInAppTimeZone } from '@/utils/appDateTime'
import { sortDiscordMonitorLogs } from '@/components/discordMonitor/discordMonitorLogOrdering'
import { sortTelegramMonitorLogs } from '@/components/telegramMonitor/telegramMonitorLogOrdering'
import { sortTwitterMonitorLogs } from '@/components/twitterMonitor/twitterMonitorLogOrdering'

const PENDING_STANDARD_RESTART_LOG_ACK_STORAGE_KEY = 'trade_pending_standard_restart_log_ack'
const MAX_LOGS_IN_MEMORY = 10000
const MAX_LOGS_FOR_CACHE = 3000
const LOG_CACHE_SAVE_DELAY_MS = 1200
const LIGHTWEIGHT_MODE_LOG_COUNT = 300
const LOG_SOURCE_SELECTED_STORAGE_KEY = 'trade_log_viewer_selected_source'
const LOG_SOURCE_LIFECYCLE = 'lifecycle'
const LOG_SOURCE_TELEGRAM = 'telegram'
const LOG_SOURCE_TWITTER = 'twitter'
const LOG_SOURCE_DISCORD = 'discord'
const LOG_SOURCE_CONFIGS = Object.freeze({
  [LOG_SOURCE_LIFECYCLE]: {
    id: LOG_SOURCE_LIFECYCLE,
    titleKey: 'ui.log_viewer.text.service_lifecycle_log',
    logsEndpoint: '/system/lifecycle/logs',
    hiddenAnchorKey: 'trade_service_lifecycle_log_hidden_anchor_key',
    supportsFilters: false,
    supportsRestartMarkers: false,
    supportsStandardRestartAck: false,
    sortLogs: sortTradeLogsByTime,
  },
  [LOG_SOURCE_TRADE]: {
    id: LOG_SOURCE_TRADE,
    titleKey: 'ui.log_viewer.text.trade_system_log',
    logsEndpoint: '/system/logs',
    clearEndpoint: '/system/logs/clear',
    hiddenAnchorKey: 'trade_log_hidden_anchor_key',
    supportsFilters: true,
    supportsRestartMarkers: true,
    supportsStandardRestartAck: true,
    sortLogs: sortTradeLogsByTime,
    mergeKey: getTradeLogMergeKey,
    restartMarkerTag: 'SYS',
    restartMarkerMessageKey:
      'ui.log_viewer.text.frontend_restart_backend_service_detected_log_stream_created_breakpoint',
  },
  [LOG_SOURCE_TELEGRAM]: {
    id: LOG_SOURCE_TELEGRAM,
    titleKey: 'ui.log_viewer.text.telegram_monitor_log',
    logsEndpoint: '/telegram-monitor/logs',
    clearEndpoint: '/telegram-monitor/logs/clear',
    hiddenAnchorKey: 'trade_telegram_monitor_log_hidden_anchor_key',
    supportsFilters: false,
    supportsRestartMarkers: true,
    supportsStandardRestartAck: false,
    sortLogs: sortTelegramMonitorLogs,
    restartMarkerTag: 'TG-SYS',
    restartMarkerMessageKey:
      'ui.log_viewer.text.frontend_restart_telegram_monitor_service_detected_log_stream_created_breakpoint',
  },
  [LOG_SOURCE_TWITTER]: {
    id: LOG_SOURCE_TWITTER,
    titleKey: 'ui.log_viewer.text.twitter_monitor_log',
    logsEndpoint: '/twitter-monitor/logs',
    clearEndpoint: '/twitter-monitor/logs/clear',
    hiddenAnchorKey: 'trade_twitter_monitor_log_hidden_anchor_key',
    supportsFilters: false,
    supportsRestartMarkers: true,
    supportsStandardRestartAck: false,
    sortLogs: sortTwitterMonitorLogs,
    restartMarkerTag: 'TWITTER-SYS',
    restartMarkerMessageKey:
      'ui.log_viewer.text.frontend_restart_twitter_monitor_service_detected_log_stream_created_breakpoint',
  },
  [LOG_SOURCE_DISCORD]: {
    id: LOG_SOURCE_DISCORD,
    titleKey: 'ui.log_viewer.text.discord_monitor_log',
    logsEndpoint: '/discord-monitor/logs',
    clearEndpoint: '/discord-monitor/logs/clear',
    hiddenAnchorKey: 'trade_discord_monitor_log_hidden_anchor_key',
    supportsFilters: false,
    supportsRestartMarkers: true,
    supportsStandardRestartAck: false,
    sortLogs: sortDiscordMonitorLogs,
    restartMarkerTag: 'DISCORD-SYS',
    restartMarkerMessageKey:
      'ui.log_viewer.text.frontend_restart_discord_monitor_service_detected_log_stream_created_breakpoint',
  },
})

const readStoredLogSourceId = () => {
  if (typeof localStorage === 'undefined') return LOG_SOURCE_TRADE
  const storedSourceId = String(localStorage.getItem(LOG_SOURCE_SELECTED_STORAGE_KEY) || '').trim()
  return LOG_SOURCE_CONFIGS[storedSourceId] ? storedSourceId : LOG_SOURCE_TRADE
}

const persistStoredLogSourceId = (sourceId) => {
  if (isWebsiteDemo || typeof localStorage === 'undefined') return
  try {
    localStorage.setItem(LOG_SOURCE_SELECTED_STORAGE_KEY, sourceId)
  } catch {
    // ignore localStorage persistence failures
  }
}

const props = defineProps({
  inline: Boolean,
  inlineOpen: Boolean,
  connectionStatus: {
    type: String,
    default: 'connecting',
  },
  windowEnabled: {
    type: Boolean,
    default: true,
  },
  transportEnabled: {
    type: Boolean,
    default: true,
  },
  telegramEnabled: {
    type: Boolean,
    default: false,
  },
  telegramWindowEnabled: {
    type: Boolean,
    default: true,
  },
  telegramTransportEnabled: {
    type: Boolean,
    default: true,
  },
  twitterEnabled: {
    type: Boolean,
    default: false,
  },
  twitterWindowEnabled: {
    type: Boolean,
    default: true,
  },
  twitterTransportEnabled: {
    type: Boolean,
    default: true,
  },
  discordEnabled: {
    type: Boolean,
    default: false,
  },
  discordWindowEnabled: {
    type: Boolean,
    default: true,
  },
  discordTransportEnabled: {
    type: Boolean,
    default: true,
  },
})

const emit = defineEmits(['close'])
const visible = ref(true)
const inlineSourceMenuOpen = ref(false)
watch(() => props.inlineOpen, (open) => { if (!open) inlineSourceMenuOpen.value = false })
const closeViewer = () => {
  if (!props.inline) visible.value = false
  emit('close')
}
const initialLogSourceId = isWebsiteDemo ? LOG_SOURCE_TRADE : readStoredLogSourceId()
const preferredLogSourceId = ref(initialLogSourceId)
const currentLogSourceId = ref(
  (initialLogSourceId === LOG_SOURCE_TELEGRAM && !props.telegramEnabled) ||
    (initialLogSourceId === LOG_SOURCE_TWITTER && !props.twitterEnabled) ||
    (initialLogSourceId === LOG_SOURCE_DISCORD && !props.discordEnabled)
    ? LOG_SOURCE_TRADE
    : initialLogSourceId,
)
const availableLogSources = computed(() => {
  const sources = [LOG_SOURCE_CONFIGS[LOG_SOURCE_TRADE], LOG_SOURCE_CONFIGS[LOG_SOURCE_LIFECYCLE]]
  if (props.twitterEnabled) sources.push(LOG_SOURCE_CONFIGS[LOG_SOURCE_TWITTER])
  if (props.discordEnabled) sources.push(LOG_SOURCE_CONFIGS[LOG_SOURCE_DISCORD])
  if (props.telegramEnabled) sources.push(LOG_SOURCE_CONFIGS[LOG_SOURCE_TELEGRAM])
  return sources
})
const currentLogSourceConfig = computed(
  () => LOG_SOURCE_CONFIGS[currentLogSourceId.value] || LOG_SOURCE_CONFIGS[LOG_SOURCE_TRADE],
)
const currentLogSourceTitle = computed(() => tGlobal(currentLogSourceConfig.value.titleKey))
const activeWindowEnabled = computed(() =>
  currentLogSourceId.value === LOG_SOURCE_TELEGRAM
    ? props.telegramWindowEnabled
    : currentLogSourceId.value === LOG_SOURCE_TWITTER
      ? props.twitterWindowEnabled
      : currentLogSourceId.value === LOG_SOURCE_DISCORD
        ? props.discordWindowEnabled
        : props.windowEnabled,
)
const activeTransportEnabled = computed(() =>
  currentLogSourceId.value === LOG_SOURCE_LIFECYCLE || (currentLogSourceId.value === LOG_SOURCE_TELEGRAM
    ? props.telegramTransportEnabled
    : currentLogSourceId.value === LOG_SOURCE_TWITTER
      ? props.twitterTransportEnabled
      : currentLogSourceId.value === LOG_SOURCE_DISCORD
        ? props.discordTransportEnabled
        : props.transportEnabled),
)
const isWindowVisible = computed(() => activeWindowEnabled.value && (
  props.inline ? props.inlineOpen : visible.value && !isSmallScreen.value
))
const isLogSourceWindowEnabled = (sourceId) =>
  sourceId === LOG_SOURCE_TELEGRAM
    ? props.telegramWindowEnabled
    : sourceId === LOG_SOURCE_TWITTER
      ? props.twitterWindowEnabled
      : sourceId === LOG_SOURCE_DISCORD
        ? props.discordWindowEnabled
        : props.windowEnabled
const findVisibleLogSourceId = () =>
  availableLogSources.value.find((source) => isLogSourceWindowEnabled(source.id))?.id || ''
const ensureVisibleLogSourceSelected = () => {
  if (activeWindowEnabled.value) return
  const visibleSourceId = findVisibleLogSourceId()
  if (visibleSourceId && visibleSourceId !== currentLogSourceId.value) {
    selectLogSource(visibleSourceId, { persistSelection: false })
  }
}
const {
  showMeta,
  showFeedLogs,
  showPositionLogs,
  showOrdersLogs,
  showSlotConfigLogs,
  showHistoryLogs,
  showAuthLogs,
  showSettingsLogs,
  showWickLogs,
  showTwapLogs,
} = useLogViewerFilterSettings()
const isSmallScreen = ref(false)
const logs = ref([])
const isLightweightMode = computed(() => logs.value.length >= LIGHTWEIGHT_MODE_LOG_COUNT)
const lastSeq = ref(-1)
let tradeLogStreamId = null
let logRuntimeGeneration = 0
let runtimeSourceId = null
let runtimeReady = false
const clearingSources = new Set()
const logsContainer = ref(null)
const errorMessage = ref('')
const hasReceivedLogs = ref(false) // Track if we ever got logs
const shouldAutoScroll = ref(true)
const isFetchingLogs = ref(false)
const currentSessionKey = ref('SESSION_LEGACY')
const selectedTagFilter = ref(null)
const hiddenCheckpointKey = ref(null)
const showLogDetails = computed(() => props.inline || showMeta.value)
const canClearLogs = computed(() =>
  Boolean(currentLogSourceConfig.value.clearEndpoint) && (!isWebsiteDemo || props.inline),
)
const clearLogsLabel = isWebsiteDemo
  ? 'ui.log_viewer.dialog.clear_preview_logs'
  : 'ui.log_viewer.tooltip.physically_delete_log_caches_front_end_back_end'
let logUidCounter = 0
let pollingTimer = null
let cacheSaveTimer = null
let cacheDirty = false
let hasPendingFuseRestartMarker = false
let isSendingStandardRestartLogAck = false
const AUTO_SCROLL_THRESHOLD_PX = 80
const MARKER_X_BOOT_START = 'MARKER_X_BOOT_START'
const MARKER_TWITTER_BOOT_START = 'MARKER_TWITTER_BOOT_START'
const MARKER_DISCORD_BOOT_START = 'MARKER_DISCORD_BOOT_START'
const MARKER_Y_FUSE_PRE_EXIT = 'MARKER_Y_FUSE_PRE_EXIT'
const SLOT_CONFIG_LOG_KEYWORD = 'position slot config update'

const isBootStartMarker = (marker) => {
  const markerText = String(marker || '').trim()
  return (
    markerText === MARKER_X_BOOT_START ||
    markerText === MARKER_TWITTER_BOOT_START ||
    markerText === MARKER_DISCORD_BOOT_START
  )
}

const createRestartMarker = (sourceItem = null, sessionKey = 'SESSION_LEGACY') => {
  const sourceSeq = Number(sourceItem?.seq)
  const markerSeq = Number.isFinite(sourceSeq)
    ? sourceSeq
    : logs.value.reduce((minValue, item) => {
        const seq = Number(item?.seq)
        return Number.isFinite(seq) ? Math.min(minValue, seq) : minValue
      }, 0) - 1

  const sourceConfig = currentLogSourceConfig.value
  return {
    seq: markerSeq,
    time: sourceItem?.time || '',
    time_iso: sourceItem?.time_iso || sourceItem?.timeIso || new Date().toISOString(),
    tag: sourceConfig.restartMarkerTag,
    msg: tGlobal(sourceConfig.restartMarkerMessageKey),
    isRestart: true,
    _sessionKey: sessionKey,
  }
}

const nextLogUid = () => {
  logUidCounter += 1
  return `log-${logUidCounter}`
}

const normalizeSessionKey = (rawSessionKey, fallback = 'SESSION_LEGACY') => {
  const sessionKey = String(rawSessionKey || '').trim()
  return sessionKey || fallback
}

const buildLogDedupeKey = (sessionKey, item) => {
  const markerPart = String(item?.marker || '')
  return `${normalizeSessionKey(sessionKey, 'SESSION_LEGACY')}|${item?.time || ''}|${item?.tag || ''}|${item?.msg || ''}|${markerPart}`
}

const getLogDedupeKey = (item) => item?._dedupeKey || buildLogDedupeKey(item?._sessionKey, item)

const getLogOrderSeq = (item) => {
  const seq = Number(item?.seq)
  return Number.isFinite(seq) ? seq : 0
}

const sortLogsBySeq = (items) =>
  [...items].sort((left, right) => getLogOrderSeq(left) - getLogOrderSeq(right))

function sortTradeLogsByTime(items) {
  return [...items].sort((left, right) => {
    const leftTime = left.time_iso.slice(0, -1)
    const rightTime = right.time_iso.slice(0, -1)
    return leftTime < rightTime ? -1 : leftTime > rightTime ? 1 : 0
  })
}

function getTradeLogMergeKey(log) {
  return JSON.stringify([log.time_iso, log.time, log.tag, log.isRestart ? null : log.msg, log.marker])
}

const sortLogsForSource = (sourceId, items) => {
  const sortLogs = getLogSourceConfig(sourceId).sortLogs
  return typeof sortLogs === 'function' ? sortLogs(items) : sortLogsBySeq(items)
}

const sortLogsForCurrentSource = (items) => sortLogsForSource(currentLogSourceId.value, items)

const prepareLogEntry = (item, fallbackSessionKey = currentSessionKey.value) => {
  const normalizedTag = String(item?.tag || '').trim()
  const sessionKey = normalizeSessionKey(item?._sessionKey, fallbackSessionKey)
  const prepared = {
    ...item,
    _sessionKey: sessionKey,
    _uid: item?._uid || nextLogUid(),
    _normalizedTag: normalizedTag.toUpperCase(),
    _tagClass: getTagClass(normalizedTag, item?.msg),
  }

  prepared._isFeedTag = isFeedTag(prepared._normalizedTag)
  prepared._isPositionTag = isPositionTag(prepared._normalizedTag)
  prepared._isOrdersTag = isOrdersTag(prepared._normalizedTag)
  prepared._isWickTag = isWickTag(prepared._normalizedTag)
  prepared._isTwapFamilyTag = isTwapFamilyTag(prepared._normalizedTag)
  prepared._isSettingsTag = isSettingsTag(prepared._normalizedTag)
  prepared._isHistoryTag = isHistoryTag(prepared._normalizedTag)
  prepared._isSlotConfigLog = isSlotConfigLog(prepared)
  prepared._dedupeKey = buildLogDedupeKey(sessionKey, prepared)
  prepared._hiddenCheckpointKey = JSON.stringify([
    sessionKey, prepared.time_iso, prepared.seq, Boolean(prepared.isRestart),
  ])
  return prepared
}

const serializeLogForCache = (log) => {
  const {
    _uid,
    _dedupeKey,
    _hiddenCheckpointKey,
    _normalizedTag,
    _tagClass,
    _isFeedTag,
    _isPositionTag,
    _isOrdersTag,
    _isWickTag,
    _isTwapFamilyTag,
    _isSettingsTag,
    _isHistoryTag,
    _isSlotConfigLog,
    ...rest
  } = toRaw(log)
  return rest
}

const getLogSourceConfig = (sourceId = currentLogSourceId.value) =>
  LOG_SOURCE_CONFIGS[sourceId] || LOG_SOURCE_CONFIGS[LOG_SOURCE_TRADE]

const persistLogsToCacheNow = () => {
  if (!runtimeReady || !cacheDirty) return
  const sourceId = runtimeSourceId
  const generation = logRuntimeGeneration
  const snapshot = {
    items: logs.value.slice(-MAX_LOGS_FOR_CACHE).map(serializeLogForCache),
    streamId: tradeLogStreamId,
    lastSeq: lastSeq.value,
  }
  cacheDirty = false
  void writeLogBodyCache(sourceId, snapshot).catch(() => {
    if (generation === logRuntimeGeneration) cacheDirty = true
  })
}

const stopLogsCacheSaveTimer = () => {
  if (!cacheSaveTimer) return
  clearTimeout(cacheSaveTimer)
  cacheSaveTimer = null
}

const scheduleLogsCacheSave = () => {
  cacheDirty = true
  if (cacheSaveTimer) return
  cacheSaveTimer = setTimeout(() => {
    cacheSaveTimer = null
    persistLogsToCacheNow()
  }, LOG_CACHE_SAVE_DELAY_MS)
}

const appendUniqueLogs = (incoming, streamChanged) => {
  if (!Array.isArray(incoming) || incoming.length === 0) return []

  const mergeKey = streamChanged && currentLogSourceConfig.value.mergeKey
  const existingKeySet = new Set(logs.value.map(getLogDedupeKey))
  const existingMergeKeySet = mergeKey ? new Set(logs.value.map(mergeKey)) : null

  const unique = []
  incoming.forEach((item) => {
    const normalized = prepareLogEntry(item, currentSessionKey.value)
    const key = normalized._dedupeKey
    if (existingKeySet.has(key)) return
    if (existingMergeKeySet) {
      const stableKey = mergeKey(normalized)
      if (existingMergeKeySet.has(stableKey)) return
      existingMergeKeySet.add(stableKey)
    }
    existingKeySet.add(key)
    unique.push(normalized)
  })

  if (unique.length > 0) {
    logs.value.push(...unique)
    logs.value = sortLogsForCurrentSource(logs.value)
  }
  return unique
}

const transformBackendLogs = (incoming) => {
  if (!Array.isArray(incoming) || incoming.length === 0) return []
  if (!currentLogSourceConfig.value.supportsRestartMarkers) {
    return incoming.map((item) => ({
      ...item,
      _sessionKey: currentSessionKey.value,
    }))
  }
  let sessionKey = currentSessionKey.value
  const transformed = []

  incoming.forEach((item) => {
    const marker = String(item?.marker || '').trim()
    if (marker === MARKER_Y_FUSE_PRE_EXIT) {
      transformed.push(createRestartMarker(item, sessionKey))
      hasPendingFuseRestartMarker = true
      return
    }
    if (isBootStartMarker(marker)) {
      sessionKey = normalizeSessionKey(item?.time, `SESSION_${Date.now()}`)
      if (!hasPendingFuseRestartMarker) {
        transformed.push(createRestartMarker(item, sessionKey))
      }
      hasPendingFuseRestartMarker = false
      return
    }
    transformed.push({
      ...item,
      _sessionKey: sessionKey,
    })
  })

  currentSessionKey.value = sessionKey
  return transformed
}

const checkScreenSize = () => {
  isSmallScreen.value = !isWebsiteDemo && window.innerWidth < 1300
}

const formatTime = (log) => {
  const timeIso = String(log?.time_iso || log?.timeIso || '').trim()
  if (timeIso) {
    return formatTimeInAppTimeZone(timeIso, { fallback: '', includeSeconds: true })
  }

  const timeText = String(log?.time || '').trim()
  if (!timeText) return ''
  return timeText.split('.')[0]
}

const getTagClass = (tag, message) => {
  const normalizedTag = String(tag || '')
    .trim()
    .toUpperCase()
  if (normalizedTag === 'AUTH') {
    if (message?.startsWith('OK | ')) return 'is-auth-ok'
    if (message?.startsWith('DENY | ')) return 'is-auth-deny'
  }
  if (
    normalizedTag === 'SYS' ||
    normalizedTag === 'SETTINGS' ||
    normalizedTag === 'WATCHER' ||
    normalizedTag === 'TG-SYS' ||
    normalizedTag === 'TWITTER-SYS' ||
    normalizedTag === 'DISCORD-SYS'
  )
    return 'is-sys'
  if (normalizedTag === 'TG-CARD') return 'is-telegram-card'
  if (normalizedTag === 'TG-TASK' || /^TG-TASK-[0-9A-Z]{4}M$/.test(normalizedTag)) return 'is-telegram-task'
  if (normalizedTag === 'TWITTER-CARD') return 'is-twitter-card'
  if (normalizedTag === 'TWITTER-TASK' || /^TWITTER-TASK-[0-9A-Z]+$/.test(normalizedTag)) return 'is-twitter-task'
  if (normalizedTag === 'DISCORD-CARD') return 'is-discord-card'
  if (normalizedTag === 'DISCORD-TASK' || /^DISCORD-TASK-[0-9A-Z]{4}D$/.test(normalizedTag)) return 'is-discord-task'
  if (
    normalizedTag === 'FEED' ||
    normalizedTag.startsWith('FEED-') ||
    normalizedTag === 'PM-FEED' ||
    normalizedTag.startsWith('PM-FEED-')
  )
    return 'is-feed'
  if (normalizedTag === 'RECORD') return 'is-record'
  if (normalizedTag === 'KOL') return 'is-kol'
  if (normalizedTag === 'HOTKEY' || /^HOTKEY-[0-9A-Z]{4}H$/.test(normalizedTag)) return 'is-hotkey'
  if (normalizedTag === 'MKT_RULE' || /^MKT_RULE-[0-9A-Z]{4}R$/.test(normalizedTag)) return 'is-market-rule'
  if (normalizedTag === 'POSITION') return 'is-position'
  if (normalizedTag === 'ORDERS') return 'is-orders'
  if (normalizedTag === 'HISTORY') return 'is-history'
  return ''
}

const isFeedTag = (tag) => {
  const normalizedTag = String(tag || '')
    .trim()
    .toUpperCase()
  return (
    normalizedTag === 'FEED' ||
    normalizedTag.startsWith('FEED-') ||
    normalizedTag === 'PM-FEED' ||
    normalizedTag.startsWith('PM-FEED-')
  )
}

const isPositionTag = (tag) => {
  const normalizedTag = String(tag || '')
    .trim()
    .toUpperCase()
  return normalizedTag === 'POSITION'
}

const isOrdersTag = (tag) => {
  const normalizedTag = String(tag || '')
    .trim()
    .toUpperCase()
  return normalizedTag === 'ORDERS'
}

const isWickTag = (tag) => {
  const normalizedTag = String(tag || '')
    .trim()
    .toUpperCase()
  return normalizedTag.startsWith('WICK-')
}

const isTwapFamilyTag = (tag) => {
  const normalizedTag = String(tag || '')
    .trim()
    .toUpperCase()
  return normalizedTag.startsWith('TWAP-') || normalizedTag.startsWith('TWBP-')
}

const isSettingsTag = (tag) => {
  const normalizedTag = String(tag || '')
    .trim()
    .toUpperCase()
  return normalizedTag === 'SETTINGS'
}

const isHistoryTag = (tag) => {
  const normalizedTag = String(tag || '')
    .trim()
    .toUpperCase()
  return normalizedTag === 'HISTORY'
}

const isSlotConfigLog = (log) => {
  const msg = String(log?.msg || '').toLowerCase()
  return msg.includes(SLOT_CONFIG_LOG_KEYWORD)
}

const formatLogMessage = (log) => {
  const message = String(log?.msg || '')
  return message.replace(/__i18n:([A-Za-z0-9_.-]+?)__/g, (_match, key) => {
    const translated = tGlobal(key)
    return translated && translated !== key ? translated : key
  })
}

const getLogMessageSegments = (log) => {
  const message = formatLogMessage(log)
  const segments = []
  let offset = 0
  for (const match of message.matchAll(/\[(?:MKT_RULE(?:-[0-9A-Z]{4}R)?|HOTKEY-[0-9A-Z]{4}H)\]/gi)) {
    if (match.index > offset) {
      segments.push({ text: message.slice(offset, match.index), isMarketRule: false })
    }
    segments.push({ text: match[0], isMarketRule: /^\[MKT_RULE/i.test(match[0]), isHotkey: /^\[HOTKEY-/i.test(match[0]) })
    offset = match.index + match[0].length
  }
  if (offset < message.length) {
    segments.push({ text: message.slice(offset), isMarketRule: false })
  }
  return segments
}

const selectLogSource = (sourceId, options = {}) => {
  const normalizedSourceId = String(sourceId || '').trim()
  if (!availableLogSources.value.some((source) => source.id === normalizedSourceId)) return
  const persistSelection = options.persistSelection !== false
  if (persistSelection) {
    preferredLogSourceId.value = normalizedSourceId
    persistStoredLogSourceId(normalizedSourceId)
  }
  currentLogSourceId.value = normalizedSourceId
}

const toggleTagFilter = (tag) => {
  const normalizedTag = String(tag || '')
    .trim()
    .toUpperCase()
  if (!normalizedTag) return
  selectedTagFilter.value = selectedTagFilter.value === normalizedTag ? null : normalizedTag
}

const formatLogLineForClipboard = (log) => {
  const timeText = formatTime(log)
  const tagText = String(log?.tag || '').trim()
  const msgText = formatLogMessage(log)
  if (showLogDetails.value) {
    return `[${timeText}] [${tagText}] ${msgText}`.trim()
  }
  if (log?.isRestart) {
    return msgText
  }
  return `• ${msgText}`.trim()
}

const buildClipboardLogText = (sourceLogs) => {
  return sourceLogs.map((log) => formatLogLineForClipboard(log)).join('\n')
}

const restartMarkers = computed(() => {
  if (!currentLogSourceConfig.value.supportsRestartMarkers) return []
  const sourceLogs = displayedLogs.value
  if (sourceLogs.length === 0) return []
  const markers = []
  for (let index = 0; index < sourceLogs.length; index += 1) {
    if (!sourceLogs[index].isRestart) continue
    markers.push({
      index,
      top: `${(index / sourceLogs.length) * 100}%`,
    })
  }
  return markers
})

const scrollToLog = (index) => {
  if (!logsContainer.value) return
  // Try to find the exact DOM element.
  // Note: logsContainer children includes log-lines and also error/empty states div.
  // The log-lines are indices 0 to logs.length-1.
  // We should be careful about other children.
  // Log lines are strictly mapped to logs array index if using v-for.
  const target = logsContainer.value.children[index]
  if (target) {
    target.scrollIntoView({ behavior: 'auto', block: 'center' })
  }
}

const isNearBottom = () => {
  if (!logsContainer.value) return true
  const { scrollTop, scrollHeight, clientHeight } = logsContainer.value
  return scrollHeight - (scrollTop + clientHeight) <= AUTO_SCROLL_THRESHOLD_PX
}

const handleLogsScroll = () => {
  shouldAutoScroll.value = isNearBottom()
}

const resetLogRuntimeState = () => {
  logRuntimeGeneration += 1
  logs.value = []
  isFetchingLogs.value = false
  cacheDirty = false
  lastSeq.value = -1
  tradeLogStreamId = null
  hasReceivedLogs.value = false
  currentSessionKey.value = 'SESSION_LEGACY'
  selectedTagFilter.value = null
  logUidCounter = 0
  hasPendingFuseRestartMarker = false
}

const loadCachedLogs = async (sourceId) => {
  runtimeSourceId = sourceId
  runtimeReady = false
  resetLogRuntimeState()
  if (isWebsiteDemo) {
    hiddenCheckpointKey.value = null
    logs.value = demoLogs(sourceId, useDemoLogLanguage().logLanguage.value).map(prepareLogEntry)
    hasReceivedLogs.value = wereDemoLogsCleared(sourceId) || logs.value.length > 0
    runtimeReady = true
    return
  }
  const generation = logRuntimeGeneration
  hiddenCheckpointKey.value = readHiddenCheckpoint(sourceId)

  try {
    const snapshot = await readLogBodyCache(sourceId)
    if (generation !== logRuntimeGeneration || sourceId !== currentLogSourceId.value) return
    if (snapshot) {
      logs.value = sortLogsForSource(sourceId, snapshot.items.map((item) => prepareLogEntry(item)))
      currentSessionKey.value = logs.value.at(-1)?._sessionKey ?? currentSessionKey.value
      hasReceivedLogs.value = logs.value.length > 0
      if (sourceId === LOG_SOURCE_TRADE) {
        tradeLogStreamId = snapshot.streamId
        lastSeq.value = snapshot.lastSeq
      } else {
        lastSeq.value = hasReceivedLogs.value ? Math.max(0, snapshot.lastSeq) : snapshot.lastSeq
      }
    }
  } catch (e) {
    console.error('Failed to load cached logs', e)
  }

  if (generation !== logRuntimeGeneration || sourceId !== currentLogSourceId.value) return
  runtimeReady = true
  if (sourceId === LOG_SOURCE_TRADE) publishTradeLogs(logs.value)
  handleJumpToBottom()
  fetchLogs()
  startPollingLogs()
}

if (isWebsiteDemo) {
  watch(useDemoLogLanguage().logLanguage, () => {
    void loadCachedLogs(currentLogSourceId.value)
  })
}

const handleClearLogs = async () => {
  const { id: sourceId, clearEndpoint } = currentLogSourceConfig.value
  if (!canClearLogs.value) return
  if (isWebsiteDemo) {
    if (confirm(tGlobal(clearLogsLabel))) {
      clearDemoLogs(sourceId)
      await loadCachedLogs(sourceId)
    }
    return
  }
  if (clearingSources.has(sourceId)) return
  if (
    !confirm(
      tGlobal(
        'ui.log_viewer.dialog.warning_clear_logs_backend_file_storage_frontend_local_cache_operation_irreversible_sure_want_perform',
      ),
    )
  )
    return

  clearingSources.add(sourceId)
  try {
    await api.post(clearEndpoint)
    if (runtimeSourceId === sourceId) {
      stopLogsCacheSaveTimer()
      resetLogRuntimeState()
      runtimeReady = true
    }
    if (sourceId === LOG_SOURCE_TRADE) publishTradeLogs([])
    await deleteLogBodyCache(sourceId)
  } catch (e) {
    alert(tGlobal('ui.log_viewer.dialog.clear_failed') + e.message)
  } finally {
    clearingSources.delete(sourceId)
    if (currentLogSourceId.value === sourceId) {
      fetchLogs()
      startPollingLogs()
    }
  }
}

const handleCopyVisibleLogs = async () => {
  const content = buildClipboardLogText(displayedLogs.value)
  if (!content) return
  await navigator.clipboard.writeText(content)
}

const handleCopyAllLogs = async () => {
  const content = buildClipboardLogText(logs.value)
  if (!content) return
  await navigator.clipboard.writeText(content)
}

const hasPendingStandardRestartLogAck = () =>
  typeof sessionStorage !== 'undefined' &&
  sessionStorage.getItem(PENDING_STANDARD_RESTART_LOG_ACK_STORAGE_KEY) === '1'

const clearPendingStandardRestartLogAck = () => {
  if (typeof sessionStorage === 'undefined') return
  sessionStorage.removeItem(PENDING_STANDARD_RESTART_LOG_ACK_STORAGE_KEY)
}

const ackPendingStandardRestartLogs = async () => {
  if (!currentLogSourceConfig.value.supportsStandardRestartAck) return
  if (!hasPendingStandardRestartLogAck()) return
  if (isSendingStandardRestartLogAck) return
  if (!activeTransportEnabled.value) return
  if (props.connectionStatus === 'disconnected') return

  isSendingStandardRestartLogAck = true
  try {
    const res = await api.post('/system/restart/standard/logs_ack', {
      received_seq: Number(lastSeq.value) || -1,
    })
    if (res?.data?.accepted) {
      clearPendingStandardRestartLogAck()
    }
  } catch {
    // 标准重启还未进入等待阶段时保持静默重试
  } finally {
    isSendingStandardRestartLogAck = false
  }
}

let powerFinalLogsReceived = false
const fetchLogs = async () => {
  if (isWebsiteDemo) return
  if (!runtimeReady || runtimeSourceId !== currentLogSourceId.value || clearingSources.has(runtimeSourceId)) return
  const poweredOff = ['off', 'error'].includes(props.connectionStatus)
  const lifecycleSource = currentLogSourceId.value === LOG_SOURCE_LIFECYCLE
  if (poweredOff && !lifecycleSource && (powerFinalLogsReceived || !currentLogSourceConfig.value.supportsStandardRestartAck)) return
  if (props.connectionStatus === 'starting') return
  if (!activeTransportEnabled.value) return
  if (isFetchingLogs.value) return
  const sourceConfig = currentLogSourceConfig.value
  const isTradeSource = sourceConfig.id === LOG_SOURCE_TRADE
  const requestGeneration = logRuntimeGeneration
  isFetchingLogs.value = true
  try {
    errorMessage.value = ''
    const streamQuery = isTradeSource && tradeLogStreamId ? `&stream_id=${tradeLogStreamId}` : ''
    const res = await api.get(
      `${poweredOff && !lifecycleSource ? '/system/power' : sourceConfig.logsEndpoint}?after_seq=${lastSeq.value}${streamQuery}&_t=${Date.now()}`,
    )
    if (requestGeneration !== logRuntimeGeneration || sourceConfig.id !== currentLogSourceId.value ||
        clearingSources.has(sourceConfig.id)) return
    if (isTradeSource && !res.data.stream_id) return

    let newItems = []
    let serverMaxSeq = 0

    if (Array.isArray(res.data)) {
      newItems = res.data
      if (newItems.length > 0) {
        serverMaxSeq = newItems[newItems.length - 1].seq
      }
    } else {
      newItems = res.data.items || []
      serverMaxSeq = res.data.max_seq || 0
    }

    // Monitor sources still detect a reset by their sequence counter.
    if (!isTradeSource && lastSeq.value > serverMaxSeq) {
      const shouldStickToBottom = shouldAutoScroll.value || isNearBottom()
      hasReceivedLogs.value = true
      setHiddenCheckpoint(null)
      lastSeq.value = 0
      scheduleLogsCacheSave()
      if (shouldStickToBottom) {
        nextTick(() => {
          scrollToBottom()
        })
      }
      return
    }

    const tradeStreamChanged = isTradeSource && tradeLogStreamId !== res.data.stream_id
    if (tradeStreamChanged && lastSeq.value > serverMaxSeq) {
      setHiddenCheckpoint(null)
    }

    if (newItems.length > 0) {
      const shouldStickToBottom = shouldAutoScroll.value || isNearBottom()
      hasReceivedLogs.value = true

      const transformedItems = transformBackendLogs(newItems)
      appendUniqueLogs(transformedItems, tradeStreamChanged)
      if (!isTradeSource) {
        const latestSeq = newItems.reduce((maxSeq, item) => {
          const seq = Number(item?.seq)
          return Number.isFinite(seq) ? Math.max(maxSeq, seq) : maxSeq
        }, Number(lastSeq.value) || -1)
        if (Number.isFinite(latestSeq) && latestSeq > Number(lastSeq.value)) {
          lastSeq.value = latestSeq
        }
      }

      if (logs.value.length > MAX_LOGS_IN_MEMORY) {
        logs.value = logs.value.slice(-MAX_LOGS_IN_MEMORY)
      }
      if (isTradeSource) publishTradeLogs(logs.value)

      scheduleLogsCacheSave()
      if (shouldStickToBottom) {
        scrollToBottom()
      }
    }

    if (isTradeSource) {
      tradeLogStreamId = res.data.stream_id
      lastSeq.value = Math.max(0, serverMaxSeq)
      if (tradeStreamChanged && newItems.length === 0 && logs.value.length > 0) scheduleLogsCacheSave()
    }

    if (poweredOff && !lifecycleSource) {
      powerFinalLogsReceived = true
      stopPollingLogs()
    } else {
      await ackPendingStandardRestartLogs()
    }
  } catch (e) {
    // Silent fail.
  } finally {
    if (requestGeneration === logRuntimeGeneration) isFetchingLogs.value = false
  }
}

const forceScrollToBottom = () => {
  if (!logsContainer.value) return
  logsContainer.value.scrollTop = logsContainer.value.scrollHeight
}

const scrollToTrueBottomNow = () => {
  forceScrollToBottom()
  requestAnimationFrame(() => {
    forceScrollToBottom()
    requestAnimationFrame(() => {
      forceScrollToBottom()
    })
  })
}

const handleJumpToBottom = () => {
  shouldAutoScroll.value = true
  scrollToTrueBottomNow()
}

const scrollToBottom = () => {
  nextTick(() => {
    // Force scroll to the absolute bottom (including the spacer area).
    handleJumpToBottom()
  })
}

const stopPollingLogs = () => {
  if (!pollingTimer) return
  clearInterval(pollingTimer)
  pollingTimer = null
}

const startPollingLogs = () => {
  if (isWebsiteDemo || pollingTimer || !runtimeReady || !activeTransportEnabled.value) return
  pollingTimer = setInterval(
    fetchLogs,
    getFrontendPollingIntervalMs(FRONTEND_POLLING_KEYS.SYSTEM_LOGS),
  )
}

const handlePollingSettingsUpdated = () => {
  if (!activeTransportEnabled.value) return
  stopPollingLogs()
  fetchLogs()
  startPollingLogs()
}

const handleLogPageHidden = () => {
  if (document.visibilityState === 'hidden') persistLogsToCacheNow()
}

onMounted(() => {
  ensureVisibleLogSourceSelected()
  if (runtimeSourceId !== currentLogSourceId.value) loadCachedLogs(currentLogSourceId.value)
  checkScreenSize()
  window.addEventListener('resize', checkScreenSize)
  window.addEventListener('pagehide', persistLogsToCacheNow)
  document.addEventListener('visibilitychange', handleLogPageHidden)
  window.addEventListener(FRONTEND_POLLING_SETTINGS_UPDATED_EVENT, handlePollingSettingsUpdated)
})

onUnmounted(() => {
  window.removeEventListener('resize', checkScreenSize)
  window.removeEventListener('pagehide', persistLogsToCacheNow)
  document.removeEventListener('visibilitychange', handleLogPageHidden)
  window.removeEventListener(FRONTEND_POLLING_SETTINGS_UPDATED_EVENT, handlePollingSettingsUpdated)
  stopPollingLogs()
  stopLogsCacheSaveTimer()
  persistLogsToCacheNow()
  logRuntimeGeneration += 1
  runtimeSourceId = null
  runtimeReady = false
})

const readHiddenCheckpoint = (sourceId) => {
  try {
    return localStorage.getItem(getLogSourceConfig(sourceId).hiddenAnchorKey)
  } catch {
    return null
  }
}

const setHiddenCheckpoint = (value) => {
  hiddenCheckpointKey.value = value
  if (isWebsiteDemo) return
  const storageKey = currentLogSourceConfig.value.hiddenAnchorKey
  try {
    if (value === null) {
      localStorage.removeItem(storageKey)
    } else {
      localStorage.setItem(storageKey, value)
    }
  } catch {
    // 存储不可用时仍保留当前窗口的按钮状态。
  }
}

watch(
  activeWindowEnabled,
  (enabled) => {
    if (enabled) {
      visible.value = true
      return
    }
    ensureVisibleLogSourceSelected()
  },
)

watch(
  () => [
    props.windowEnabled,
    props.telegramWindowEnabled,
    props.telegramEnabled,
    props.twitterWindowEnabled,
    props.twitterEnabled,
    props.discordWindowEnabled,
    props.discordEnabled,
  ],
  () => {
    ensureVisibleLogSourceSelected()
  },
)

watch(
  activeTransportEnabled,
  (enabled) => {
    if (enabled) {
      fetchLogs()
      startPollingLogs()
      return
    }
    stopPollingLogs()
  },
)

watch(
  () => props.connectionStatus,
  (status) => {
    if (['shutting_down', 'off', 'error', 'updating'].includes(status)
        && ![LOG_SOURCE_TRADE, LOG_SOURCE_LIFECYCLE].includes(currentLogSourceId.value)) {
      selectLogSource(LOG_SOURCE_TRADE, { persistSelection: false })
    }
    if (['off', 'error', 'updating'].includes(status)) {
      fetchLogs()
    }
    if (!['off', 'error'].includes(status)) {
      powerFinalLogsReceived = false
    }
    if (!currentLogSourceConfig.value.supportsStandardRestartAck) return
    if (status !== 'disconnected') return
    clearPendingStandardRestartLogAck()
  },
)

watch(
  () => props.telegramEnabled,
  (enabled) => {
    if (enabled) {
      if (
        preferredLogSourceId.value === LOG_SOURCE_TELEGRAM &&
        currentLogSourceId.value !== LOG_SOURCE_TELEGRAM &&
        availableLogSources.value.some((source) => source.id === LOG_SOURCE_TELEGRAM)
      ) {
        selectLogSource(LOG_SOURCE_TELEGRAM)
      }
      return
    }
    if (currentLogSourceId.value !== LOG_SOURCE_TELEGRAM) return
    selectLogSource(LOG_SOURCE_TRADE, { persistSelection: false })
  },
)

watch(
  () => props.twitterEnabled,
  (enabled) => {
    if (enabled) {
      if (
        preferredLogSourceId.value === LOG_SOURCE_TWITTER &&
        currentLogSourceId.value !== LOG_SOURCE_TWITTER &&
        availableLogSources.value.some((source) => source.id === LOG_SOURCE_TWITTER)
      ) {
        selectLogSource(LOG_SOURCE_TWITTER)
      }
      return
    }
    if (currentLogSourceId.value !== LOG_SOURCE_TWITTER) return
    selectLogSource(LOG_SOURCE_TRADE, { persistSelection: false })
  },
)

watch(
  () => props.discordEnabled,
  (enabled) => {
    if (enabled) {
      if (
        preferredLogSourceId.value === LOG_SOURCE_DISCORD &&
        currentLogSourceId.value !== LOG_SOURCE_DISCORD &&
        availableLogSources.value.some((source) => source.id === LOG_SOURCE_DISCORD)
      ) {
        selectLogSource(LOG_SOURCE_DISCORD)
      }
      return
    }
    if (currentLogSourceId.value !== LOG_SOURCE_DISCORD) return
    selectLogSource(LOG_SOURCE_TRADE, { persistSelection: false })
  },
)

watch(
  currentLogSourceId,
  (sourceId) => {
    if (runtimeSourceId === sourceId) return
    stopPollingLogs()
    stopLogsCacheSaveTimer()
    persistLogsToCacheNow()
    loadCachedLogs(sourceId)
  },
)

const displayedLogs = computed(() => {
  const sourceLogs = logs.value
  if (sourceLogs.length === 0) return []

  const selectedTagFilterKey = selectedTagFilter.value
  const filterSlotConfigLogs = !props.inline && !showSlotConfigLogs.value
  const filterSettingsLogs = !props.inline && !showSettingsLogs.value
  const hasAnyFilterDisabled = currentLogSourceConfig.value.supportsFilters
    ? !showFeedLogs.value ||
      !showPositionLogs.value ||
      !showOrdersLogs.value ||
      filterSlotConfigLogs ||
      !showHistoryLogs.value ||
      !showWickLogs.value ||
      !showTwapLogs.value ||
      !showAuthLogs.value ||
      filterSettingsLogs
    : false

  const checkpoint = props.inline ? null : hiddenCheckpointKey.value
  if (checkpoint === null && !selectedTagFilterKey && !hasAnyFilterDisabled) {
    return sourceLogs
  }

  let startIndex = 0
  if (checkpoint !== null) {
    for (let index = sourceLogs.length - 1; index >= 0; index -= 1) {
      if (sourceLogs[index]._hiddenCheckpointKey === checkpoint) {
        startIndex = index + 1
        break
      }
    }
  }

  const result = []

  for (let index = startIndex; index < sourceLogs.length; index += 1) {
    const log = sourceLogs[index]
    if (currentLogSourceConfig.value.supportsFilters) {
      if (!showFeedLogs.value && log._isFeedTag) continue
      if (!showPositionLogs.value && log._isPositionTag) continue
      if (!showOrdersLogs.value && log._isOrdersTag) continue
      if (filterSlotConfigLogs && log._isSlotConfigLog) continue
      if (!showHistoryLogs.value && log._isHistoryTag) continue
      if (!showWickLogs.value && log._isWickTag) continue
      if (!showTwapLogs.value && log._isTwapFamilyTag) continue
      if (!showAuthLogs.value && log._normalizedTag === 'AUTH') continue
      if (filterSettingsLogs && log._isSettingsTag) continue
    }
    if (selectedTagFilterKey && log._normalizedTag !== selectedTagFilterKey) continue
    result.push(log)
  }

  return result
})

const toggleHideLogs = () => {
  if (hiddenCheckpointKey.value !== null) {
    // Already hidden -> Show All
    setHiddenCheckpoint(null)
  } else {
    // Currently visible -> Hide everything up to now
    if (logs.value.length > 0) {
      setHiddenCheckpoint(logs.value.at(-1)._hiddenCheckpointKey)
    }
  }
}
</script>

<style scoped>
.log-viewer-container {
  --bg-body: #181a20;
  --bg-card: #1e2329;
  --bg-input: #262a30;
  --bg-segment: #0b0e11;
  --bg-segment-active: #434c5a;
  --bg-header: #2b3139;
  --border-color: #434c5a;
  --text-primary: #eaecef;
  --text-secondary: #848e9c;
  --text-tertiary: #5e6673;
  --accent-gold: #fcd535;
  --log-hotkey-tag-color: #ffd700;
  --accent-green: #2ebd85;
  --accent-red: #f6465d;
  --accent-blue-base: #3b82f6;
  --accent-orange-base: #f59e0b;

  position: fixed;
  top: var(--layout-main-offset-top);
  right: 20px;
  bottom: 20px;
  width: 650px;
  z-index: 9999;

  display: flex;
  flex-direction: column;

  background-color: rgba(0, 0, 0, 0.85);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);

  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 8px;
  box-shadow: 0 10px 40px rgba(0, 0, 0, 0.5);

  overflow: hidden;
  transition: all 0.3s ease;
  font-family: 'SF Mono', 'Roboto Mono', monospace;
  color: var(--text-primary);
  color-scheme: dark;
  contain: layout paint style;
}

:is(.is-desktop-client, .is-tablet-desktop-layout) .log-viewer-container {
  position: absolute;
}

.is-website-demo .log-viewer-container {
  position: absolute;
  bottom: calc(var(--app-shell-bottom-bar-height) + 8px);
  width: min(650px, calc(100% - 40px));
}

@media (max-width: 1050px) {
  .is-website-demo .log-viewer-container {
    top: auto;
    max-height: min(300px, 42%);
  }
}

.is-website-demo .log-header {
  flex-wrap: wrap;
  height: auto;
  min-height: 30px;
}

.log-viewer-container.log-viewer-container--inline {
  position: relative;
  inset: auto;
  width: 100%;
  height: 100%;
  max-height: none;
  z-index: 1;
  transition: none;
  border-radius: 0;
  border-inline: 0;
  border-block-end: 0;
  box-shadow: none;
}

.log-viewer-container--inline .log-header {
  flex-wrap: wrap;
  height: auto;
  min-height: 32px;
  gap: 2px;
}

.log-viewer-container--inline .header-title {
  flex: 1 1 100%;
  gap: 2px 6px;
}

.log-viewer-container--inline .log-action-group-left {
  flex: 0 1 auto;
  flex-wrap: wrap;
  min-width: 0;
  gap: 2px;
}

.log-viewer-container--inline .log-action-group-right {
  margin-inline: auto 0;
  justify-content: flex-end;
}

.log-viewer-container--inline .log-action-group-right > .meta-toggle-btn {
  width: 23px;
  padding: 0;
  background: transparent;
  justify-content: center;
  min-height: 32px;
}
.log-viewer-container--inline .logs-area { min-height: 0; overscroll-behavior: contain; }
.log-viewer-container--inline .log-source-selector:not(.is-open) .log-source-selector__menu { display: none; }
.log-viewer-container--inline .log-source-selector.is-open .log-source-selector__menu { display: flex; }
.log-viewer-container--inline .log-source-selector__option { min-height: 38px; }

.log-viewer-container--lightweight {
  background-color: rgba(8, 12, 18, 0.96);
  backdrop-filter: none;
  -webkit-backdrop-filter: none;
  box-shadow: 0 8px 28px rgba(0, 0, 0, 0.45);
}

.log-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 4px 8px;
  background: rgba(255, 255, 255, 0.05);
  border-bottom: 1px solid rgba(255, 255, 255, 0.1);
  height: 30px;
}

.header-title {
  display: flex;
  align-items: center;
  gap: 15px;
  flex: 1;
  font-size: 13px;
  font-weight: 600;
  color: #ccc;
  min-width: 0;
}

.log-source-selector {
  position: relative;
  display: inline-flex;
  align-items: center;
  flex: 0 0 auto;
  height: 22px;
}

.log-source-selector::after {
  content: '';
  position: absolute;
  z-index: 79;
  top: 100%;
  left: 0;
  right: 0;
  height: 8px;
  display: none;
}

.log-source-selector__trigger {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 22px;
  padding: 0;
  border: none;
  background: transparent;
  color: #ccc;
  font: inherit;
  font-weight: 600;
  cursor: pointer;
}

.log-source-selector__triangle {
  width: 0;
  height: 0;
  border-top: 3px solid transparent;
  border-bottom: 3px solid transparent;
  border-left: 4px solid currentColor;
  transition: transform 0.16s ease;
}

.log-source-selector:hover .log-source-selector__triangle {
  transform: rotate(90deg);
}

.log-source-selector:hover::after {
  display: block;
}

.log-source-selector__menu {
  position: absolute;
  z-index: 80;
  top: calc(100% + 4px);
  left: 0;
  min-width: 128px;
  display: none;
  flex-direction: column;
  gap: 2px;
  padding: 5px;
  border: 1px solid rgba(148, 163, 184, 0.34);
  border-radius: 7px;
  background: rgba(15, 23, 42, 0.96);
  box-shadow: 0 12px 28px rgba(0, 0, 0, 0.38);
}

.log-source-selector:hover .log-source-selector__menu {
  display: flex;
}

.log-source-selector__option {
  min-height: 24px;
  padding: 3px 8px;
  border: none;
  border-radius: 5px;
  background: transparent;
  color: #cbd5e1;
  font-size: 12px;
  line-height: 1.2;
  text-align: left;
  cursor: pointer;
}

.log-source-selector__option:hover,
.log-source-selector__option.is-active {
  color: #f8fafc;
  background: rgba(96, 165, 250, 0.16);
}

.log-action-group {
  display: flex;
  align-items: center;
  gap: 2px;
}

.log-header-bus-divider {
  position: relative;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 10px;
  height: 18px;
  margin: 0 3px;
  flex: 0 0 10px;
  pointer-events: none;
}

.log-header-bus-divider::before {
  content: '';
  display: block;
  width: 1px;
  height: 18px;
  background: linear-gradient(
    180deg,
    transparent 0%,
    rgba(148, 163, 184, 0.12) 8%,
    rgba(148, 163, 184, 0.26) 24%,
    rgba(203, 213, 225, 0.36) 50%,
    rgba(148, 163, 184, 0.26) 76%,
    rgba(148, 163, 184, 0.12) 92%,
    transparent 100%
  );
  box-shadow: 0 0 5px rgba(148, 163, 184, 0.1);
}

.log-action-group-left {
  flex-shrink: 0;
}

.log-action-group-right {
  margin-left: auto;
  margin-right: 8px;
  flex-shrink: 0;
}

.bg-green {
  background-color: #4ade80;
  box-shadow: 0 0 8px rgba(74, 222, 128, 0.6);
}
.bg-red {
  background-color: #f87171;
  box-shadow: 0 0 8px rgba(248, 113, 113, 0.6);
}
.bg-yellow {
  background-color: #facc15;
  box-shadow: 0 0 8px rgba(250, 204, 21, 0.6);
}

@keyframes pulse {
  0% {
    opacity: 1;
  }
  50% {
    opacity: 0.5;
  }
  100% {
    opacity: 1;
  }
}

.close-btn {
  background: transparent;
  border: none;
  cursor: pointer;
  color: #888;
  padding: 4px;
  border-radius: 4px;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.2s;
}

.close-btn:hover {
  background: rgba(255, 255, 255, 0.1);
  color: #fff;
}

/* Terminal Cursor Styles */
.terminal-cursor-line {
  margin-top: 4px;
  padding: 0 4px;
  font-family: inherit;
  font-size: inherit;
  color: #eaecef; /* Match log text color (usually white/light gray) */
  font-weight: 900; /* Max bold */
}

.cursor-blink {
  animation: blink 1s step-end infinite;
}

@keyframes blink {
  0%,
  100% {
    opacity: 1;
  }
  50% {
    opacity: 0;
  }
}

.cursor-loading {
  display: inline-block;
  animation: spin 1s steps(8) infinite;
}

@keyframes spin {
  0% {
    transform: rotate(0deg);
  }
  100% {
    transform: rotate(360deg);
  }
}
.meta-toggle-btn {
  background: transparent;
  border: none;
  cursor: pointer;
  color: #666;
  padding: 2px 4px;
  border-radius: 4px;
  display: flex;
  align-items: center;
  transition: all 0.2s;
}

.log-action-group-left > .meta-toggle-btn {
  width: 23px;
  height: 18px;
  padding: 0;
  flex: 0 0 23px;
  justify-content: center;
}

.log-action-group-left > .meta-toggle-btn:first-of-type {
  width: 24px;
  flex-basis: 24px;
}

.log-action-group-left > .auth-filter-btn,
.log-action-group-left > .settings-filter-btn {
  width: 24px;
  flex-basis: 24px;
}

.log-action-group-left > .feed-filter-btn,
.log-action-group-left > .orders-filter-btn {
  width: 22px;
  flex-basis: 22px;
}

.log-action-group-left > .slot-filter-btn,
.log-action-group-left > .history-filter-btn {
  width: 25px;
  flex-basis: 25px;
}

.log-action-group-left > .meta-toggle-btn > svg,
.log-action-group-left > .meta-toggle-btn .header-settings-icon {
  display: block;
  width: 15px;
  height: 15px;
}

/* Timeline styles */
.log-timeline {
  position: absolute;
  top: 50px; /* Below header */
  bottom: 10px;
  right: -1px;
  width: 10px;
  pointer-events: none; /* Container passes clicks */
  z-index: 50; /* Above scrollbar */
}
/* Hide the track line, user implies the scrollbar path itself is the track */
.timeline-track-line {
  display: none;
}

.timeline-marker {
  position: absolute;
  left: 50%;
  transform: translate(-50%, -50%); /* Center on the point */
  width: 10px;
  height: 6px; /* Pill shape */
  border-radius: 4px;
  background-color: #64748b; /* Slate 500 */
  cursor: pointer;
  pointer-events: auto; /* Enable click on markers */
  transition: all 0.2s;
  box-shadow: 0 0 4px rgba(0, 0, 0, 0.5);
  z-index: 21;
}

.timeline-marker:hover {
  background-color: #cbd5e1; /* Slate 300 */
  box-shadow: 0 0 6px rgba(255, 255, 255, 0.4);
  width: 14px;
  height: 8px;
}
.meta-toggle-btn:hover {
  background: rgba(255, 255, 255, 0.1);
  color: #ccc;
}
.meta-toggle-btn.active {
  color: #3b82f6; /* Active Blue */
}

.log-action-group-left > .meta-toggle-btn:first-of-type.active,
.feed-filter-btn.active,
.position-filter-btn.active,
.orders-filter-btn.active,
.slot-filter-btn.active,
.history-filter-btn.active,
.wick-filter-btn.active,
.twap-filter-btn.active,
.auth-filter-btn.active,
.settings-filter-btn.active {
  color: #60a5fa;
}

.log-action-group-left > .meta-toggle-btn:first-of-type.active:hover,
.feed-filter-btn.active:hover,
.position-filter-btn.active:hover,
.orders-filter-btn.active:hover,
.slot-filter-btn.active:hover,
.history-filter-btn.active:hover,
.wick-filter-btn.active:hover,
.twap-filter-btn.active:hover,
.auth-filter-btn.active:hover,
.settings-filter-btn.active:hover {
  color: #93c5fd;
  background: rgba(59, 130, 246, 0.14);
}

.feed-filter-btn .feed-sprout-icon {
  transform: translateX(-0.5px) scale(1.18);
  transform-origin: center;
  transform-box: fill-box;
}

.position-filter-btn .position-stack-icon {
  transform: translateX(0.25px) scale(1.13);
  transform-origin: center;
  transform-box: fill-box;
}

.orders-filter-btn .orders-clipboard-icon {
  display: block;
  transform: translateX(-0.25px) scale(0.96);
  transform-origin: center;
  transform-box: fill-box;
}

.slot-filter-btn .slot-puzzle-icon {
  transform: translateX(0.25px) scale(0.9);
  transform-origin: center;
  transform-box: fill-box;
}

.strategy-letter-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 15px;
  height: 15px;
  font-family: 'Times New Roman', 'Georgia', serif;
  font-size: 15px;
  font-weight: 700;
  line-height: 15px;
  transform: translateY(0);
}

.wick-letter-icon {
  letter-spacing: -0.2px;
}

.twap-letter-icon {
  letter-spacing: 0;
}

.history-filter-btn {
  transform: translateY(0);
}

.history-filter-btn .history-clock-icon {
  display: block;
  transform: translateX(-0.5px) scale(1.13);
  transform-origin: center;
  transform-box: fill-box;
}

.settings-filter-btn .header-settings-icon {
  display: block;
  transform: scale(1.04);
  transform-origin: center;
  transform-box: fill-box;
}

.log-action-group-left > .auth-filter-btn > .header-auth-icon {
  width: 13.1px;
  height: 13.65px;
}

.clear-btn:hover {
  color: #f87171 !important; /* Red on hover */
}

.copy-btn:hover {
  color: #e2e8f0 !important;
  background: rgba(148, 163, 184, 0.14);
}

.logs-area {
  flex: 1;
  overflow-y: auto;
  padding: 12px;
  font-size: 12px;
  line-height: 1.5;
  contain: layout paint;
}

.log-line {
  margin-bottom: 4px;
  display: flex;
  flex-wrap: nowrap; /* Keep each log line on one row; wrapping is handled by message body. */
  align-items: flex-start; /* Align metadata and message to top. */
  content-visibility: auto;
  contain-intrinsic-size: 32px;
  contain: layout paint style;
}

.log-time {
  color: #666;
  margin-right: 6px;
  flex-shrink: 0;
}

.log-tag {
  color: #3b82f6; /* Blueish */
  font-weight: bold;
  margin-right: 6px;
  flex-shrink: 0;
}

.log-tag-button {
  background: transparent;
  border: none;
  padding: 0;
  cursor: pointer;
  text-align: left;
  transition: color 0.18s ease, opacity 0.18s ease, text-shadow 0.18s ease;
}

.log-tag-button:hover {
  opacity: 0.85;
}

.log-tag-button.active {
  text-shadow: 0 0 8px rgba(96, 165, 250, 0.45);
}

.log-tag.is-sys {
  color: #666;
  font-weight: normal;
}

.log-tag.is-auth-ok {
  color: #dceefb;
  margin-right: 1ch;
}

.log-tag.is-auth-deny {
  color: #ff0000;
  margin-right: 1ch;
}

.log-tag.is-feed {
  color: #22c55e;
}

.log-tag.is-record {
  color: #6c7c89;
}
.log-tag.is-hotkey { color: var(--log-hotkey-tag-color); }
.log-tag.is-kol { color: #7C3AED; }
.log-hotkey-reference { color: var(--accent-gold); font-weight: normal; }

.log-tag.is-market-rule,
.log-market-rule-reference {
  color: #15803d;
}

.log-market-rule-reference {
  font-weight: normal;
}

.log-tag.is-position {
  color: #c4b5fd;
}

.log-tag.is-orders {
  color: #67e8f9;
}

.log-tag.is-history {
  color: #d6a46a;
}

.log-tag.is-history.log-tag-button.active {
  text-shadow: 0 0 8px rgba(214, 164, 106, 0.45);
}

.log-tag.is-telegram-task {
  color: #93c5fd;
}

.log-tag.is-telegram-task.log-tag-button.active {
  text-shadow: 0 0 8px rgba(147, 197, 253, 0.45);
}

.log-tag.is-telegram-card {
  color: #f9a8d4;
}

.log-tag.is-telegram-card.log-tag-button.active {
  text-shadow: 0 0 8px rgba(249, 168, 212, 0.45);
}

.log-tag.is-twitter-task {
  color: #e5e7eb;
}

.log-tag.is-twitter-task.log-tag-button.active {
  text-shadow: 0 0 8px rgba(229, 231, 235, 0.45);
}

.log-tag.is-twitter-card {
  color: #a7f3d0;
}

.log-tag.is-twitter-card.log-tag-button.active {
  text-shadow: 0 0 8px rgba(167, 243, 208, 0.45);
}

.log-tag.is-discord-task {
  color: color-mix(in srgb, var(--accent-purple) 82%, var(--text-primary));
}

.log-tag.is-discord-task.log-tag-button.active {
  text-shadow: 0 0 8px color-mix(in srgb, var(--accent-purple) 52%, transparent);
}

.log-tag.is-discord-card {
  color: color-mix(in srgb, var(--accent-blue-base) 76%, var(--text-primary));
}

.log-tag.is-discord-card.log-tag-button.active {
  text-shadow: 0 0 8px color-mix(in srgb, var(--accent-blue-base) 50%, transparent);
}

.log-msg {
  color: inherit;
  white-space: pre-wrap; /* Preserve spaces and line breaks. */
  word-break: break-word; /* Allow long words/urls to wrap. */
  flex: 1; /* Use remaining width for message content. */
}

.log-msg--update-error,
.log-msg--update-error span {
  color: var(--accent-red);
}

.empty-state {
  text-align: center;
  color: #666;
  margin-top: 40px;
  font-style: italic;
}

.error-state {
  text-align: center;
  color: #f87171;
  margin-top: 40px;
  padding: 0 20px;
  font-weight: bold;
}

/* Colors */
.log-bullet {
  color: #666;
  margin-right: 6px;
  font-weight: bold;
  user-select: none;
}

.log-line.is-restart {
  margin-top: 32px;
  margin-bottom: 32px;
  position: relative; /* For pseudo-element positioning */
  padding-bottom: 0;
  contain: layout style; /* Keep restart separator allowed to paint outside the row. */
  content-visibility: visible;
  contain-intrinsic-size: auto;
  color: #eab308;
  text-align: left; /* [Modified] Align left like normal logs */
  border-bottom: none; /* Remove old border */
}

.log-line.is-restart .log-msg {
  font-weight: bold;
}

/* High-end separator line */
.log-line.is-restart::after {
  content: '';
  display: block;
  position: absolute;
  top: -16px; /* [Modified] Place in the middle of the TOP gap */
  left: 10%;
  right: 10%; /* End 10% from right (avoids scrollbar naturally) */
  height: 1px;
  background: linear-gradient(
    90deg,
    transparent 0%,
    rgba(255, 255, 255, 0.2) 20%,
    rgba(255, 255, 255, 0.5) 50%,
    rgba(255, 255, 255, 0.2) 80%,
    transparent 100%
  );
}

.floating-jump-bottom-btn {
  position: absolute;
  right: 10px;
  bottom: 8px;
  width: 32px;
  height: 32px;
  border-radius: 50%;
  border: 1px solid rgba(226, 232, 240, 0.58);
  background: rgba(8, 14, 24, 0.74);
  color: #cbd5e1;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  z-index: 70;
  transition: all 0.2s ease;
  box-shadow:
    0 0 0 1px rgba(15, 23, 42, 0.9),
    0 6px 18px rgba(0, 0, 0, 0.38);
}

.floating-jump-bottom-btn:hover {
  color: #f8fafc;
  border-color: rgba(248, 250, 252, 0.9);
  background: rgba(15, 23, 42, 0.88);
  box-shadow:
    0 0 0 1px rgba(148, 163, 184, 0.52),
    0 8px 20px rgba(0, 0, 0, 0.42);
}

.scroll-spacer {
  height: 50vh; /* Allow scrolling past end */
  flex-shrink: 0;
}
</style>
