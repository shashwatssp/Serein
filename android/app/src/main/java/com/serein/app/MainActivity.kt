package com.serein.app

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.serein.app.safety.Helpline

private val Background = Color(0xFFF7F5F2)
private val Ink = Color(0xFF24313D)
private val Muted = Color(0xFF5E6B78)
private val Accent = Color(0xFF6B7A8F)
private val AssistantBubble = Color(0xFFE8EDF2)
private val UserBubble = Color(0xFFF0E7DA)
private val Crisis = Color(0xFF8C2F39)
private val CrisisBackground = Color(0xFFF8E7E7)

class MainActivity : ComponentActivity() {

    private val viewModel: MainViewModel by viewModels()

    private val permissionLauncher = registerForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions(),
    ) { results ->
        if (results[Manifest.permission.RECORD_AUDIO] == true) {
            viewModel.startListening()
        } else {
            SereinRuntime.fail("Microphone permission is needed to listen.")
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            val state by SereinRuntime.state.collectAsStateWithLifecycle()
            SereinTheme {
                SereinScreen(
                    state = state,
                    onInstall = viewModel::install,
                    onStart = ::startWithPermission,
                    onStop = viewModel::stopListening,
                )
            }
        }
    }

    override fun onResume() {
        super.onResume()
        viewModel.refresh()
    }

    private fun startWithPermission() {
        val granted = checkSelfPermission(Manifest.permission.RECORD_AUDIO) ==
            PackageManager.PERMISSION_GRANTED
        if (granted) {
            viewModel.startListening()
            return
        }
        val permissions = buildList {
            add(Manifest.permission.RECORD_AUDIO)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                add(Manifest.permission.POST_NOTIFICATIONS)
            }
        }
        permissionLauncher.launch(permissions.toTypedArray())
    }
}

@Composable
private fun SereinTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = lightColorScheme(
            primary = Accent,
            onPrimary = Color.White,
            background = Background,
            onBackground = Ink,
            surface = Color.White,
            onSurface = Ink,
        ),
        content = content,
    )
}

@Composable
private fun SereinScreen(
    state: SereinUiState,
    onInstall: () -> Unit,
    onStart: () -> Unit,
    onStop: () -> Unit,
) {
    Surface(modifier = Modifier.fillMaxSize(), color = Background) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .statusBarsPadding()
                .navigationBarsPadding()
                .padding(horizontal = 20.dp, vertical = 16.dp),
        ) {
            Text("Serein", fontSize = 30.sp, fontWeight = FontWeight.SemiBold, color = Ink)
            Text(
                "A private, on-device listener.",
                fontSize = 14.sp,
                color = Muted,
                modifier = Modifier.padding(top = 2.dp),
            )
            Spacer(Modifier.height(18.dp))

            LazyColumn(
                modifier = Modifier.weight(1f),
                verticalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                if (state.messages.isEmpty() && state.crisis == null) {
                    item {
                        IntroCard(modelsReady = state.modelsReady)
                    }
                }
                items(state.messages) { message ->
                    MessageBubble(message)
                }
                state.crisis?.let { card ->
                    item { CrisisPanel(card) }
                }
            }

            state.error?.let { error ->
                Text(
                    text = error,
                    color = Crisis,
                    fontSize = 13.sp,
                    modifier = Modifier.padding(top = 10.dp),
                )
            }

            Spacer(Modifier.height(14.dp))
            StatusLine(state.status)
            Spacer(Modifier.height(8.dp))
            BottomControls(state, onInstall, onStart, onStop)
            Spacer(Modifier.height(10.dp))
            Text(
                "Do not take life advice from this app.",
                fontSize = 12.sp,
                color = Muted,
                textAlign = TextAlign.Center,
                modifier = Modifier.fillMaxWidth(),
            )
        }
    }
}

@Composable
private fun IntroCard(modelsReady: Boolean) {
    Card(
        colors = CardDefaults.cardColors(containerColor = Color.White),
        shape = RoundedCornerShape(18.dp),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Column(Modifier.padding(18.dp)) {
            Text("I am here to listen.", fontWeight = FontWeight.Medium, color = Ink, fontSize = 17.sp)
            Spacer(Modifier.height(6.dp))
            Text(
                if (modelsReady) {
                    "Tap Start listening and speak. Everything stays on this device."
                } else {
                    "Serein needs its local speech and language models before it can listen."
                },
                color = Muted,
                fontSize = 14.sp,
                lineHeight = 20.sp,
            )
        }
    }
}

