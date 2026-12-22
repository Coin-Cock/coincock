import { tGlobal } from '@/i18n'
import { ref, watch, computed } from 'vue'
import { useMobileLayout } from '@/composables/app/useMobileLayout'
import { readCustomSelectDefault } from '@/utils/customSelectDefault'
import { fetchDiscordMonitorTasks } from '@/components/discordMonitor/discordMonitorTaskService'
import { fetchTelegramMonitorTasks } from '@/components/telegramMonitor/telegramMonitorTaskService'
import { fetchTwitterMonitorTasks } from '@/components/twitterMonitor/twitterMonitorTaskService'
import { buildDiscordAccountLogoIconHtml } from '@/components/account/socialAccounts/discordLogoIcon'
import { buildTelegramAccountLogoIconHtml } from '@/components/account/socialAccounts/telegramLogoIcon'
import { buildTwitterAccountLogoIconHtml } from '@/components/account/socialAccounts/twitterLogoIcon'
import {
  SOCIAL_MEDIA_PLATFORM_DISPLAY_NAME_TELEGRAM,
  SOCIAL_MEDIA_PLATFORM_DISPLAY_NAME_TWITTER,
} from '@/constants/socialMediaPlatformDisplayNames'

export function useSocialMediaAlertState() {
  const socialMediaPlatform = ref('')
  const telegramMonitorTaskId = ref('')
  const telegramMonitorTasks = ref([])
  const telegramMonitorTasksLoading = ref(false)
  const twitterMonitorTaskId = ref('')
  const twitterMonitorTasks = ref([])
  const twitterMonitorTasksLoading = ref(false)
  const discordMonitorTaskId = ref('')
  const discordMonitorTasks = ref([])
  const discordMonitorTasksLoading = ref(false)
  return {
    socialMediaPlatform,
    telegramMonitorTaskId,
    telegramMonitorTasks,
    telegramMonitorTasksLoading,
    twitterMonitorTaskId,
    twitterMonitorTasks,
    twitterMonitorTasksLoading,
    discordMonitorTaskId,
    discordMonitorTasks,
    discordMonitorTasksLoading,
  }
}

