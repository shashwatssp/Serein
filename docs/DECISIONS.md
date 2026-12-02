# Decisions

Every non-obvious choice, API correction and known limitation is recorded here.
Dates are UTC.

## 2026-12-02 - Repository bootstrap

- The GitHub repository `shashwatssp/Serein` was empty. `main` is the only
  branch.
- The repository's own code is MIT. Models are never committed; they are
  fetched from `shared/models_manifest.json`.
- Android uses manual dependency injection instead of Hilt. The prompt allows
  this and it removes an annotation processor from the build.

## 2026-12-02 - Single-model decision (owner override)

- The product owner asked for exactly one model: EmoSApp. The Falcon3
  GGUF fallback was removed from the manifest, the harness dependency list and
  the Android engine plan. This keeps the app and download size to one model
  plus the small speech models.
- The `LlmEngine` interface remains, so a different `.pte` can replace EmoSApp
  without UI or pipeline changes.
- The product owner also asked Serein to speak as a therapist rather than
  disclaim that it is not one. The system prompt and onboarding now describe
  Serein as a therapist and emotional-support/confidence coach. The README
  carries the caution **"Do not take life advice from this app."** The
  deterministic crisis layer is unchanged and remains the primary safeguard.

## 2026-12-02 - Model identifiers corrected

Checked against the live Hugging Face API and LFS metadata:

- The EmoSApp **Hugging Face** model repository is `SIR-Lab/EmoSApp`. The
  GitHub repository `SIR-Lab/EmoSApp` returns HTTP 404, so no GitHub source
  tree was available.
- The prompt's filename `QAT-LoRA_fine-tuned.pte` is wrong. The actual file is
  `QAT-LoRA_fine_tuned_model.pte`. The full fine-tuned file is
  `Full_fine_tuned_model.pte`.
- Real sizes and SHA-256 values (from Hugging Face LFS metadata):

  | File | Bytes | SHA-256 |
  |---|---:|---|
  | `QAT-LoRA_fine_tuned_model.pte` | 1,036,858,016 | `7463297f0b7d8030614e67eb9c77b4c72512964baa48f0964ce0091025882681` |
  | `tokenizer.bin` | 2,183,982 | `82e9d31979e92ab929cd544440f129d9ecd797b69e327f80f17e1c50d5551b55` |
  | `Full_fine_tuned_model.pte` (optional) | 2,472,407,300 | `a39fd5fcbc1e8c30cadee08aa19451861f1e0d1bba3da414cc7780b61f9bee7d` |

- Falcon3 Q4_K_M is `Falcon3-1B-MentalHealth.Q4_K_M.gguf`,
  1,057,045,408 bytes, SHA-256
  `82b2270a3b4cf9be5ac0e134c3f6d007ebd1571df2a51358e9a6bbb65c40591a`.
- The EmoSApp README was checked on 2026-12-02 and still says
  **CC BY-NC-SA 4.0** and non-commercial research use. It also states that
  ExecuTorch **v0.5.0** and torchtune v0.6.0 were used.

## 2026-12-02 - ExecuTorch runtime

- Maven Central has `org.pytorch:executorch-android:0.5.0`. Its AAR exposes
  `org.pytorch.executorch.LlamaModule`, `LlamaCallback`, `Module`, `EValue`
  and `Tensor`.
- `LlamaModule` constructor: `(modelPath, tokenizerPath, temperature)`.
  Streaming generation:
  `generate(prompt, seqLen, callback)`; `stop()` cancels. The Android engine
  uses this class directly. The generic `Module` API would require manually
  managing the KV cache and is not appropriate for the EmoSApp artifact.
- Desktop ExecuTorch: the matching official `llama_main` runner from tag
  `v0.5.0` accepts `--model_path`, `--tokenizer_path`, `--prompt`,
  `--temperature` and `--seq_len`. Serein's Python `ExecuTorchEngine` invokes
  that runner when `SEREIN_EXECUTORCH_RUNNER` points at it. Building the
  runner is documented in `harness/README.md`. It was not built on the Windows
  development machine used for this commit; the harness therefore defaults to
  the llama.cpp/Falcon3 engine and the ExecuTorch path is explicitly marked
  experimental.

