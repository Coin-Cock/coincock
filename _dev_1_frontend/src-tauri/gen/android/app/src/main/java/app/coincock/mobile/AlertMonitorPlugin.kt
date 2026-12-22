package app.coincock.mobile

import android.app.Activity
import android.content.Intent
import android.net.Uri
import android.provider.Settings
import app.tauri.annotation.Command
import app.tauri.annotation.InvokeArg
import app.tauri.annotation.TauriPlugin
import app.tauri.plugin.Invoke
import app.tauri.plugin.JSObject
import app.tauri.plugin.Plugin
import org.json.JSONObject

@InvokeArg
internal class MonitorArgs {
    lateinit var origin: String
    var ca: String? = null
    lateinit var ongoingTitle: String
    lateinit var ongoingBody: String
    lateinit var alertTitle: String
    lateinit var alertBody: String
    lateinit var alertChannel: String
    lateinit var monitorChannel: String
    var preferences: Map<String, Boolean> = emptyMap()

    fun toJson(): String = JSONObject()
        .put("origin", origin).put("ca", ca)
        .put("ongoingTitle", ongoingTitle).put("ongoingBody", ongoingBody)
        .put("alertTitle", alertTitle).put("alertBody", alertBody)
        .put("alertChannel", alertChannel).put("monitorChannel", monitorChannel)
        .put("preferences", JSONObject(preferences)).toString()
}

@InvokeArg
internal class MonitorPreferences {
    var preferences: Map<String, Boolean> = emptyMap()
}

@InvokeArg
internal class MonitorSettings {
    lateinit var page: String
}

@TauriPlugin
class AlertMonitorPlugin(private val activity: Activity) : Plugin(activity) {
    @Command
    fun start(invoke: Invoke) {
        val args = invoke.parseArgs(MonitorArgs::class.java)
        try {
            val token = checkNotNull(AndroidCredentialStore(activity.applicationContext).read(args.origin))
            AlertMonitorService.start(activity, JSONObject(args.toJson()), token)
            invoke.resolve()
        } catch (_: Exception) {
            invoke.reject("ALERT_MONITOR_START_FAILED")
        }
    }

    @Command
    fun stop(invoke: Invoke) {
        AlertMonitorService.stop(activity)
        invoke.resolve()
    }

    @Command
    fun status(invoke: Invoke) {
        val monitor = AlertMonitorService.current()
        invoke.resolve(JSObject().put("running", monitor != null)
            .put("ready", monitor?.ready == true).put("origin", monitor?.origin))
    }

    @Command
    fun preferences(invoke: Invoke) {
        AlertMonitorService.current()?.preferences = invoke.parseArgs(MonitorPreferences::class.java).preferences
        invoke.resolve()
    }

    @Command
    fun openSettings(invoke: Invoke) {
        val page = invoke.parseArgs(MonitorSettings::class.java).page
        val settings = when (page) {
            "notifications" -> Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                .putExtra(Settings.EXTRA_APP_PACKAGE, activity.packageName)
            "app" -> Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS)
                .setData(Uri.fromParts("package", activity.packageName, null))
            else -> {
                invoke.reject("ALERT_MONITOR_SETTINGS_FAILED")
                return
            }
        }
        activity.runOnUiThread {
            try {
                activity.startActivity(settings)
                invoke.resolve()
            } catch (_: RuntimeException) {
                invoke.reject("ALERT_MONITOR_SETTINGS_FAILED")
            }
        }
    }
}