export function useSocialMediaAlert(dependencies) {
  const alertIsSocialMediaMode = computed(
    () => dependencies.alertMode.value === dependencies.SOCIAL_MEDIA_ALERT_MODE,
  )
  const alertDiscordSocialMediaPlatformIconHtml = buildDiscordAccountLogoIconHtml({ size: 16 })
  const alertTelegramSocialMediaPlatformIconHtml = buildTelegramAccountLogoIconHtml({ size: 16 })
  const alertTwitterSocialMediaPlatformIconHtml = buildTwitterAccountLogoIconHtml({ size: 16 })
  const socialMediaPlatformOptions = computed(() => [
    {
      value: dependencies.SOCIAL_MEDIA_PLATFORM_DISCORD,
      label: tGlobal('strategy.strategy_alert.text.social_media_platform_discord'),
      iconHtml: alertDiscordSocialMediaPlatformIconHtml,
    },
    {
      value: dependencies.SOCIAL_MEDIA_PLATFORM_TWITTER,
      label: SOCIAL_MEDIA_PLATFORM_DISPLAY_NAME_TWITTER,
      iconHtml: alertTwitterSocialMediaPlatformIconHtml,
    },
    {
      value: dependencies.SOCIAL_MEDIA_PLATFORM_TELEGRAM,
      label: SOCIAL_MEDIA_PLATFORM_DISPLAY_NAME_TELEGRAM,
      iconHtml: alertTelegramSocialMediaPlatformIconHtml,
    },
  ])
  const alertSelectedSocialMediaPlatform = computed(() =>
    String(dependencies.socialMediaPlatform.value || '')
      .trim()
      .toUpperCase(),
  )
  const alertIsTelegramSocialMediaPlatform = computed(
    () => alertSelectedSocialMediaPlatform.value === dependencies.SOCIAL_MEDIA_PLATFORM_TELEGRAM,
  )
  const alertIsTwitterSocialMediaPlatform = computed(
    () => alertSelectedSocialMediaPlatform.value === dependencies.SOCIAL_MEDIA_PLATFORM_TWITTER,
  )
  const alertIsDiscordSocialMediaPlatform = computed(
    () => alertSelectedSocialMediaPlatform.value === dependencies.SOCIAL_MEDIA_PLATFORM_DISCORD,
  )
  const telegramMonitorTaskOptions = computed(() =>
    dependencies.telegramMonitorTasks.value
      .map((task) => {
        const id = String(task?.telegram_monitor_task_id || '').trim()
        if (!id) return null
        return {
          id,
          value: id,
          label: String(task?.telegram_task_alias || '').trim() || id,
        }
      })
      .filter(Boolean),
  )
  const selectedTelegramMonitorTask = computed(
    () =>
      dependencies.telegramMonitorTasks.value.find(
        (task) =>
          String(task?.telegram_monitor_task_id || '').trim() ===
          dependencies.telegramMonitorTaskId.value,
      ) || null,
  )
  const selectedTelegramMonitorTaskLabel = computed(
    () =>
      String(selectedTelegramMonitorTask.value?.telegram_task_alias || '').trim() ||
      dependencies.telegramMonitorTaskId.value,
  )
  const twitterMonitorTaskOptions = computed(() =>
    dependencies.twitterMonitorTasks.value
      .map((task) => {
        const id = String(task?.twitter_monitor_task_id || '').trim()
        if (!id) return null
        return {
          id,
          value: id,
          label: String(task?.twitter_task_alias || '').trim() || id,
        }
      })
      .filter(Boolean),
  )
  const selectedTwitterMonitorTask = computed(
    () =>
      dependencies.twitterMonitorTasks.value.find(
        (task) =>
          String(task?.twitter_monitor_task_id || '').trim() ===
          dependencies.twitterMonitorTaskId.value,
      ) || null,
  )
  const selectedTwitterMonitorTaskLabel = computed(
    () =>
      String(selectedTwitterMonitorTask.value?.twitter_task_alias || '').trim() ||
      dependencies.twitterMonitorTaskId.value,
  )
  const discordMonitorTaskOptions = computed(() =>
    dependencies.discordMonitorTasks.value
      .filter((task) => task?.enabled !== false)
      .map((task) => {
        const id = String(task?.discord_monitor_task_id || '').trim()
        if (!id) return null
        return {
          id,
          value: id,
          label: String(task?.discord_task_alias || '').trim() || id,
        }
      })
      .filter(Boolean),
  )
  const selectedDiscordMonitorTask = computed(
    () =>
      dependencies.discordMonitorTasks.value.find(
        (task) =>
          String(task?.discord_monitor_task_id || '').trim() ===
          dependencies.discordMonitorTaskId.value,
      ) || null,
  )
  const selectedDiscordMonitorTaskLabel = computed(
    () =>
      String(selectedDiscordMonitorTask.value?.discord_task_alias || '').trim() ||
      dependencies.discordMonitorTaskId.value,
  )
  const socialMediaMonitorTaskId = computed({
    get() {
      if (alertIsTelegramSocialMediaPlatform.value) return dependencies.telegramMonitorTaskId.value
      if (alertIsTwitterSocialMediaPlatform.value) return dependencies.twitterMonitorTaskId.value
      if (alertIsDiscordSocialMediaPlatform.value) return dependencies.discordMonitorTaskId.value
      return ''
    },
    set(value) {
      const normalizedTaskId = String(value || '').trim()
      if (alertIsTelegramSocialMediaPlatform.value) {
        dependencies.telegramMonitorTaskId.value = normalizedTaskId
        return
      }
      if (alertIsTwitterSocialMediaPlatform.value) {
        dependencies.twitterMonitorTaskId.value = normalizedTaskId
        return
      }
      if (alertIsDiscordSocialMediaPlatform.value) {
        dependencies.discordMonitorTaskId.value = normalizedTaskId
      }
    },
  })
  const socialMediaMonitorTaskOptions = computed(() => {
    if (alertIsTelegramSocialMediaPlatform.value) return telegramMonitorTaskOptions.value
    if (alertIsTwitterSocialMediaPlatform.value) return twitterMonitorTaskOptions.value
    if (alertIsDiscordSocialMediaPlatform.value) return discordMonitorTaskOptions.value
    return []
  })
  const selectedSocialMediaMonitorTaskLabel = computed(() => {
    if (alertIsTelegramSocialMediaPlatform.value) return selectedTelegramMonitorTaskLabel.value
    if (alertIsTwitterSocialMediaPlatform.value) return selectedTwitterMonitorTaskLabel.value
    if (alertIsDiscordSocialMediaPlatform.value) return selectedDiscordMonitorTaskLabel.value
    return ''
  })
  const loadTelegramMonitorTasksForAlert = async () => {
    if (dependencies.telegramMonitorTasksLoading.value) return
    dependencies.telegramMonitorTasksLoading.value = true
    try {
      const snapshot = await fetchTelegramMonitorTasks()
      dependencies.telegramMonitorTasks.value = Array.isArray(snapshot?.tasks) ? snapshot.tasks : []
    } catch (error) {
      console.error('Alert Telegram Monitor Tasks Error:', error)
      dependencies.telegramMonitorTasks.value = []
    } finally {
      dependencies.telegramMonitorTasksLoading.value = false
    }
  }
  const loadTwitterMonitorTasksForAlert = async () => {
    if (dependencies.twitterMonitorTasksLoading.value) return
    dependencies.twitterMonitorTasksLoading.value = true
    try {
      const snapshot = await fetchTwitterMonitorTasks()
      dependencies.twitterMonitorTasks.value = Array.isArray(snapshot?.tasks) ? snapshot.tasks : []
    } catch (error) {
      console.error('Alert Twitter Monitor Tasks Error:', error)
      dependencies.twitterMonitorTasks.value = []
    } finally {
      dependencies.twitterMonitorTasksLoading.value = false
    }
  }
  const loadDiscordMonitorTasksForAlert = async () => {
    if (dependencies.discordMonitorTasksLoading.value) return
    dependencies.discordMonitorTasksLoading.value = true
    try {
      const snapshot = await fetchDiscordMonitorTasks()
      dependencies.discordMonitorTasks.value = Array.isArray(snapshot?.tasks) ? snapshot.tasks : []
    } catch (error) {
      console.error('Alert Discord Monitor Tasks Error:', error)
      dependencies.discordMonitorTasks.value = []
    } finally {
      dependencies.discordMonitorTasksLoading.value = false
    }
  }
  const loadCurrentSocialMediaMonitorTasksForAlert = async () => {
    if (alertIsTelegramSocialMediaPlatform.value) {
      await loadTelegramMonitorTasksForAlert()
      return
    }
    if (alertIsTwitterSocialMediaPlatform.value) {
      await loadTwitterMonitorTasksForAlert()
      return
    }
    if (alertIsDiscordSocialMediaPlatform.value) {
      await loadDiscordMonitorTasksForAlert()
    }
  }
  const ensureSocialMediaAlertResources = async () => {
    if (!alertIsSocialMediaMode.value) return
    await loadCurrentSocialMediaMonitorTasksForAlert()
  }
  return {
    alertIsSocialMediaMode,
    alertDiscordSocialMediaPlatformIconHtml,
    alertTelegramSocialMediaPlatformIconHtml,
    alertTwitterSocialMediaPlatformIconHtml,
    socialMediaPlatformOptions,
    alertSelectedSocialMediaPlatform,
    alertIsTelegramSocialMediaPlatform,
    alertIsTwitterSocialMediaPlatform,
    alertIsDiscordSocialMediaPlatform,
    telegramMonitorTaskOptions,
    selectedTelegramMonitorTask,
    selectedTelegramMonitorTaskLabel,
    twitterMonitorTaskOptions,
    selectedTwitterMonitorTask,
    selectedTwitterMonitorTaskLabel,
    discordMonitorTaskOptions,
    selectedDiscordMonitorTask,
    selectedDiscordMonitorTaskLabel,
    socialMediaMonitorTaskId,
    socialMediaMonitorTaskOptions,
    selectedSocialMediaMonitorTaskLabel,
    loadTelegramMonitorTasksForAlert,
    loadTwitterMonitorTasksForAlert,
    loadDiscordMonitorTasksForAlert,
    loadCurrentSocialMediaMonitorTasksForAlert,
    ensureSocialMediaAlertResources,
  }
}

