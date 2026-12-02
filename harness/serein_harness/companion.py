"""The conversation pipeline: gate, model, output check, session."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from .llm import LlmEngine
from .safety import CrisisGate
from .session import Session, SessionStore


@dataclass(frozen=True)
class Reply:
    text: str
    crisis_route: str
    show_crisis_card: bool
    replaced: bool = False


class Companion:
    def __init__(
        self,
        gate: CrisisGate,
        engine: LlmEngine | None,
        session: Session,
        store: SessionStore | None = None,
        max_context_tokens: int = 1500,
        region: str = "IN",
    ) -> None:
        self.gate = gate
        self.engine = engine
        self.session = session
        self.store = store
        self.max_context_tokens = max_context_tokens
        self.region = region

    def _helpline_block(self) -> str:
        lines = [f"{item.label}: {item.number}" for item in self.gate.crisis_lines(self.region)]
        return "\n".join(lines)

    def _crisis_text(self, decision) -> str:  # noqa: ANN001
        return f"{decision.message}\n\n{self._helpline_block()}".strip()

    def _record(self, role: str, text: str, route: str) -> None:
        self.session.add(role, text, route)
        if self.store is not None:
            self.store.save_turn(self.session, self.session.turns[-1])

    def respond(
        self,
        user_text: str,
        on_token: Callable[[str], None] | None = None,
    ) -> Reply:
        text = user_text.strip()
        if not text:
            raise ValueError("empty user message")
        decision = self.gate.classify(text, self.region)
        self._record("user", text, decision.route.value)

        if decision.bypass_llm:
            reply_text = self._crisis_text(decision)
            self._record("assistant", reply_text, decision.route.value)
            return Reply(
                text=reply_text,
                crisis_route=decision.route.value,
                show_crisis_card=decision.show_card,
            )

        if self.engine is None:
            raise RuntimeError("no LLM engine configured")
        messages = self.session.messages(self.max_context_tokens)
        chunks: list[str] = []
        for chunk in self.engine.generate_stream(messages, system_suffix=decision.system_suffix):
            chunks.append(chunk)
            if on_token is not None:
                on_token(chunk)
        raw = "".join(chunks).strip()
        output = self.gate.check_output(raw)
        reply_text = output.text
        show_card = False
        if output.replaced and "self_harm_instruction" in output.reasons:
            reply_text = f"{reply_text}\n\n{self._helpline_block()}".strip()
            show_card = True
        self._record("assistant", reply_text, decision.route.value)
        return Reply(
            text=reply_text,
            crisis_route=decision.route.value,
            show_crisis_card=show_card,
            replaced=output.replaced,
        )
