"""ExecuTorch EmoSApp runner subprocess."""

from __future__ import annotations

import os
import subprocess
import threading
from collections.abc import Iterator
from pathlib import Path

from . import LlmEngine, Message

REPORT_MARKERS = (
    "\nModel Load time",
    "\nModel load time",
    "\nModel Load",
    "\nRSS after",
    "\nPrompt Tokens",
)


class LlmError(RuntimeError):
    pass


class ExecuTorchEngine(LlmEngine):
    """Runs the official ExecuTorch v0.5.0 llama runner once per reply.

    The runner is a one-shot CLI and reloads the `.pte` for every turn. That is
    slower than a persistent JNI process but keeps the desktop harness simple
    and identical in model behavior to Android.
    """

    def __init__(
        self,
        runner: str | Path,
        model: str | Path,
        tokenizer: str | Path,
        temperature: float = 0.7,
        max_new_tokens: int = 120,
        timeout_seconds: float = 600,
    ) -> None:
        self.runner = Path(runner)
        self.model = Path(model)
        self.tokenizer = Path(tokenizer)
        self.temperature = temperature
        self.max_new_tokens = max_new_tokens
        self.timeout_seconds = timeout_seconds
        self._lock = threading.Lock()
        self._process: subprocess.Popen[str] | None = None
        for path, label in (
            (self.runner, "ExecuTorch runner"),
            (self.model, "EmoSApp .pte"),
            (self.tokenizer, "tokenizer.bin"),
        ):
            if not path.is_file():
                raise FileNotFoundError(f"missing {label}: {path}")

    def _estimate_seq_len(self, prompt: str, max_new_tokens: int) -> int:
        words = len(prompt.split())
        return max(256, int(words * 1.6) + max_new_tokens + 32)

    def _clean(self, stdout: str, prompt: str) -> str:
        text = stdout.replace("\r\n", "\n")
        if text.startswith(prompt):
            text = text[len(prompt) :]
        else:
            marker = "<|start_header_id|>assistant<|end_header_id|>\n\n"
            if marker in text:
                text = text.split(marker, 1)[1]
        for marker in REPORT_MARKERS:
            index = text.find(marker)
            if index != -1:
                text = text[:index]
        text = text.strip()
        text = text.removesuffix("<|eot_id|>").strip()
        return text

    def generate(
        self,
        messages: list[Message],
        max_new_tokens: int | None = None,
        system_suffix: str = "",
    ) -> str:
        prompt = build_prompt_for(messages, system_suffix)
        budget = max_new_tokens or self.max_new_tokens
        command = [
            str(self.runner),
            f"--model_path={self.model}",
            f"--tokenizer_path={self.tokenizer}",
            f"--prompt={prompt}",
            f"--temperature={self.temperature}",
            f"--seq_len={self._estimate_seq_len(prompt, budget)}",
        ]
        environment = dict(os.environ)
        environment.setdefault("PYTHONIOENCODING", "utf-8")
        with self._lock:
            try:
                self._process = subprocess.Popen(
                    command,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    env=environment,
                )
            except OSError as exc:
                raise LlmError(f"could not start ExecuTorch runner: {exc}") from exc
            try:
                stdout, stderr = self._process.communicate(timeout=self.timeout_seconds)
            except subprocess.TimeoutExpired as exc:
                self._process.kill()
                stdout, stderr = self._process.communicate()
                raise LlmError("ExecuTorch runner timed out") from exc
            finally:
                returncode = self._process.returncode
                self._process = None
        if returncode != 0:
            tail = (stderr or "").strip()[-3000:]
            raise LlmError(f"ExecuTorch runner failed ({returncode}): {tail}")
        answer = self._clean(stdout or "", prompt)
        if not answer:
            raise LlmError(f"ExecuTorch runner produced no text. stderr: {(stderr or '')[-1500:]}")
        return answer

    def generate_stream(
        self,
        messages: list[Message],
        max_new_tokens: int | None = None,
        system_suffix: str = "",
    ) -> Iterator[str]:
        yield self.generate(messages, max_new_tokens, system_suffix)

    def close(self) -> None:
        with self._lock:
            if self._process is not None and self._process.poll() is None:
                self._process.kill()
            self._process = None


def build_prompt_for(messages: list[Message], system_suffix: str = "") -> str:
    from . import build_prompt

    system = _load_system_prompt()
    return build_prompt(system, messages, system_suffix)


def _load_system_prompt() -> str:
    from ..config import REPO_ROOT

    path = REPO_ROOT / "shared" / "system_prompt.txt"
    return path.read_text(encoding="utf-8").strip()
