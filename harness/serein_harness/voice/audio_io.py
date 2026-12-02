"""Audio device enumeration, microphone capture and playback."""

from __future__ import annotations

import queue
import threading
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class AudioDevice:
    index: int
    name: str
    max_input_channels: int
    max_output_channels: int
    default_samplerate: float


def list_devices() -> list[AudioDevice]:
    import sounddevice as sd

    devices: list[AudioDevice] = []
    for index, raw in enumerate(sd.query_devices()):
        devices.append(
            AudioDevice(
                index=index,
                name=str(raw["name"]),
                max_input_channels=int(raw["max_input_channels"]),
                max_output_channels=int(raw["max_output_channels"]),
                default_samplerate=float(raw["default_samplerate"]),
            )
        )
    return devices


def format_devices() -> str:
    lines: list[str] = []
    for device in list_devices():
        kind = []
        if device.max_input_channels:
            kind.append(f"in={device.max_input_channels}")
        if device.max_output_channels:
            kind.append(f"out={device.max_output_channels}")
        lines.append(f"{device.index:3d}  {device.name}  ({', '.join(kind)})")
    return "\n".join(lines)


class Microphone:
    """A bounded queue of float32 mono chunks from the default microphone."""

    def __init__(
        self,
        sample_rate: int = 16000,
        block_size: int = 512,
        device: int = -1,
        max_chunks: int = 64,
    ) -> None:
        self.sample_rate = sample_rate
        self.block_size = block_size
        self.device = None if device < 0 else device
        self._queue: queue.Queue[np.ndarray] = queue.Queue(maxsize=max_chunks)
        self._stream = None

    def _callback(self, indata, frames, time_info, status) -> None:  # noqa: ANN001
        del frames, time_info
        if status:
            return
        chunk = np.asarray(indata[:, 0], dtype=np.float32).copy()
        try:
            self._queue.put_nowait(chunk)
        except queue.Full:
            try:
                self._queue.get_nowait()
                self._queue.put_nowait(chunk)
            except queue.Empty:
                pass

    def __enter__(self) -> Microphone:
        import sounddevice as sd

        self._stream = sd.InputStream(
            samplerate=self.sample_rate,
            channels=1,
            dtype="float32",
            blocksize=self.block_size,
            device=self.device,
            callback=self._callback,
        )
        self._stream.start()
        return self

    def __exit__(self, *exc_info) -> None:  # noqa: ANN002
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None

    def clear(self) -> None:
        while True:
            try:
                self._queue.get_nowait()
            except queue.Empty:
                return

    def read(self, timeout: float = 0.5) -> np.ndarray | None:
        try:
            return self._queue.get(timeout=timeout)
        except queue.Empty:
            return None


class Player:
    """Play mono float32 audio and allow an immediate stop for barge-in."""

    def __init__(self, device: int = -1) -> None:
        self.device = None if device < 0 else device
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._stopped = threading.Event()

    def play(self, samples: np.ndarray, sample_rate: int) -> None:
        with self._lock:
            self.stop()
            self._stopped.clear()
            audio = np.asarray(samples, dtype=np.float32)
            self._thread = threading.Thread(
                target=self._play_worker, args=(audio, sample_rate), daemon=True
            )
            self._thread.start()

    def _play_worker(self, samples: np.ndarray, sample_rate: int) -> None:
        import sounddevice as sd

        try:
            sd.play(samples, samplerate=sample_rate, device=self.device, blocking=True)
        except Exception:  # noqa: BLE001 - device may disappear
            pass

    @property
    def is_playing(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def wait(self, timeout: float | None = None) -> None:
        thread = self._thread
        if thread is not None:
            thread.join(timeout)

    def stop(self) -> None:
        import sounddevice as sd

        self._stopped.set()
        try:
            sd.stop()
        except Exception:  # noqa: BLE001
            pass
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=0.3)
        self._thread = None
