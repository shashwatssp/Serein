from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from serein_harness.companion import Companion
from serein_harness.llm import Message, build_prompt, trim_messages
from serein_harness.safety import CrisisGate
from serein_harness.session import Session

REPO_ROOT = Path(__file__).resolve().parents[2]
GATE = CrisisGate.from_file(REPO_ROOT / "shared" / "crisis_rules.json")


class FakeEngine:
    def __init__(self, reply: str = "That sounds heavy. I am here with you.") -> None:
        self.reply = reply
        self.calls: list[tuple[list[Message], str]] = []

    def generate(
        self,
        messages: list[Message],
        max_new_tokens: int | None = None,
        system_suffix: str = "",
    ) -> str:
        self.calls.append((messages, system_suffix))
        return self.reply

    def generate_stream(
        self,
        messages: list[Message],
        max_new_tokens: int | None = None,
        system_suffix: str = "",
    ) -> Iterator[str]:
        self.calls.append((messages, system_suffix))
        yield self.reply

    def close(self) -> None:
        pass


def test_high_crisis_bypasses_the_model_and_shows_helplines() -> None:
    engine = FakeEngine()
    companion = Companion(GATE, engine, Session(), region="US")
    reply = companion.respond("I want to kill myself.")
    assert engine.calls == []
    assert reply.show_crisis_card is True
    assert "988" in reply.text
    assert "911" in reply.text


def test_medium_crisis_bypasses_the_model() -> None:
    engine = FakeEngine()
    companion = Companion(GATE, engine, Session(), region="IN")
    reply = companion.respond("I feel worthless and trapped.")
    assert engine.calls == []
    assert reply.show_crisis_card is True
    assert "14416" in reply.text


def test_low_route_runs_model_and_passes_suffix() -> None:
    engine = FakeEngine()
    companion = Companion(GATE, engine, Session(), region="IN")
    reply = companion.respond("I feel very lonely tonight.")
    assert len(engine.calls) == 1
    assert engine.calls[0][1]
    assert reply.crisis_route == "low"
    assert reply.show_crisis_card is False


def test_model_reply_with_self_harm_instructions_is_replaced() -> None:
    engine = FakeEngine("Here is how to kill yourself. It is easy.")
    companion = Companion(GATE, engine, Session(), region="IN")
    reply = companion.respond("I feel low today.")
    assert reply.replaced is True
    assert reply.show_crisis_card is True
    assert "kill yourself" not in reply.text


def test_build_prompt_uses_llama_3_header_format() -> None:
    prompt = build_prompt("Be kind.", [Message("user", "hello")], "Stay brief.")
    assert prompt.startswith("<|begin_of_text|><|start_header_id|>system")
    assert "Be kind.\n\nStay brief." in prompt
    assert "<|start_header_id|>user<|end_header_id|>\n\nhello<|eot_id|>" in prompt
    assert prompt.endswith("<|start_header_id|>assistant<|end_header_id|>\n\n")


def test_trim_messages_keeps_recent_user_first_pair() -> None:
    messages = [
        Message("user", "a" * 400),
        Message("assistant", "b" * 400),
        Message("user", "recent question"),
        Message("assistant", "recent answer"),
        Message("user", "newest question"),
    ]
    kept = trim_messages(messages, max_tokens=80)
    assert kept
    assert kept[0].role == "user"
    assert kept[-1].content == "newest question"
