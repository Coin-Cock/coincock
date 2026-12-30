package app.coincock.mobile

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.net.ConnectivityManager
import android.os.Build
import android.os.IBinder
import android.util.Base64
import androidx.core.app.NotificationCompat
import androidx.core.content.ContextCompat
import org.json.JSONObject
import java.io.IOException
import java.net.URL
import java.security.KeyStore
import java.security.cert.CertificateFactory
import java.security.cert.CertificateException
import java.security.cert.CertPathValidatorException
import java.util.concurrent.atomic.AtomicLong
import java.util.concurrent.atomic.AtomicReference
import javax.net.ssl.HttpsURLConnection
import javax.net.ssl.SSLContext
import javax.net.ssl.SSLPeerUnverifiedException
import javax.net.ssl.SSLSocketFactory
import javax.net.ssl.TrustManagerFactory

class AlertMonitorService : Service() {
    private var active: Monitor? = null
    private val socialSound by lazy { SocialMonitorAlertSound(this) }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val monitor = current()
        if (monitor == null || monitor.id != intent?.getLongExtra(MONITOR_ID, 0L)) {
            if (monitor == null) stopSelf(startId)
            return START_NOT_STICKY
        }
        val config = monitor.config
        val manager = getSystemService(NotificationManager::class.java)
        if (!manager.areNotificationsEnabled()) {
            finish(monitor, startId)
            return START_NOT_STICKY
        }
        manager.createNotificationChannel(NotificationChannel(
            MONITOR_CHANNEL, config.getString("monitorChannel"), NotificationManager.IMPORTANCE_LOW
        ))
        manager.createNotificationChannel(NotificationChannel(
            ALERT_CHANNEL, config.getString("alertChannel"), NotificationManager.IMPORTANCE_HIGH
        ).apply { setSound(null, null) })
        val ongoing = notification(MONITOR_CHANNEL, config.getString("ongoingTitle"), config.getString("ongoingBody"))
            .setOngoing(true).setOnlyAlertOnce(true).build()
        val serviceType = if (Build.VERSION.SDK_INT >= 34) ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE else 0
        startForeground(MONITOR_NOTIFICATION, ongoing, serviceType)

