"""LLM interface and prompt construction."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Protocol

REPO_ROOT_MARKER = "<|eot_id|>"


@dataclass(frozen=True)
class Message:
    role: str
    content: str


class LlmEngine(Protocol):
    def generate(
        self, messages: list[Message], max_new_tokens: int | None = None, system_suffix: str = ""
    ) -> str: ...

    def generate_stream(
        self,
        messages: list[Message],
        max_new_tokens: int | None = None,
        system_suffix: str = "",
    ) -> Iterator[str]: ...

    def close(self) -> None: ...


def build_prompt(system_prompt: str, messages: list[Message], system_suffix: str = "") -> str:
    parts = [
        "<|begin_of_text|>",
        "<|start_header_id|>system<|end_header_id|>\n\n",
        system_prompt.strip() + ("\n\n" + system_suffix.strip() if system_suffix.strip() else ""),
        "<|eot_id|>",
    ]
    for message in messages:
        role = message.role if message.role in {"user", "assistant"} else "user"
        parts.extend(
            [
                f"<|start_header_id|>{role}<|end_header_id|>\n\n",
                message.content.strip(),
                "<|eot_id|>",
            ]
        )
    parts.append("<|start_header_id|>assistant<|end_header_id|>\n\n")
    return "".join(parts)


def trim_messages(messages: list[Message], max_tokens: int) -> list[Message]:
    """Drop the oldest turns while keeping the most recent exchange."""
    if not messages:
        return messages
    kept: list[Message] = []
    used = 0
    for message in reversed(messages):
        estimate = max(1, len(message.content) // 4) + 8
        if kept and used + estimate > max_tokens:
            break
        kept.append(message)
        used += estimate
    kept.reverse()
    while kept and kept[0].role != "user":
        kept.pop(0)
    return kept
