"""Silero voice activity detection and utterance capture."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import numpy as np

from .audio_io import Microphone


class VoiceActivityDetector:
    def __init__(
        self,
        model_path: str | Path,
        sample_rate: int = 16000,
        threshold: float = 0.5,
        min_silence_seconds: float = 0.7,
        min_speech_seconds: float = 0.25,
        window_size: int = 512,
        max_utterance_seconds: int = 30,
    ) -> None:
        import sherpa_onnx

        path = Path(model_path)
        if not path.is_file():
            raise FileNotFoundError(f"missing Silero VAD model: {path}")
        config = sherpa_onnx.VadModelConfig()
        config.silero_vad.model = str(path)
        config.silero_vad.threshold = threshold
        config.silero_vad.min_silence_duration = min_silence_seconds
        config.silero_vad.min_speech_duration = min_speech_seconds
        config.silero_vad.window_size = window_size
        config.sample_rate = sample_rate
        self._vad = sherpa_onnx.VoiceActivityDetector(config, buffer_size_in_seconds=30)
        self.sample_rate = sample_rate
        self.window_size = window_size
        self.max_samples = sample_rate * max_utterance_seconds

    def accept(self, samples: np.ndarray) -> list[np.ndarray]:
        self._vad.accept_waveform(np.asarray(samples, dtype=np.float32).reshape(-1))
        completed: list[np.ndarray] = []
        while not self._vad.empty():
            segment = self._vad.front
            audio = np.asarray(segment.samples, dtype=np.float32).reshape(-1)
            self._vad.pop()
            if audio.size:
                completed.append(audio[: self.max_samples])
        return completed

    def flush(self) -> list[np.ndarray]:
        self._vad.flush()
        completed: list[np.ndarray] = []
        while not self._vad.empty():
            segment = self._vad.front
            audio = np.asarray(segment.samples, dtype=np.float32).reshape(-1)
            self._vad.pop()
            if audio.size:
                completed.append(audio[: self.max_samples])
        return completed

    def reset(self) -> None:
        self._vad.reset()


def capture_utterances(
    vad: VoiceActivityDetector,
    microphone: Microphone,
    on_chunk=None,  # noqa: ANN001
) -> Iterator[np.ndarray]:
    """Yield complete utterances while the microphone stream is open."""
    microphone.__enter__()
    try:
        while True:
            chunk = microphone.read()
            if chunk is None:
                for utterance in vad.flush():
                    yield utterance
                continue
            if on_chunk is not None:
                on_chunk(chunk)
            for utterance in vad.accept(chunk):
                yield utterance
    finally:
        microphone.__exit__(None, None, None)
