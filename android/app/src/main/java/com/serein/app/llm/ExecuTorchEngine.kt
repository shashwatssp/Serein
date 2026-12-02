package com.serein.app.llm

import org.pytorch.executorch.LlamaCallback
import org.pytorch.executorch.LlamaModule
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

interface LlmEngine {
    fun generate(prompt: String, seqLen: Int = 512): String
    fun stop()
    fun close()
}

class ExecuTorchEngine(
    modelPath: String,
    tokenizerPath: String,
    temperature: Float = 0.4f,
) : LlmEngine {

    private val module = LlamaModule(modelPath, tokenizerPath, temperature)
    private val lock = Any()

    override fun generate(prompt: String, seqLen: Int): String = synchronized(lock) {
        val output = StringBuilder()
        val done = CountDownLatch(1)
        val callback = object : LlamaCallback {
            override fun onResult(result: String) {
                output.append(result)
            }

            override fun onStats(tps: Float) {
                done.countDown()
            }
        }
        val code = module.generate(prompt, seqLen, callback, false)
        if (code != 0) {
            throw IllegalStateException("ExecuTorch returned error code $code")
        }
        done.await(180, TimeUnit.SECONDS)
        output.toString().trim()
    }

    override fun stop() {
        module.stop()
    }

    override fun close() {
        runCatching { module.resetNative() }
    }
}
