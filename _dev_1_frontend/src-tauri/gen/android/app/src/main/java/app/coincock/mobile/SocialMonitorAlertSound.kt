package app.coincock.mobile

import android.content.Context
import android.media.AudioAttributes
import android.media.MediaPlayer
import android.os.Handler
import android.os.Looper

internal class SocialMonitorAlertSound(private val context: Context) {
    private val main = Handler(Looper.getMainLooper())
    private val players = mutableSetOf<MediaPlayer>()

    fun play(name: String, active: () -> Boolean) {
        val resource = when (name) {
            "tv_alert_single_tone.mp3" -> R.raw.tv_alert_single_tone
            "tv_alert_3_audio_mix.mp3" -> R.raw.tv_alert_3_audio_mix
            "tv_alert_alarm.mp3" -> R.raw.tv_alert_alarm
            "tv_alert_beep.mp3" -> R.raw.tv_alert_beep
            "tv_alert_call.mp3" -> R.raw.tv_alert_call
            "tv_alert_light.mp3" -> R.raw.tv_alert_light
            "tv_alert_fault.mp3" -> R.raw.tv_alert_fault
            "tv_alert_handbell.mp3" -> R.raw.tv_alert_handbell
            else -> return
        }
        main.post {
            if (!active()) return@post
            val attributes = AudioAttributes.Builder()
                .setUsage(AudioAttributes.USAGE_NOTIFICATION_EVENT)
                .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                .build()
            val player = MediaPlayer.create(context, resource, attributes, 0) ?: return@post
            players.add(player)
            player.setVolume(0.9f, 0.9f)
            player.setOnCompletionListener(::release)
            player.setOnErrorListener { failed, _, _ -> release(failed); true }
            try {
                player.start()
            } catch (_: IllegalStateException) {
                release(player)
            }
        }
    }

    private fun release(player: MediaPlayer) {
        if (players.remove(player)) player.release()
    }

    fun close() {
        main.removeCallbacksAndMessages(null)
        players.toList().forEach(::release)
    }
}
