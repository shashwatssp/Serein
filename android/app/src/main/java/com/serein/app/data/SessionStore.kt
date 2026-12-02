package com.serein.app.data

import android.content.Context
import android.util.Base64
import androidx.room.Dao
import androidx.room.Database
import androidx.room.Entity
import androidx.room.ForeignKey
import androidx.room.Index
import androidx.room.Insert
import androidx.room.PrimaryKey
import androidx.room.Query
import androidx.room.Room
import androidx.room.RoomDatabase
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import net.zetetic.database.sqlcipher.SupportOpenHelperFactory
import java.security.KeyStore
import java.security.SecureRandom
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties

@Entity(tableName = "sessions")
data class SessionEntity(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    val startedAt: Long = System.currentTimeMillis(),
    val endedAt: Long? = null,
)

@Entity(
    tableName = "turns",
    foreignKeys = [
        ForeignKey(
            entity = SessionEntity::class,
            parentColumns = ["id"],
            childColumns = ["sessionId"],
            onDelete = ForeignKey.CASCADE,
        ),
    ],
    indices = [Index("sessionId")],
)
data class TurnEntity(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    val sessionId: Long,
    val role: String,
    val text: String,
    val route: String,
    val createdAt: Long = System.currentTimeMillis(),
)

@Dao
interface SessionDao {
    @Insert
    suspend fun insertSession(session: SessionEntity): Long

    @Insert
    suspend fun insertTurn(turn: TurnEntity)

    @Query("UPDATE sessions SET endedAt = :endedAt WHERE id = :id")
    suspend fun endSession(id: Long, endedAt: Long)

    @Query("SELECT * FROM turns WHERE sessionId = :sessionId ORDER BY id ASC")
    suspend fun turns(sessionId: Long): List<TurnEntity>
}

@Database(entities = [SessionEntity::class, TurnEntity::class], version = 1, exportSchema = false)
abstract class SereinDatabase : RoomDatabase() {
    abstract fun sessions(): SessionDao
}

class SessionStore private constructor(
    private val database: SereinDatabase,
) {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val mutex = Mutex()
    private var sessionId: Long? = null

    fun record(role: String, text: String, route: String) {
        scope.launch {
            mutex.withLock {
                val id = sessionId ?: database.sessions().insertSession(SessionEntity()).also {
                    sessionId = it
                }
                database.sessions().insertTurn(TurnEntity(sessionId = id, role = role, text = text, route = route))
            }
        }
    }

    fun end() {
        val id = sessionId ?: return
        sessionId = null
        scope.launch {
            mutex.withLock {
                database.sessions().endSession(id, System.currentTimeMillis())
            }
        }
    }

    companion object {
        fun open(context: Context): SessionStore? = runCatching {
            System.loadLibrary("sqlcipher")
            val passphrase = DatabaseKey.passphrase(context)
            val database = Room.databaseBuilder(
                context.applicationContext,
                SereinDatabase::class.java,
                "serein.db",
            )
                .openHelperFactory(SupportOpenHelperFactory(passphrase))
                .fallbackToDestructiveMigration(true)
                .build()
            SessionStore(database)
        }.getOrNull()
    }
}

private object DatabaseKey {
    private const val PREFS = "serein_db_key"
    private const val ENTRY = "wrapped"
    private const val KEY_ALIAS = "serein_db_key"
    private const val TRANSFORMATION = "AES/GCM/NoPadding"

    fun passphrase(context: Context): ByteArray {
        val prefs = context.applicationContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        val stored = prefs.getString(ENTRY, null)
        val key = key()
        if (stored == null) {
            val generated = ByteArray(32).also { SecureRandom().nextBytes(it) }
            prefs.edit().putString(ENTRY, wrap(key, generated)).apply()
            return generated
        }
        return unwrap(key, stored)
    }

    private fun key(): SecretKey {
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (store.getEntry(KEY_ALIAS, null) as? KeyStore.SecretKeyEntry)?.let { return it.secretKey }
        val generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        generator.init(
            KeyGenParameterSpec.Builder(
                KEY_ALIAS,
                KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT,
            )
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setKeySize(256)
                .build(),
        )
        return generator.generateKey()
    }

    private fun wrap(key: SecretKey, value: ByteArray): String {
        val cipher = Cipher.getInstance(TRANSFORMATION)
        cipher.init(Cipher.ENCRYPT_MODE, key)
        val encrypted = cipher.doFinal(value)
        return Base64.encodeToString(cipher.iv + encrypted, Base64.NO_WRAP)
    }

    private fun unwrap(key: SecretKey, value: String): ByteArray {
        val bytes = Base64.decode(value, Base64.NO_WRAP)
        val iv = bytes.copyOfRange(0, 12)
        val encrypted = bytes.copyOfRange(12, bytes.size)
        val cipher = Cipher.getInstance(TRANSFORMATION)
        cipher.init(Cipher.DECRYPT_MODE, key, GCMParameterSpec(128, iv))
        return cipher.doFinal(encrypted)
    }
}
