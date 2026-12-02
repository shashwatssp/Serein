"""Piper text-to-speech through sherpa-onnx."""

from __future__ import annotations

from pathlib import Path

import numpy as np


class TextToSpeech:
    def __init__(
        self,
        model_dir: str | Path,
        speaker_id: int = 0,
        speed: float = 1.0,
        num_threads: int = 2,
    ) -> None:
        import sherpa_onnx

        model_path = Path(model_dir)
        model = model_path / "en_US-amy-low.onnx"
        tokens = model_path / "tokens.txt"
        data_dir = model_path / "espeak-ng-data"
        for path in (model, tokens, data_dir):
            if not path.exists():
                raise FileNotFoundError(f"missing Piper file: {path}")

        config = sherpa_onnx.OfflineTtsConfig()
        config.model.vits.model = str(model)
        config.model.vits.tokens = str(tokens)
        config.model.vits.data_dir = str(data_dir)
        config.model.vits.noise_scale = 0.667
        config.model.vits.noise_scale_w = 0.8
        config.model.vits.length_scale = 1.0
        config.model.num_threads = num_threads
        config.model.provider = "cpu"
        config.max_num_sentences = 1
        self._tts = sherpa_onnx.OfflineTts(config)
        self._speaker_id = speaker_id
        self._speed = speed

    @property
    def sample_rate(self) -> int:
        return int(self._tts.sample_rate)

    def synthesize(self, text: str, speed: float | None = None) -> tuple[np.ndarray, int]:
        clean = " ".join(text.split())
        if not clean:
            return np.zeros(0, dtype=np.float32), self.sample_rate
        audio = self._tts.generate(
            clean,
            sid=self._speaker_id,
            speed=self._speed if speed is None else speed,
        )
        samples = np.asarray(audio.samples, dtype=np.float32).reshape(-1)
        return samples, int(audio.sample_rate)
