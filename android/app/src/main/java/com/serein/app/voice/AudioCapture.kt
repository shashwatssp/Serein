package com.serein.app.voice

import android.annotation.SuppressLint
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.os.Process
import java.util.concurrent.atomic.AtomicBoolean
import kotlin.math.min

class AudioCapture(
    private val sampleRate: Int = 16_000,
    private val onSamples: (FloatArray) -> Unit,
) {
    private val running = AtomicBoolean(false)
    private var thread: Thread? = null
    private var record: AudioRecord? = null

    @SuppressLint("MissingPermission")
    fun start() {
        if (!running.compareAndSet(false, true)) return
        val minimum = AudioRecord.getMinBufferSize(
            sampleRate,
            AudioFormat.CHANNEL_IN_MONO,
            AudioFormat.ENCODING_PCM_FLOAT,
        )
        val bufferBytes = maxOf(minimum, sampleRate * 4)
        val recorder = AudioRecord(
            MediaRecorder.AudioSource.VOICE_RECOGNITION,
            sampleRate,
            AudioFormat.CHANNEL_IN_MONO,
            AudioFormat.ENCODING_PCM_FLOAT,
            bufferBytes,
        )
        record = recorder
        recorder.startRecording()
        thread = Thread({
            Process.setThreadPriority(Process.THREAD_PRIORITY_AUDIO)
            val frame = FloatArray(min(512, bufferBytes / 4))
            try {
                while (running.get()) {
                    val read = recorder.read(frame, 0, frame.size, AudioRecord.READ_BLOCKING)
                    if (read > 0) onSamples(frame.copyOf(read))
                }
            } finally {
                runCatching { recorder.stop() }
                recorder.release()
            }
        }, "serein-audio-capture").apply { start() }
    }

    fun stop() {
        if (!running.compareAndSet(true, false)) return
        runCatching { record?.stop() }
        thread?.join(1_000)
        thread = null
        record = null
    }
}
