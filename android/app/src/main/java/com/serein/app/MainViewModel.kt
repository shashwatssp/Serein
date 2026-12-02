package com.serein.app

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.serein.app.data.ModelInstaller
import com.serein.app.service.ListeningService
import kotlinx.coroutines.launch

class MainViewModel(application: Application) : AndroidViewModel(application) {

    private val installer = ModelInstaller(application)

    init {
        refresh()
    }

    fun refresh() {
        val ready = installer.installed()
        SereinRuntime.update { it.copy(modelsReady = ready) }
    }

    fun install() {
        if (SereinRuntime.state.value.installing) return
        viewModelScope.launch {
            SereinRuntime.update {
                it.copy(installing = true, error = null, installMessage = "Preparing", installFraction = 0f)
            }
            runCatching {
                installer.installAll { progress ->
                    SereinRuntime.update {
                        it.copy(
                            installMessage = "${progress.role}: ${progress.message}",
                            installFraction = progress.fraction,
                        )
                    }
                }
            }.onSuccess {
                SereinRuntime.update {
                    it.copy(
                        installing = false,
                        modelsReady = true,
                        installMessage = "Models ready",
                        installFraction = 1f,
                    )
                }
            }.onFailure { error ->
                SereinRuntime.update {
                    it.copy(
                        installing = false,
                        modelsReady = installer.installed(),
                        error = error.message ?: error.javaClass.simpleName,
                    )
                }
            }
        }
    }

    fun startListening() {
        ListeningService.start(getApplication())
    }

    fun stopListening() {
        ListeningService.stop(getApplication())
    }
}