export function watchSocialMediaAlert(dependencies) {
  const mobileLayout = useMobileLayout()
  watch(
    dependencies.alertIsSocialMediaMode,
    (enabled) => {
      if (!enabled) return
      if (!dependencies.alertSelectedSocialMediaPlatform.value) {
        const starred = mobileLayout?.compact.value
          ? readCustomSelectDefault(dependencies.platformStorageKey)
          : null
        dependencies.socialMediaPlatform.value = dependencies.socialMediaPlatformOptions.value
          .some(option => option.value === starred) ? starred : dependencies.SOCIAL_MEDIA_PLATFORM_TWITTER
      }
      void dependencies.ensureSocialMediaAlertResources()
    },
    { immediate: true },
  )

  watch(
    dependencies.socialMediaPlatformOptions,
    (options) => {
      if (!dependencies.alertIsSocialMediaMode.value) return
      const current = dependencies.alertSelectedSocialMediaPlatform.value
      if (!current) return
      if (options.some((item) => item.value === current)) return
      dependencies.socialMediaPlatform.value = ''
      dependencies.telegramMonitorTaskId.value = ''
      dependencies.twitterMonitorTaskId.value = ''
      dependencies.discordMonitorTaskId.value = ''
    },
    { immediate: true },
  )

  watch(dependencies.telegramMonitorTaskOptions, (options) => {
    if (!dependencies.telegramMonitorTaskId.value) return
    if (options.some((item) => item.id === dependencies.telegramMonitorTaskId.value)) return
    dependencies.telegramMonitorTaskId.value = ''
  })

  watch(dependencies.twitterMonitorTaskOptions, (options) => {
    if (!dependencies.twitterMonitorTaskId.value) return
    if (options.some((item) => item.id === dependencies.twitterMonitorTaskId.value)) return
    dependencies.twitterMonitorTaskId.value = ''
  })

  watch(dependencies.discordMonitorTaskOptions, (options) => {
    if (!dependencies.discordMonitorTaskId.value) return
    if (options.some((item) => item.id === dependencies.discordMonitorTaskId.value)) return
    dependencies.discordMonitorTaskId.value = ''
  })

  watch(dependencies.alertSelectedSocialMediaPlatform, (platform) => {
    if (!dependencies.alertIsSocialMediaMode.value) return
    if (platform === dependencies.SOCIAL_MEDIA_PLATFORM_TELEGRAM) {
      dependencies.twitterMonitorTaskId.value = ''
      dependencies.discordMonitorTaskId.value = ''
    } else if (platform === dependencies.SOCIAL_MEDIA_PLATFORM_TWITTER) {
      dependencies.telegramMonitorTaskId.value = ''
      dependencies.discordMonitorTaskId.value = ''
    } else if (platform === dependencies.SOCIAL_MEDIA_PLATFORM_DISCORD) {
      dependencies.telegramMonitorTaskId.value = ''
      dependencies.twitterMonitorTaskId.value = ''
    }
    void dependencies.ensureSocialMediaAlertResources()
  })
}
