package com.serein.app

import com.serein.app.safety.Helpline
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update

enum class VoiceStatus {
    IDLE,
    PREPARING,
    LISTENING,
    THINKING,
    SPEAKING,
    ERROR,
}

data class UiMessage(val role: String, val text: String)

data class CrisisCard(
    val title: String,
    val body: String,
    val helplines: List<Helpline>,
)

data class SereinUiState(
    val status: VoiceStatus = VoiceStatus.IDLE,
    val messages: List<UiMessage> = emptyList(),
    val transcript: String = "",
    val crisis: CrisisCard? = null,
    val error: String? = null,
    val modelsReady: Boolean = false,
    val installing: Boolean = false,
    val installMessage: String = "",
    val installFraction: Float = 0f,
)

object SereinRuntime {
    private val mutable = MutableStateFlow(SereinUiState())
    val state = mutable.asStateFlow()

    fun update(transform: (SereinUiState) -> SereinUiState) {
        mutable.update(transform)
    }

    fun setStatus(status: VoiceStatus) = update {
        it.copy(status = status, error = if (status == VoiceStatus.ERROR) it.error else null)
    }

    fun addMessage(role: String, text: String) = update {
        it.copy(messages = (it.messages + UiMessage(role, text)).takeLast(60))
    }

    fun setCrisis(card: CrisisCard?) = update { it.copy(crisis = card) }

    fun fail(message: String) = update {
        it.copy(status = VoiceStatus.ERROR, error = message)
    }

    fun resetConversation() = update {
        it.copy(messages = emptyList(), transcript = "", crisis = null, error = null)
    }
}
