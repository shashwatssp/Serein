"""Configuration loading with environment overrides."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Python 3.10 fallback
    import tomli as tomllib  # type: ignore[no-redef]


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = REPO_ROOT / "harness" / "serein.toml"


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


def _env_bool(name: str, default: bool) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class EngineConfig:
    name: str
    executorch_model: Path
    executorch_tokenizer: Path
    executorch_runner: str
    n_ctx: int
    n_threads: int
    temperature: float
    top_p: float
    max_new_tokens: int


@dataclass(frozen=True)
class VoiceConfig:
    input_device: int
    output_device: int
    sample_rate: int
    vad_threshold: float
    vad_min_silence_ms: int
    vad_min_speech_ms: int
    vad_window_size: int
    max_utterance_seconds: int


@dataclass(frozen=True)
class SttConfig:
    model_dir: Path
    num_threads: int


@dataclass(frozen=True)
class TtsConfig:
    model_dir: Path
    speaker_id: int
    speed: float


@dataclass(frozen=True)
class SafetyConfig:
    rules: Path
    region: str


@dataclass(frozen=True)
class PrivacyConfig:
    save_sessions: bool
    log_dir: Path


@dataclass(frozen=True)
class SessionConfig:
    summary_turns: int
    max_context_tokens: int


@dataclass(frozen=True)
class Config:
    root: Path
    engine: EngineConfig
    voice: VoiceConfig
    stt: SttConfig
    tts: TtsConfig
    safety: SafetyConfig
    privacy: PrivacyConfig
    session: SessionConfig

    def resolve(self, value: str | Path) -> Path:
        path = Path(value)
        return path if path.is_absolute() else self.root / path


def load_config(path: str | Path | None = None) -> Config:
    root = REPO_ROOT
    config_path = Path(path) if path else DEFAULT_CONFIG_PATH
    if not config_path.is_absolute():
        config_path = root / config_path
    with config_path.open("rb") as handle:
        raw = tomllib.load(handle)

    engine = raw.get("engine", {})
    voice = raw.get("voice", {})
    stt = raw.get("stt", {})
    tts = raw.get("tts", {})
    safety = raw.get("safety", {})
    privacy = raw.get("privacy", {})
    session = raw.get("session", {})

    name = _env("SEREIN_ENGINE", str(engine.get("name", "executorch")))
    if name != "executorch":
        raise ValueError(f"Unsupported engine {name!r}; Serein ships only EmoSApp/ExecuTorch")

    save_sessions = _env_bool("SEREIN_SAVE_SESSIONS", bool(privacy.get("save_sessions", False)))

    return Config(
        root=root,
        engine=EngineConfig(
            name=name,
            executorch_model=root
            / _env("SEREIN_EXECUTORCH_MODEL", str(engine.get("executorch_model", ""))),
            executorch_tokenizer=root
            / _env("SEREIN_EXECUTORCH_TOKENIZER", str(engine.get("executorch_tokenizer", ""))),
            executorch_runner=_env(
                "SEREIN_EXECUTORCH_RUNNER", str(engine.get("executorch_runner", ""))
            ),
            n_ctx=int(engine.get("n_ctx", 2048)),
            n_threads=int(engine.get("n_threads", 4)),
            temperature=float(engine.get("temperature", 0.7)),
            top_p=float(engine.get("top_p", 0.9)),
            max_new_tokens=int(engine.get("max_new_tokens", 120)),
        ),
        voice=VoiceConfig(
            input_device=int(voice.get("input_device", -1)),
            output_device=int(voice.get("output_device", -1)),
            sample_rate=int(voice.get("sample_rate", 16000)),
            vad_threshold=float(voice.get("vad_threshold", 0.5)),
            vad_min_silence_ms=int(voice.get("vad_min_silence_ms", 700)),
            vad_min_speech_ms=int(voice.get("vad_min_speech_ms", 250)),
            vad_window_size=int(voice.get("vad_window_size", 512)),
            max_utterance_seconds=int(voice.get("max_utterance_seconds", 30)),
        ),
        stt=SttConfig(
            model_dir=root / str(stt.get("model_dir", "")),
            num_threads=int(stt.get("num_threads", 2)),
        ),
        tts=TtsConfig(
            model_dir=root / str(tts.get("model_dir", "")),
            speaker_id=int(tts.get("speaker_id", 0)),
            speed=float(tts.get("speed", 1.0)),
        ),
        safety=SafetyConfig(
            rules=root / str(safety.get("rules", "shared/crisis_rules.json")),
            region=_env("SEREIN_REGION", str(safety.get("region", "IN"))).upper(),
        ),
        privacy=PrivacyConfig(
            save_sessions=save_sessions,
            log_dir=root / str(privacy.get("log_dir", "logs")),
        ),
        session=SessionConfig(
            summary_turns=int(session.get("summary_turns", 6)),
            max_context_tokens=int(session.get("max_context_tokens", 1500)),
        ),
    )
