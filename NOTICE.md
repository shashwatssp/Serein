# Third-party notices

Serein's own source code is MIT licensed (see `LICENSE`). Model weights are
downloaded by the user at runtime and are **not** redistributed by this
repository. Each model and runtime keeps its own license.

Verified on 2026-12-02 against the official model pages, release assets and
package metadata.

## Models

| Component | Role | License | Source |
|---|---|---|---|
| EmoSApp QAT-LoRA (Llama-3.2-1B-Instruct fine-tune) | The only LLM | CC BY-NC-SA 4.0, plus the Llama 3.2 Community License | https://huggingface.co/SIR-Lab/EmoSApp |
| Moonshine tiny English (quantized, 2026-02-27) | Speech to text | MIT (English models) | https://github.com/moonshine-ai/moonshine |
| Silero VAD (`silero_vad.onnx`) | Voice activity detection | MIT | https://github.com/snakers4/silero-vad |
| Piper `en_US-amy-low` (int8) | Text to speech | Piper code MIT; voice model card points to the Mycroft mimic3-voices dataset license | https://github.com/rhasspy/piper |

### Non-commercial warning

The default EmoSApp model is released for **personal, non-commercial,
non-clinical research use only**. Its current Hugging Face README states
CC BY-NC-SA 4.0 (ShareAlike, non-commercial), and because it derives from
Llama 3.2, the Llama 3.2 Community License also applies. Do not ship
EmoSApp weights in a commercial product or redistribute them from this
repository. The `LlmEngine` abstraction exists so a permissively licensed
model can be substituted.

The model files are downloaded from the publishers' servers at the URLs in
`shared/models_manifest.json`. No model file is committed to git.

## Runtimes and libraries

| Component | License | Source |
|---|---|---|
| ExecuTorch 0.5.0 | BSD-3-Clause | https://github.com/pytorch/executorch |
| sherpa-onnx 1.13.8 | Apache-2.0 | https://github.com/k2-fsa/sherpa-onnx |
| ONNX Runtime | MIT | https://github.com/microsoft/onnxruntime |
| PyTorch / torchtune (export-time only) | BSD-3-Clause | https://github.com/pytorch/pytorch |
| AndroidX, Jetpack Compose, Room | Apache-2.0 | https://developer.android.com/jetpack |
| Kotlin and kotlinx.coroutines / serialization | Apache-2.0 | https://kotlinlang.org |
| SQLCipher for Android | BSD-style (Zetetic) | https://github.com/sqlcipher/sqlcipher-android |

## Content note

The system prompt and crisis messages were written for this project. They are
not clinical protocols. Have a qualified clinician review them before any
public release. Helpline numbers must be re-verified before every release; see
`docs/SAFETY.md`.
