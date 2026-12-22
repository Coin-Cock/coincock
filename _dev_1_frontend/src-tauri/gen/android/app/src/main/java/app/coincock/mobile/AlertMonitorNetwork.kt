package app.coincock.mobile

import android.net.ConnectivityManager
import android.net.Network
import android.os.SystemClock

internal class AlertMonitorNetwork(
    private val manager: ConnectivityManager,
    private val onDisconnected: () -> Unit
) : AutoCloseable {
    private val changed = java.lang.Object()
    private var network: Network? = null
    private var revision = 0L
    private val callback = object : ConnectivityManager.NetworkCallback() {
        override fun onAvailable(available: Network) {
            synchronized(changed) {
                if (available != network) {
                    network = available
                    revision++
                    changed.notifyAll()
                }
            }
        }

        override fun onLost(lost: Network) {
            synchronized(changed) {
                if (network != lost) return
                network = null
                revision++
                changed.notifyAll()
            }
            onDisconnected()
        }
    }

    init {
        manager.registerDefaultNetworkCallback(callback)
    }

    fun awaitNetwork(): Long = synchronized(changed) {
        while (network == null) changed.wait()
        revision
    }

    fun awaitRetry(observedRevision: Long, delayMillis: Long) = synchronized(changed) {
        val deadline = SystemClock.elapsedRealtime() + delayMillis
        while (revision == observedRevision) {
            val remaining = deadline - SystemClock.elapsedRealtime()
            if (remaining <= 0) break
            changed.wait(remaining)
        }
    }

    override fun close() {
        manager.unregisterNetworkCallback(callback)
    }
}
