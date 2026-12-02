package com.serein.app.data

import android.content.Context
import com.serein.app.BuildConfig
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.apache.commons.compress.archivers.tar.TarArchiveInputStream
import org.apache.commons.compress.compressors.bzip2.BZip2CompressorInputStream
import java.io.BufferedInputStream
import java.io.File
import java.io.FileInputStream
import java.io.FileOutputStream
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest

data class InstallProgress(
    val model: String,
    val role: String,
    val received: Long,
    val total: Long,
    val message: String,
) {
    val fraction: Float
        get() = if (total <= 0) 0f else (received.toDouble() / total.toDouble()).toFloat().coerceIn(0f, 1f)
}

class ModelInstaller(private val context: Context) {

    private val specs = ModelManifest.load(context)
    private val root = File(context.filesDir, "models")

    fun paths(): ModelPaths = ModelManifest.paths(context)

    fun installed(): Boolean = specs.all { spec ->
        val file = target(spec)
        if (spec.archive != null) {
            file.isDirectory && spec.files.all { File(file, it).exists() }
        } else {
            file.isFile && file.length() == spec.sizeBytes
        }
    }

    suspend fun installAll(onProgress: (InstallProgress) -> Unit = {}) = withContext(Dispatchers.IO) {
        if (!installed() && !BuildConfig.ALLOW_MODEL_DOWNLOAD) {
            throw IllegalStateException(
                "This strict build has no network permission. Side-load the models with " +
                    "scripts/push_models.sh or use the standard flavor.",
            )
        }
        for (spec in specs) {
            val file = target(spec)
            if (spec.archive != null) {
                if (file.isDirectory && spec.files.all { File(file, it).exists() }) continue
                val archive = File(context.cacheDir, "models/${spec.name}.tar.bz2")
                archive.parentFile?.mkdirs()
                if (!archive.isFile || sha256(archive) != spec.sha256) {
                    download(spec, archive, onProgress)
                }
                extractTarBz2(spec, archive, file)
                archive.delete()
            } else {
                if (file.isFile && file.length() == spec.sizeBytes) continue
                file.parentFile?.mkdirs()
                if (!file.isFile || sha256(file) != spec.sha256) {
                    download(spec, file, onProgress)
                }
            }
            onProgress(InstallProgress(spec.name, spec.role, spec.sizeBytes, spec.sizeBytes, "ready"))
        }
    }

    private fun target(spec: ModelSpec): File = File(context.filesDir, spec.dest)

    private fun download(spec: ModelSpec, target: File, onProgress: (InstallProgress) -> Unit) {
        val part = File(target.path + ".part")
        part.parentFile?.mkdirs()
        var existing = if (part.isFile) part.length() else 0L
        var attempt = 0
        while (attempt < 3) {
            attempt++
            val connection = (URL(spec.url).openConnection() as HttpURLConnection).apply {
                connectTimeout = 30_000
                readTimeout = 60_000
                instanceFollowRedirects = true
                setRequestProperty("User-Agent", "Serein/0.1")
                if (existing > 0) setRequestProperty("Range", "bytes=$existing-")
            }
            try {
                val code = connection.responseCode
                val append = existing > 0 && code == HttpURLConnection.HTTP_PARTIAL
                val start = if (append) existing else 0L
                if (!append && existing > 0) {
                    part.delete()
                    existing = 0
                }
                if (code !in 200..299) throw IllegalStateException("HTTP $code for ${spec.name}")
                val total = existing + (connection.contentLengthLong.takeIf { it > 0 } ?: 0L)
                connection.inputStream.use { input ->
                    FileOutputStream(part, append).use { output ->
                        val buffer = ByteArray(256 * 1024)
                        var received = start
                        var lastReport = 0L
                        while (true) {
                            val read = input.read(buffer)
                            if (read < 0) break
                            output.write(buffer, 0, read)
                            received += read
                            if (received - lastReport > 4L * 1024 * 1024) {
                                lastReport = received
                                onProgress(
                                    InstallProgress(
                                        spec.name,
                                        spec.role,
                                        received,
                                        if (total > 0) total else spec.sizeBytes,
                                        "downloading",
                                    ),
                                )
                            }
                        }
                    }
                }
                if (part.length() != spec.sizeBytes) {
                    throw IllegalStateException("Size mismatch for ${spec.name}")
                }
                val digest = sha256(part)
                if (digest != spec.sha256) {
                    part.delete()
                    throw IllegalStateException("SHA-256 mismatch for ${spec.name}")
                }
                target.delete()
                if (!part.renameTo(target)) {
                    part.copyTo(target, overwrite = true)
                    part.delete()
                }
                return
            } catch (error: Exception) {
                if (attempt >= 3) throw error
                existing = if (part.isFile) part.length() else 0L
            } finally {
                connection.disconnect()
            }
        }
    }

    private fun extractTarBz2(spec: ModelSpec, archive: File, destination: File) {
        destination.mkdirs()
        val canonicalDestination = destination.canonicalFile
        FileInputStream(archive).use { fileInput ->
            BufferedInputStream(fileInput).use { buffered ->
                BZip2CompressorInputStream(buffered, true).use { bzip ->
                    TarArchiveInputStream(bzip).use { tar ->
                        while (true) {
                            val entry = tar.nextEntry ?: break
                            val name = entry.name.replace('\\', '/').trimStart('.', '/')
                            if (name.isEmpty()) continue
                            val segments = name.split('/')
                            val relative = if (segments.firstOrNull() == destination.name) {
                                segments.drop(1).joinToString("/")
                            } else {
                                name
                            }
                            if (relative.isEmpty()) continue
                            val outFile = File(destination, relative)
                            if (!outFile.canonicalPath.startsWith(canonicalDestination.path + File.separator) &&
                                outFile.canonicalPath != canonicalDestination.path
                            ) {
                                throw IllegalStateException("Unsafe archive entry: $name")
                            }
                            if (entry.isDirectory) {
                                outFile.mkdirs()
                            } else {
                                outFile.parentFile?.mkdirs()
                                FileOutputStream(outFile).use { output -> tar.copyTo(output) }
                            }
                        }
                    }
                }
            }
        }
        for (required in spec.files) {
            if (!File(destination, required).exists()) {
                throw IllegalStateException("Archive for ${spec.name} missing $required")
            }
        }
    }

    companion object {
        fun sha256(file: File): String {
            val digest = MessageDigest.getInstance("SHA-256")
            FileInputStream(file).use { input ->
                val buffer = ByteArray(1024 * 1024)
                while (true) {
                    val read = input.read(buffer)
                    if (read < 0) break
                    digest.update(buffer, 0, read)
                }
            }
            return digest.digest().joinToString("") { "%02x".format(it) }
        }
    }
}
