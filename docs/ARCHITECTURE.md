# Architecture

Serein is two clients over one shared safety and prompt contract.

```
microphone -> VAD -> Moonshine STT -> crisis gate -> EmoSApp (ExecuTorch)
                                              |-> crisis card (high/medium)
                                              v
speaker <- Piper TTS <- sentence splitter <- output gate <- model reply
```

## Shared files

| File | Purpose |
| --- | --- |
| `shared/system_prompt.txt` | Single system prompt for desktop and Android |
| `shared/crisis_rules.json` | Input/output patterns, routes, helplines |
| `shared/crisis_test_vectors.json` | 131 labelled vectors (40 high, 31 medium, 10 low, 50 none) |
| `shared/models_manifest.json` | URLs, byte sizes, SHA-256 values and destinations |

## Desktop harness (`harness/`)

- `config.py` loads `harness/serein.toml` and applies `SEREIN_*` environment variables.
- `models.py` downloads with resume support, verifies SHA-256 and safely extracts archives.
- `safety/gate.py` is the deterministic gate. High and medium bypass the model.
- `llm/executorch.py` runs the official ExecuTorch v0.5.0 `llama_main` binary. The
  official runner is one-shot, so each reply pays the model-load cost. Android uses
  a persistent `LlamaModule` instead.
- `voice/` contains Silero VAD, Moonshine STT, Piper TTS and audio I/O.
- `companion.py` owns the order: user gate -> model -> output gate -> session.
- `session.py` is in-memory by default. Persistence is opt-in and requires
  `sqlcipher3` plus `SEREIN_DB_KEY`.

## Android (`android/`)

- `standard` flavor: `INTERNET` only for first-run model download.
- `strict` flavor: no `INTERNET`; models are side-loaded with adb.
- `data/ModelInstaller.kt` downloads with resume support, verifies SHA-256 and
  extracts `.tar.bz2` archives without path traversal. `data/Models.kt` maps
  `shared/models_manifest.json` roles to app-private paths.
- `llm/ExecuTorchEngine.kt` keeps one ExecuTorch `LlamaModule` loaded with
  `QAT-LoRA_fine_tuned_model.pte` and `tokenizer.bin`.
- `voice/Speech.kt` wraps sherpa-onnx VAD, Moonshine and Piper; `voice/VoiceLoop.kt`
  owns barge-in, crisis routing and turn recording.
- `safety/CrisisGate.kt` loads `shared/crisis_rules.json` from the APK assets and
  applies the same input and output gates as the desktop harness.
- `data/SessionStore.kt` uses Room + SQLCipher with an Android Keystore-wrapped
  passphrase; history stays off until the user enables it.
- `service/ListeningService.kt` is a microphone foreground service with the
  required persistent notification.
- The APK ships `arm64-v8a` and `x86_64` native libraries. ExecuTorch 0.5.0 has
  no 32-bit Android build, so `armeabi-v7a` and `x86` are excluded.

## Privacy invariants

- No analytics, crash reporting, accounts or telemetry.
- No model weights, audio, transcripts or keys in git.
- `strict` has no network permission at all.
- The crisis gate is deterministic and local; it never depends on the model.
