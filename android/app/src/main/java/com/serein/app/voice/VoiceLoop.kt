package com.serein.app.voice

import com.serein.app.CrisisCard
import com.serein.app.SereinRuntime
import com.serein.app.VoiceStatus
import com.serein.app.data.ModelPaths
import com.serein.app.data.SessionStore
import com.serein.app.llm.ChatTurn
import com.serein.app.llm.ExecuTorchEngine
import com.serein.app.llm.PromptBuilder
import com.serein.app.safety.CrisisGate
import com.serein.app.safety.Route
import com.serein.app.safety.splitSentences
import java.util.Locale
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import kotlin.math.sqrt

class VoiceLoop(
    private val context: android.content.Context,
    private val paths: ModelPaths,
    private val gate: CrisisGate,
    private val store: SessionStore? = null,
) {
    private val running = AtomicBoolean(false)
    private val audio = ArrayBlockingQueue<FloatArray>(96)
    private var thread: Thread? = null
    private var capture: AudioCapture? = null
    private var player: AudioPlayer? = null
    private var stt: SpeechToText? = null
    private var tts: TextToSpeech? = null
    private var vad: VoiceActivity? = null
    private var llm: ExecuTorchEngine? = null
    private val promptBuilder = PromptBuilder(context)
    private val history = mutableListOf<ChatTurn>()
    private val region: String
        get() = Locale.getDefault().country.ifBlank { "IN" }

    fun isRunning(): Boolean = running.get()

    fun start() {
        if (!running.compareAndSet(false, true)) return
        SereinRuntime.setStatus(VoiceStatus.PREPARING)
        SereinRuntime.update { it.copy(error = null) }
        thread = Thread({ runLoop() }, "serein-voice-loop").apply { start() }
    }

    fun stop() {
        if (!running.compareAndSet(true, false)) return
        player?.stop()
        capture?.stop()
        audio.clear()
        thread?.join(2_000)
        thread = null
        closeModels()
        store?.end()
        SereinRuntime.setStatus(VoiceStatus.IDLE)
    }

    private fun runLoop() {
        try {
            stt = SpeechToText(paths)
            tts = TextToSpeech(paths)
            vad = VoiceActivity(paths.vad)
            llm = ExecuTorchEngine(paths.llm.absolutePath, paths.tokenizer.absolutePath, 0.4f)
            player = AudioPlayer()
            capture = AudioCapture { samples ->
                if (running.get() && !audio.offer(samples)) {
                    audio.poll()
                    audio.offer(samples)
                }
            }
            capture?.start()
            SereinRuntime.setStatus(VoiceStatus.LISTENING)

            while (running.get()) {
                val chunk = audio.poll(200, TimeUnit.MILLISECONDS) ?: continue
                val segments = vad?.accept(chunk).orEmpty()
                for (segment in segments) {
                    if (!running.get()) break
                    handleUtterance(segment)
                }
            }
        } catch (error: Throwable) {
            SereinRuntime.fail(error.message ?: error.javaClass.simpleName)
        } finally {
            running.set(false)
            capture?.stop()
            closeModels()
            store?.end()
        }
    }

    private fun handleUtterance(samples: FloatArray) {
        val recognizer = stt ?: return
        val text = recognizer.transcribe(samples).trim()
        if (text.isBlank()) return
        SereinRuntime.update { it.copy(transcript = text) }
        SereinRuntime.addMessage("user", text)

        val decision = gate.classify(text, region)
        store?.record("user", text, decision.route.value)
        if (decision.route == Route.HIGH || decision.route == Route.MEDIUM) {
            val helplines = decision.helplines
            SereinRuntime.setCrisis(
                CrisisCard(
                    title = "You matter",
                    body = decision.message,
                    helplines = helplines,
                ),
            )
            SereinRuntime.addMessage("assistant", decision.message)
            store?.record("assistant", decision.message, decision.route.value)
            speak(decision.message)
            return
        }

        if (decision.route == Route.LOW) {
            SereinRuntime.setCrisis(
                CrisisCard(
                    title = "Support is available",
                    body = decision.message,
                    helplines = decision.helplines,
                ),
            )
        }

        val prompt = promptBuilder.build(history + ChatTurn("user", text), decision.systemSuffix)
        SereinRuntime.setStatus(VoiceStatus.THINKING)
        val raw = llm?.generate(prompt, 512).orEmpty()
        if (!running.get()) return
        if (raw.isBlank()) {
            SereinRuntime.fail("The local model returned an empty reply.")
            return
        }
        val checked = gate.checkOutput(raw)
        if (checked.replaced) {
            SereinRuntime.setCrisis(
                CrisisCard(
                    title = "You matter",
                    body = checked.text,
                    helplines = decision.helplines,
                ),
            )
        }
        history += ChatTurn("user", text)
        history += ChatTurn("assistant", checked.text)
        while (history.size > 12) history.removeAt(0)
        SereinRuntime.addMessage("assistant", checked.text)
        store?.record("assistant", checked.text, decision.route.value)
        speak(checked.text)
    }

    private fun speak(text: String) {
        val engine = tts ?: return
        val sentences = splitSentences(text).ifEmpty { listOf(text) }
        for (sentence in sentences.take(5)) {
            if (!running.get()) return
            SereinRuntime.setStatus(VoiceStatus.SPEAKING)
            val samples = runCatching { engine.synthesize(sentence) }.getOrNull() ?: return
            if (samples.isEmpty()) continue
            val audioPlayer = player ?: return
            audioPlayer.play(samples, engine.sampleRate)
            if (waitForBarge(audioPlayer)) {
                audioPlayer.stop()
                vad?.reset()
                drainAudio()
                SereinRuntime.setStatus(VoiceStatus.LISTENING)
                return
            }
        }
        drainAudio()
        vad?.reset()
        if (running.get()) SereinRuntime.setStatus(VoiceStatus.LISTENING)
    }

    private fun waitForBarge(audioPlayer: AudioPlayer): Boolean {
        while (audioPlayer.isPlaying() && running.get()) {
            val chunk = audio.poll(60, TimeUnit.MILLISECONDS) ?: continue
            if (rms(chunk) > 0.018f) return true
        }
        return false
    }

    private fun drainAudio() {
        audio.clear()
    }

    private fun closeModels() {
        runCatching { capture?.stop() }
        runCatching { player?.stop() }
        runCatching { stt?.close() }
        runCatching { tts?.close() }
        runCatching { vad?.close() }
        runCatching { llm?.close() }
        capture = null
        player = null
        stt = null
        tts = null
        vad = null
        llm = null
    }

    private fun rms(samples: FloatArray): Float {
        if (samples.isEmpty()) return 0f
        var sum = 0.0
        for (value in samples) sum += value.toDouble() * value
        return sqrt(sum / samples.size).toFloat()
    }
}
