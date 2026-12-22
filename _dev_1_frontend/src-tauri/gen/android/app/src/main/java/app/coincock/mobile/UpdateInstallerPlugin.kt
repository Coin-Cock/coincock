package app.coincock.mobile

import android.app.Activity
import android.content.Intent
import android.net.Uri
import android.provider.Settings
import androidx.core.content.FileProvider
import app.tauri.annotation.Command
import app.tauri.annotation.TauriPlugin
import app.tauri.plugin.Invoke
import app.tauri.plugin.Plugin
import java.io.File

@TauriPlugin
class UpdateInstallerPlugin(private val activity: Activity) : Plugin(activity) {
    @Command
    fun prepare(invoke: Invoke) {
        activity.runOnUiThread {
            try {
                val ready = activity.packageManager.canRequestPackageInstalls()
                if (!ready) {
                    activity.startActivity(
                        Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES)
                            .setData(Uri.fromParts("package", activity.packageName, null))
                    )
                }
                invoke.resolveObject(ready)
            } catch (_: RuntimeException) {
                invoke.reject("UPDATE_OPEN_FAILED")
            }
        }
    }

    @Command
    fun install(invoke: Invoke) {
        activity.runOnUiThread {
            try {
                val file = File(activity.cacheDir, "updates/coincock-update.apk")
                val uri = FileProvider.getUriForFile(activity, "${activity.packageName}.fileprovider", file)
                activity.startActivity(
                    Intent(Intent.ACTION_VIEW)
                        .setDataAndType(uri, "application/vnd.android.package-archive")
                        .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                )
                invoke.resolve()
            } catch (_: RuntimeException) {
                invoke.reject("UPDATE_OPEN_FAILED")
            }
        }
    }
}
