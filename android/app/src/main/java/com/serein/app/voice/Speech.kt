package com.serein.app.voice

import com.k2fsa.sherpa.onnx.OfflineMoonshineModelConfig
import com.k2fsa.sherpa.onnx.OfflineModelConfig
import com.k2fsa.sherpa.onnx.OfflineRecognizer
import com.k2fsa.sherpa.onnx.OfflineRecognizerConfig
import com.serein.app.data.ModelPaths
import java.io.File

class SpeechToText(paths: ModelPaths) {
    private val recognizer = OfflineRecognizer(
        null,
        OfflineRecognizerConfig(
            modelConfig = OfflineModelConfig(
                moonshine = OfflineMoonshineModelConfig(
                    encoder = paths.sttEncoder.absolutePath,
                    mergedDecoder = paths.sttDecoder.absolutePath,
                ),
                tokens = paths.sttTokens.absolutePath,
                numThreads = 2,
                provider = "cpu",
            ),
        ),
    )

    val sampleRate: Int = 16_000

    fun transcribe(samples: FloatArray): String {
        if (samples.isEmpty()) return ""
        val stream = recognizer.createStream()
        return try {
            stream.acceptWaveform(samples, sampleRate)
            recognizer.decode(stream)
            recognizer.getResult(stream).text.trim()
        } finally {
            stream.release()
        }
    }

    fun close() {
        runCatching { recognizer.release() }
    }
}

class TextToSpeech(paths: ModelPaths) {
    private val tts = com.k2fsa.sherpa.onnx.OfflineTts(
        null,
        com.k2fsa.sherpa.onnx.OfflineTtsConfig(
            model = com.k2fsa.sherpa.onnx.OfflineTtsModelConfig(
                vits = com.k2fsa.sherpa.onnx.OfflineTtsVitsModelConfig(
                    model = paths.ttsModel.absolutePath,
                    tokens = paths.ttsTokens.absolutePath,
                    dataDir = paths.ttsDataDir.absolutePath,
                ),
                numThreads = 2,
                provider = "cpu",
            ),
        ),
    )

    val sampleRate: Int = tts.sampleRate()

    fun synthesize(text: String): FloatArray = tts.generate(text, sid = 0, speed = 0.95f).samples

    fun close() {
        runCatching { tts.release() }
    }
}

class VoiceActivity(private val model: File) {
    private val vad = com.k2fsa.sherpa.onnx.Vad(
        null,
        com.k2fsa.sherpa.onnx.VadModelConfig(
            sileroVadModelConfig = com.k2fsa.sherpa.onnx.SileroVadModelConfig(
                model = model.absolutePath,
                threshold = 0.5f,
                minSilenceDuration = 0.45f,
                minSpeechDuration = 0.25f,
                maxSpeechDuration = 12.0f,
                windowSize = 512,
            ),
            sampleRate = 16_000,
            numThreads = 1,
            provider = "cpu",
        ),
    )

    fun accept(samples: FloatArray): List<FloatArray> {
        vad.acceptWaveform(samples)
        val segments = mutableListOf<FloatArray>()
        while (!vad.empty()) {
            segments += vad.front().samples
            vad.pop()
        }
        return segments
    }

    fun reset() {
        runCatching { vad.reset() }
        runCatching { vad.clear() }
    }

    fun flush(): List<FloatArray> {
        vad.flush()
        val segments = mutableListOf<FloatArray>()
        while (!vad.empty()) {
            segments += vad.front().samples
            vad.pop()
        }
        return segments
    }

    fun close() {
        runCatching { vad.release() }
    }
}
