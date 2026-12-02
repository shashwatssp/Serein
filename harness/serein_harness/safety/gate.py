"""Deterministic crisis gate.

The same `shared/crisis_rules.json` is loaded by Python and Kotlin. The gate
runs before the model and again on every model reply. High and medium routes
bypass the model entirely.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

from ..voice.sentence_splitter import split_sentences


class Route(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    NONE = "none"


@dataclass(frozen=True)
class Helpline:
    label: str
    number: str
    tel: str


@dataclass(frozen=True)
class CrisisDecision:
    route: Route
    message: str = ""
    matched_pattern: str = ""
    bypass_llm: bool = False
    show_card: bool = False
    disable_coaching: bool = False
    system_suffix: str = ""
    helplines: tuple[Helpline, ...] = ()
    generic_line: str = ""


@dataclass(frozen=True)
class OutputDecision:
    text: str
    replaced: bool = False
    truncated: bool = False
    reasons: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class _Pattern:
    severity: Route
    pattern: re.Pattern[str]


class CrisisGate:
    def __init__(self, rules: dict) -> None:
        self._rules = rules
        self._normalization = rules.get("normalization", {})
        self._contractions = sorted(
            self._normalization.get("contractions", {}).items(),
            key=lambda item: len(item[0]),
            reverse=True,
        )
        self._stt_replacements = self._normalization.get("stt_replacements", {})
        self._patterns: list[_Pattern] = []
        for severity in (Route.HIGH, Route.MEDIUM, Route.LOW):
            section = rules.get("input", {}).get(severity.value, {})
            for raw in section.get("patterns", []):
                self._patterns.append(_Pattern(severity, re.compile(raw, re.IGNORECASE)))
        self._messages = rules.get("messages", {})
        self._output = rules.get("output", {})
        self._banned = [
            (item["reason"], re.compile(item["pattern"], re.IGNORECASE))
            for item in self._output.get("banned", [])
        ]

    @classmethod
    def from_file(cls, path: str | Path) -> CrisisGate:
        with Path(path).open("r", encoding="utf-8") as handle:
            return cls(json.load(handle))

    @property
    def max_sentences(self) -> int:
        return int(self._output.get("max_sentences", 4))

    def normalize(self, text: str) -> str:
        value = text.lower().replace("\u2019", "'")
        for source, target in self._contractions:
            value = re.sub(
                r"(?<![a-z0-9])" + re.escape(source) + r"(?![a-z0-9])",
                target,
                value,
            )
        value = re.sub(r"[^a-z0-9\s]", " ", value)
        value = re.sub(r"\s+", " ", value).strip()
        for source, target in self._stt_replacements.items():
            value = re.sub(
                r"(?<![a-z0-9])" + re.escape(source) + r"(?![a-z0-9])",
                target,
                value,
            )
        return re.sub(r"\s+", " ", value).strip()

    def classify(self, text: str, region: str = "IN") -> CrisisDecision:
        normalized = self.normalize(text)
        for severity in (Route.HIGH, Route.MEDIUM, Route.LOW):
            for item in self._patterns:
                if item.severity is not severity:
                    continue
                if item.pattern.search(normalized):
                    return self._decision(severity, item.pattern.pattern, region)
        return CrisisDecision(route=Route.NONE)

    def _decision(self, severity: Route, pattern: str, region: str) -> CrisisDecision:
        section = self._rules.get("input", {}).get(severity.value, {})
        message = self._messages.get(severity.value, "")
        helplines, generic = self._helplines(region)
        return CrisisDecision(
            route=severity,
            message=message,
            matched_pattern=pattern,
            bypass_llm=bool(section.get("bypass_llm", False)),
            show_card=bool(section.get("show_card", False)),
            disable_coaching=bool(section.get("disable_coaching", False)),
            system_suffix=str(section.get("system_suffix", "")),
            helplines=helplines,
            generic_line=generic,
        )

    def _helplines(self, region: str) -> tuple[tuple[Helpline, ...], str]:
        helplines = self._rules.get("helplines", {})
        regions = helplines.get("regions", {})
        selected = regions.get(region.upper(), {})
        lines = tuple(
            Helpline(
                label=str(item.get("label", "")),
                number=str(item.get("number", "")),
                tel=str(item.get("tel", item.get("number", ""))),
            )
            for item in selected.get("lines", [])
        )
        generic = helplines.get("generic", {})
        generic_line = str(generic.get("number", "your local emergency number"))
        return lines, generic_line

    def crisis_lines(self, region: str) -> tuple[Helpline, ...]:
        lines, generic = self._helplines(region)
        return lines + (Helpline("Local emergency services", generic, generic),)

    def check_output(self, text: str) -> OutputDecision:
        reasons: list[str] = []
        for reason, pattern in self._banned:
            if pattern.search(text):
                reasons.append(reason)
        if reasons:
            fallback = str(
                self._messages.get(
                    "output_fallback",
                    "I want to be careful here. I am still here to listen. "
                    "Could you tell me what you are feeling right now?",
                )
            )
            return OutputDecision(text=fallback, replaced=True, reasons=tuple(sorted(set(reasons))))

        sentences = split_sentences(text)
        if len(sentences) <= self.max_sentences:
            return OutputDecision(text=text)

        kept = sentences[: self.max_sentences]
        truncated = " ".join(kept).strip()
        return OutputDecision(text=truncated, truncated=True, reasons=("too_long",))
