"""Quick latency benchmarks for the local speech pipeline."""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

from .config import Config
from .llm import Message
from .llm.executorch import ExecuTorchEngine
from .voice.stt import SpeechToText
from .voice.tts import TextToSpeech


@dataclass(frozen=True)
class BenchRow:
    name: str
    seconds: float
    detail: str


def bench_speech(config: Config) -> list[BenchRow]:
    rows: list[BenchRow] = []
    try:
        tts = TextToSpeech(
            config.tts.model_dir,
            speaker_id=config.tts.speaker_id,
            speed=config.tts.speed,
        )
        stt = SpeechToText(config.stt.model_dir, num_threads=config.stt.num_threads)
    except FileNotFoundError as exc:
        return [BenchRow("Speech models", 0.0, f"missing: {exc}")]
    text = "I feel anxious about tomorrow, but I am trying to stay present."
    started = time.perf_counter()
    audio, sample_rate = tts.synthesize(text)
    tts_seconds = time.perf_counter() - started
    audio_seconds = len(audio) / sample_rate
    rows.append(
        BenchRow(
            "TTS (Piper)",
            tts_seconds,
            f"{audio_seconds:.2f}s audio, RTF {tts_seconds / audio_seconds:.3f}",
        )
    )
    started = time.perf_counter()
    transcript = stt.transcribe(audio, sample_rate)
    stt_seconds = time.perf_counter() - started
    rows.append(
        BenchRow(
            "STT (Moonshine)",
            stt_seconds,
            f"RTF {stt_seconds / audio_seconds:.3f}, heard: {transcript[:60]!r}",
        )
    )
    return rows


def bench_llm(config: Config) -> list[BenchRow]:
    if not config.engine.executorch_runner:
        return [BenchRow("LLM (EmoSApp)", 0.0, "no executorch_runner configured")]
    runner = Path(config.engine.executorch_runner)
    if not runner.is_file():
        return [BenchRow("LLM (EmoSApp)", 0.0, f"runner not found: {runner}")]
    try:
        engine = ExecuTorchEngine(
            runner,
            config.engine.executorch_model,
            config.engine.executorch_tokenizer,
            temperature=config.engine.temperature,
            max_new_tokens=config.engine.max_new_tokens,
        )
    except FileNotFoundError as exc:
        return [BenchRow("LLM (EmoSApp)", 0.0, str(exc))]
    messages = [Message("user", "I feel anxious about tomorrow.")]
    started = time.perf_counter()
    answer = engine.generate(messages)
    seconds = time.perf_counter() - started
    engine.close()
    return [
        BenchRow("LLM (EmoSApp)", seconds, f"{len(answer.split())} words (includes model load)")
    ]


def run_bench(config: Config, include_llm: bool = True) -> list[BenchRow]:
    rows = bench_speech(config)
    if include_llm:
        rows.extend(bench_llm(config))
    return rows
