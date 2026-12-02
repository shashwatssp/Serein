package com.serein.app.voice

import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioTrack
import java.util.concurrent.atomic.AtomicBoolean

class AudioPlayer {
    private val playing = AtomicBoolean(false)
    private val stopRequested = AtomicBoolean(false)
    private var track: AudioTrack? = null
    private var thread: Thread? = null

    fun isPlaying(): Boolean = playing.get()

    fun play(samples: FloatArray, sampleRate: Int) {
        stop()
        if (samples.isEmpty()) return
        stopRequested.set(false)
        playing.set(true)
        val attributes = AudioAttributes.Builder()
            .setUsage(AudioAttributes.USAGE_ASSISTANCE_ACCESSIBILITY)
            .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
            .build()
        val format = AudioFormat.Builder()
            .setEncoding(AudioFormat.ENCODING_PCM_FLOAT)
            .setSampleRate(sampleRate)
            .setChannelMask(AudioFormat.CHANNEL_OUT_MONO)
            .build()
        val minBuffer = AudioTrack.getMinBufferSize(
            sampleRate,
            AudioFormat.CHANNEL_OUT_MONO,
            AudioFormat.ENCODING_PCM_FLOAT,
        )
        val audioTrack = AudioTrack.Builder()
            .setAudioAttributes(attributes)
            .setAudioFormat(format)
            .setBufferSizeInBytes(maxOf(minBuffer, sampleRate * 4))
            .setTransferMode(AudioTrack.MODE_STREAM)
            .build()
        track = audioTrack
        audioTrack.play()
        thread = Thread({
            var offset = 0
            try {
                while (offset < samples.size && !stopRequested.get()) {
                    val written = audioTrack.write(
                        samples,
                        offset,
                        samples.size - offset,
                        AudioTrack.WRITE_BLOCKING,
                    )
                    if (written <= 0) break
                    offset += written
                }
                if (!stopRequested.get()) audioTrack.stop()
            } finally {
                runCatching { audioTrack.flush() }
                audioTrack.release()
                playing.set(false)
            }
        }, "serein-audio-player").apply { start() }
    }

    fun stop() {
        stopRequested.set(true)
        runCatching { track?.pause() }
        runCatching { track?.flush() }
        thread?.join(500)
        thread = null
        track = null
        playing.set(false)
    }
}