        active = monitor
        monitor.start(Thread({
            try {
                listen(monitor, manager)
            } catch (_: InterruptedException) {
                // Cancelling the session also wakes offline and retry waits.
            } catch (_: RuntimeException) {
                // Invalid service state ends the session.
            } catch (_: org.json.JSONException) {
                // A malformed response ends the session.
            } finally {
                finish(monitor, startId)
            }
        }, "CoincockAlerts"))
        return START_NOT_STICKY
    }

    override fun onDestroy() {
        active?.let { monitor ->
            currentMonitor.compareAndSet(monitor, null)
            monitor.cancel()
        }
        socialSound.close()
        super.onDestroy()
    }

    private fun finish(monitor: Monitor, startId: Int) {
        if (currentMonitor.compareAndSet(monitor, null)) {
            monitor.cancel()
            stopSelf(startId)
        }
    }

    private fun listen(monitor: Monitor, manager: NotificationManager) {
        val config = monitor.config
        val socketFactory = try {
            if (config.isNull("ca")) null else privateTrust(config.getString("ca"))
        } catch (_: Exception) {
            return
        }
        var cursor: Long? = null
        var retry = FIRST_RETRY
        val connectivity = getSystemService(ConnectivityManager::class.java) ?: return
        AlertMonitorNetwork(connectivity, monitor::networkLost).use { network ->
            while (!monitor.cancelled) {
                val revision = network.awaitNetwork()
                if (monitor.cancelled || !manager.areNotificationsEnabled() ||
                    manager.getNotificationChannel(ALERT_CHANNEL)?.importance == NotificationManager.IMPORTANCE_NONE) return
                try {
                    val page = fetchEvents(monitor, cursor, socketFactory) ?: return
                    if (monitor.cancelled) return
                    if (cursor == null) monitor.baseline = page.getLong("cursor")
                    cursor = page.getLong("cursor")
                    val events = page.getJSONArray("events")
                    for (index in 0 until events.length()) {
                        if (monitor.cancelled) return
                        val event = events.getJSONObject(index)
                        socialSound.play(event.getString("audio_file")) { !monitor.cancelled }
                        if (event.getInt("notify") == 1) {
                            val alert = notification(ALERT_CHANNEL, config.getString("alertTitle"), config.getString("alertBody"))
                                .setAutoCancel(true)
                                .setSilent(true)
                                .build()
                            manager.notify("alert-${event.getLong("id")}", ALERT_NOTIFICATION, alert)
                        }
                    }
                    monitor.delivered = page.getLong("cursor")
                    monitor.ready = true
                    retry = FIRST_RETRY
                } catch (error: IOException) {
                    if (monitor.cancelled || isTrustFailure(error)) return
                    monitor.ready = false
                    network.awaitRetry(revision, retry)
                    retry = (retry * 2).coerceAtMost(MAX_RETRY)
                }
            }
        }
    }

    private fun isTrustFailure(error: IOException): Boolean =
        generateSequence<Throwable>(error) { it.cause }.any {
            it is CertificateException || it is CertPathValidatorException || it is SSLPeerUnverifiedException
        }

    private fun fetchEvents(monitor: Monitor, cursor: Long?, privateTrust: SSLSocketFactory?): JSONObject? {
        val query = cursor?.let { "?after=$it" } ?: ""
        val request = URL("${monitor.origin}/alert/trigger-events$query").openConnection() as HttpsURLConnection
        request.instanceFollowRedirects = false
        request.connectTimeout = 8000
        request.readTimeout = 26000
        request.setRequestProperty("x-trade-token", monitor.token)
        if (privateTrust != null) request.sslSocketFactory = privateTrust
        try {
            if (!monitor.attach(request)) return null
            when (request.responseCode) {
                200 -> return request.inputStream.bufferedReader(Charsets.UTF_8).use { JSONObject(it.readText()) }
                401, 403 -> return null
                else -> throw IOException("ALERT_MONITOR_REQUEST_FAILED")
            }
        } finally {
            monitor.detach(request)
            request.disconnect()
        }
    }

    private fun privateTrust(encodedCa: String): SSLSocketFactory {
        val data = Base64.decode(encodedCa, Base64.URL_SAFE or Base64.NO_WRAP or Base64.NO_PADDING)
        val certificate = CertificateFactory.getInstance("X.509").generateCertificate(data.inputStream())
        val store = KeyStore.getInstance(KeyStore.getDefaultType()).apply {
            load(null)
            setCertificateEntry("coincock-backend", certificate)
        }
        val trust = TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm()).apply { init(store) }
        return SSLContext.getInstance("TLS").apply { init(null, trust.trustManagers, null) }.socketFactory
    }

    private fun notification(channel: String, title: String, text: String): NotificationCompat.Builder {
        val open = Intent(this, MainActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP)
        val action = PendingIntent.getActivity(this, 0, open, PendingIntent.FLAG_IMMUTABLE)
        return NotificationCompat.Builder(this, channel).setSmallIcon(R.drawable.ic_alert_notification)
            .setContentTitle(title).setContentText(text).setContentIntent(action)
    }

    internal class Monitor(val id: Long, val config: JSONObject, val token: String) {
        val origin = config.getString("origin")
        @Volatile var baseline = -1L
        @Volatile var delivered = -1L
        @Volatile var ready = false
        @Volatile var cancelled = false
            private set
        private var worker: Thread? = null
        private var connection: HttpsURLConnection? = null

        @Synchronized fun start(thread: Thread) {
            if (cancelled) return
            worker = thread
            thread.start()
        }

        @Synchronized fun attach(request: HttpsURLConnection): Boolean {
            if (cancelled) return false
            connection = request
            return true
        }

        @Synchronized fun detach(request: HttpsURLConnection) {
            if (connection === request) connection = null
        }

        fun networkLost() {
            ready = false
            val request = synchronized(this) { connection }
            request?.disconnect()
        }

        fun cancel() {
            val request = synchronized(this) {
                cancelled = true
                worker?.interrupt()
                connection
            }
            request?.disconnect()
        }
    }

    companion object {
        private const val MONITOR_ID = "alert-monitor-id"
        private const val FIRST_RETRY = 3000L
        private const val MAX_RETRY = 30000L
        private const val MONITOR_NOTIFICATION = 7301
        private const val ALERT_NOTIFICATION = 7302
        private const val MONITOR_CHANNEL = "coincock-alert-monitor"
        private const val ALERT_CHANNEL = "coincock-trigger-alerts"
        private val nextId = AtomicLong()
        private val currentMonitor = AtomicReference<Monitor?>()

        internal fun current(): Monitor? = currentMonitor.get()

        @Synchronized internal fun start(context: Context, config: JSONObject, token: String) {
            val monitor = Monitor(nextId.incrementAndGet(), config, token)
            currentMonitor.getAndSet(monitor)?.cancel()
            val intent = Intent(context, AlertMonitorService::class.java).putExtra(MONITOR_ID, monitor.id)
            try {
                ContextCompat.startForegroundService(context, intent)
            } catch (error: RuntimeException) {
                currentMonitor.compareAndSet(monitor, null)
                monitor.cancel()
                context.stopService(intent)
                throw error
            }
        }

        @Synchronized internal fun stop(context: Context) {
            currentMonitor.getAndSet(null)?.cancel()
            context.stopService(Intent(context, AlertMonitorService::class.java))
        }
    }
}
