package com.serein.app.data

import android.content.Context
import org.json.JSONObject
import java.io.File

data class ModelSpec(
    val name: String,
    val role: String,
    val url: String,
    val sizeBytes: Long,
    val sha256: String,
    val dest: String,
    val archive: String? = null,
    val files: List<String> = emptyList(),
)

data class ModelPaths(
    val llm: File,
    val tokenizer: File,
    val sttDir: File,
    val vad: File,
    val ttsDir: File,
) {
    val sttEncoder: File get() = File(sttDir, "encoder_model.ort")
    val sttDecoder: File get() = File(sttDir, "decoder_model_merged.ort")
    val sttTokens: File get() = File(sttDir, "tokens.txt")
    val ttsModel: File get() = findTtsModel()
    val ttsTokens: File get() = File(ttsDir, "tokens.txt")
    val ttsDataDir: File get() = File(ttsDir, "espeak-ng-data")

    private fun findTtsModel(): File {
        val preferred = File(ttsDir, "en_US-amy-low.onnx")
        if (preferred.exists()) return preferred
        return ttsDir.listFiles { file -> file.extension == "onnx" }?.firstOrNull() ?: preferred
    }

    fun ready(): Boolean = llm.exists() && tokenizer.exists() &&
        sttEncoder.exists() && sttDecoder.exists() && sttTokens.exists() &&
        vad.exists() && ttsModel.exists() && ttsTokens.exists() && ttsDataDir.isDirectory
}

object ModelManifest {
    fun load(context: Context): List<ModelSpec> {
        val json = context.assets.open("shared/models_manifest.json").bufferedReader().use { it.readText() }
        val root = JSONObject(json)
        val models = root.getJSONArray("models")
        return buildList {
            for (index in 0 until models.length()) {
                val item = models.getJSONObject(index)
                val files = item.optJSONArray("files")?.let { array ->
                    buildList { for (i in 0 until array.length()) add(array.getString(i)) }
                } ?: emptyList()
                add(
                    ModelSpec(
                        name = item.getString("name"),
                        role = item.getString("role"),
                        url = item.getString("url"),
                        sizeBytes = item.getLong("size_bytes"),
                        sha256 = item.getString("sha256"),
                        dest = item.getString("dest"),
                        archive = item.optString("archive").takeIf { it.isNotEmpty() },
                        files = files,
                    ),
                )
            }
        }
    }

    fun paths(context: Context): ModelPaths {
        val specs = load(context).associateBy { it.role }
        fun file(role: String): File {
            val spec = specs.getValue(role)
            val relative = spec.dest.removePrefix("models/")
            return File(context.filesDir, "models/$relative")
        }
        return ModelPaths(
            llm = file("llm"),
            tokenizer = file("tokenizer"),
            sttDir = file("stt"),
            vad = file("vad"),
            ttsDir = file("tts"),
        )
    }
}
