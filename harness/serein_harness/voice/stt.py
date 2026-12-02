"""Moonshine speech-to-text through sherpa-onnx."""

from __future__ import annotations

from pathlib import Path

import numpy as np


class SpeechToText:
    def __init__(self, model_dir: str | Path, num_threads: int = 2) -> None:
        import sherpa_onnx

        model_path = Path(model_dir)
        encoder = model_path / "encoder_model.ort"
        decoder = model_path / "decoder_model_merged.ort"
        tokens = model_path / "tokens.txt"
        for path in (encoder, decoder, tokens):
            if not path.is_file():
                raise FileNotFoundError(f"missing Moonshine file: {path}")
        self._recognizer = sherpa_onnx.OfflineRecognizer.from_moonshine_v2(
            encoder=str(encoder),
            decoder=str(decoder),
            tokens=str(tokens),
            num_threads=num_threads,
            decoding_method="greedy_search",
            debug=False,
            provider="cpu",
        )
        self._sample_rate = 16000

    @property
    def sample_rate(self) -> int:
        return self._sample_rate

    def transcribe(self, samples: np.ndarray, sample_rate: int = 16000) -> str:
        if sample_rate != self._sample_rate:
            raise ValueError(f"Moonshine expects {self._sample_rate} Hz audio")
        audio = np.asarray(samples, dtype=np.float32).reshape(-1)
        if audio.size == 0:
            return ""
        stream = self._recognizer.create_stream()
        stream.accept_waveform(sample_rate, audio)
        self._recognizer.decode_stream(stream)
        return str(stream.result.text).strip()