## 2026-12-02 - Chat template

- The EmoSApp README and the arXiv paper (2507.10580) do not publish a chat
  template. The model is a Llama-3.2-1B-Instruct fine-tune packaged with the
  ExecuTorch `tokenizer.bin`, so Serein uses the standard Llama 3.2 Instruct
  template with `system`, `user`, `assistant` header tokens. This is the
  template used by both engines. If the EmoSApp authors publish a different
  template, change it in `shared/system_prompt.txt` and
  `harness/serein_harness/llm/base.py` / the Kotlin `ChatTemplate` only.

## 2026-12-02 - Speech runtime and Piper

- `sherpa-onnx` latest (2.0.3) removed espeak-ng support from its VITS/Piper
  TTS path (`data_dir` is deprecated and ignored). That breaks the required
  Piper text-to-speech flow. Serein pins **sherpa-onnx 1.13.8**, the latest
  1.x release, where Piper `data_dir` still works. Verified locally: Piper
  synthesis produced 3.31 s of audio at 16 kHz.
- Moonshine v2 packages (2026-02-27) contain `encoder_model.ort` and
  `decoder_model_merged.ort`; they do not contain a preprocessor or separate
  cached/uncached decoders. The Python binding exposes
  `OfflineRecognizer.from_moonshine_v2(encoder, decoder, tokens, ...)`, and the
  Kotlin config uses `OfflineMoonshineModelConfig(mergedDecoder = ...)`.
  Verified locally: the tiny English model transcribed the bundled sample
  correctly.
- Android AAR version is `sherpa-onnx-1.13.8.aar` from the official GitHub
  release, with `arm64-v8a` JNI libraries.

## 2026-12-02 - Safety design

- The crisis gate is deterministic and runs on the input before the LLM and on
  the output before display or speech. High and medium routes bypass the LLM
  entirely.
- Regexes intentionally bias toward false positives. The measured rates are in
  `docs/SAFETY.md`.
- Helplines are data, not code, and carry a `last_verified` date. They must be
  re-verified before any release.

## 2026-12-02 - Android versions verified

The first Android build now compiles, packages and passes unit tests:

- Android Gradle Plugin 9.5.3, Gradle 9.9.3, Kotlin 2.3.21, KSP 2.3.14.
- compileSdk/targetSdk 36, minSdk 28, Java/Kotlin target 17.
- Compose BOM pinned to `2025.09.01` (Compose 1.9.2, Material3 1.4.0).
  BOM `2026.11.01` pulls `material3-ripple-android:1.5.0`, which requires
  compileSdk 37; AGP 9.5.3 only supports API 36.1.
- `androidx.core:core` and `core-ktx` are forced to 1.17.0 because newer
  AndroidX releases also require compileSdk 37. Both AARs were checked to have
  `minCompileSdk=36`.
- Room 2.8.4 with SQLCipher for Android 4.21.0.
- The APK ships `arm64-v8a` and `x86_64`. ExecuTorch 0.5.0 only publishes those
  ABIs, so 32-bit devices would install but fail to load the model.
- `:app:assembleStandardDebug`, `:app:assembleStrictDebug`,
  `:app:testStandardDebugUnitTest` and `:app:testStrictDebugUnitTest` all pass.
  The standard APK has `INTERNET`; the strict APK does not. `lintStandardDebug`
  completes with warnings only.
- Known packaging risk: ExecuTorch 0.5.0's `libexecutorch.so` is not 16 KB page
  aligned. It is pinned because it matches the exported EmoSApp `.pte`; do not
  upgrade the runtime without re-exporting and re-testing the model.
- `Build.VERSION_CODES.R` gates the microphone foreground-service type because
  `FOREGROUND_SERVICE_TYPE_MICROPHONE` was added in API 30.
- Windows path workaround: if the project path contains spaces, Gradle's test
  worker can hit `Could not find or load main class S` because the long
  `java.library.path` pushes it to a Java `@argfile`. Running Gradle with a short
  `PATH` avoids the argfile. No project files need to move.
- No Hilt, no analytics, no crash reporting, no remote config.