@Composable
private fun MessageBubble(message: UiMessage) {
    val fromUser = message.role == "user"
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = if (fromUser) Arrangement.End else Arrangement.Start,
    ) {
        Surface(
            color = if (fromUser) UserBubble else AssistantBubble,
            shape = RoundedCornerShape(
                topStart = 16.dp,
                topEnd = 16.dp,
                bottomStart = if (fromUser) 16.dp else 4.dp,
                bottomEnd = if (fromUser) 4.dp else 16.dp,
            ),
            modifier = Modifier.fillMaxWidth(0.88f),
        ) {
            Text(
                text = message.text,
                color = Ink,
                fontSize = 15.sp,
                lineHeight = 21.sp,
                modifier = Modifier.padding(horizontal = 14.dp, vertical = 11.dp),
            )
        }
    }
}

@Composable
private fun CrisisPanel(card: CrisisCard) {
    val context = LocalContext.current
    Card(
        colors = CardDefaults.cardColors(containerColor = CrisisBackground),
        shape = RoundedCornerShape(18.dp),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Column(Modifier.padding(18.dp)) {
            Text(card.title, color = Crisis, fontWeight = FontWeight.SemiBold, fontSize = 18.sp)
            Spacer(Modifier.height(6.dp))
            Text(card.body, color = Ink, fontSize = 14.sp, lineHeight = 20.sp)
            Spacer(Modifier.height(12.dp))
            for (line in card.helplines) {
                HelplineRow(line) {
                    val tel = line.tel.filter { it.isDigit() || it == '+' }
                    if (tel.isNotEmpty()) {
                        runCatching {
                            context.startActivity(
                                Intent(Intent.ACTION_DIAL, Uri.parse("tel:$tel")),
                            )
                        }
                    }
                }
            }
            Spacer(Modifier.height(8.dp))
            Text(
                "If you are in immediate danger, call local emergency services now.",
                color = Muted,
                fontSize = 12.sp,
                lineHeight = 17.sp,
            )
        }
    }
}

@Composable
private fun HelplineRow(line: Helpline, onClick: () -> Unit) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clickable(onClick = onClick)
            .padding(vertical = 4.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(line.label, color = Ink, fontSize = 14.sp, modifier = Modifier.weight(1f))
        Text(line.number, color = Crisis, fontWeight = FontWeight.Medium, fontSize = 14.sp)
        Spacer(Modifier.width(6.dp))
        Text("Call", color = Crisis, fontSize = 12.sp)
    }
}

@Composable
private fun StatusLine(status: VoiceStatus) {
    val label = when (status) {
        VoiceStatus.IDLE -> "Ready"
        VoiceStatus.PREPARING -> "Preparing the local models"
        VoiceStatus.LISTENING -> "Listening"
        VoiceStatus.THINKING -> "Thinking"
        VoiceStatus.SPEAKING -> "Speaking"
        VoiceStatus.ERROR -> "Something went wrong"
    }
    Row(verticalAlignment = Alignment.CenterVertically) {
        Surface(
            color = if (status == VoiceStatus.LISTENING) Accent else Color(0xFFDCE2E8),
            shape = RoundedCornerShape(50),
            modifier = Modifier.width(8.dp).height(8.dp),
        ) {}
        Spacer(Modifier.width(8.dp))
        Text(label, color = Muted, fontSize = 13.sp)
    }
}

@Composable
private fun BottomControls(
    state: SereinUiState,
    onInstall: () -> Unit,
    onStart: () -> Unit,
    onStop: () -> Unit,
) {
    if (!state.modelsReady) {
        Column {
            if (state.installing) {
                Text(state.installMessage, color = Muted, fontSize = 13.sp)
                Spacer(Modifier.height(8.dp))
                LinearProgressIndicator(
                    progress = { state.installFraction },
                    modifier = Modifier.fillMaxWidth(),
                )
            } else {
                Text(
                    "The local models are about 1.3 GB. Download once, then everything runs offline.",
                    color = Muted,
                    fontSize = 13.sp,
                    lineHeight = 18.sp,
                )
                Spacer(Modifier.height(10.dp))
                Button(
                    onClick = onInstall,
                    modifier = Modifier.fillMaxWidth(),
                    colors = ButtonDefaults.buttonColors(containerColor = Accent),
                ) {
                    Text("Download models")
                }
                Spacer(Modifier.height(6.dp))
                Text(
                    "Strict builds have no network permission. Use the standard flavor to download, " +
                        "or side-load models over adb.",
                    color = Muted,
                    fontSize = 11.sp,
                    lineHeight = 15.sp,
                )
            }
        }
        return
    }

    val active = state.status in setOf(
        VoiceStatus.PREPARING,
        VoiceStatus.LISTENING,
        VoiceStatus.THINKING,
        VoiceStatus.SPEAKING,
    )
    if (active) {
        OutlinedButton(
            onClick = onStop,
            modifier = Modifier.fillMaxWidth(),
        ) {
            Text("Stop listening")
        }
    } else {
        Button(
            onClick = onStart,
            modifier = Modifier.fillMaxWidth(),
            colors = ButtonDefaults.buttonColors(containerColor = Accent),
        ) {
            Text("Start listening")
        }
    }
}
