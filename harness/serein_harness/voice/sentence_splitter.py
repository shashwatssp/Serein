"""Sentence splitting for streaming text-to-speech.

The splitter is deliberately conservative: it does not split on common
abbreviations or decimals, and it only emits text once a sentence-ending
punctuation mark is followed by whitespace or the end of the buffer.
"""

from __future__ import annotations

import re

ALWAYS_NONTERMINAL = {
    "mr",
    "mrs",
    "ms",
    "dr",
    "prof",
    "sr",
    "jr",
    "st",
    "vs",
}

SOMETIMES_NONTERMINAL = {
    "etc",
    "e.g",
    "i.e",
    "approx",
    "no",
    "fig",
    "dept",
    "est",
    "min",
    "max",
    "a.m",
    "p.m",
    "u.s",
    "u.k",
}

_SENTENCE_END = re.compile(r"[.!?]+(?=\s|$)")


def _word_before(text: str, dot_index: int) -> str:
    start = dot_index - 1
    while start >= 0 and (text[start].isalnum() or text[start] in ".&"):
        start -= 1
    return text[start + 1 : dot_index].lower()


def _is_nonterminal_abbreviation(text: str, dot_index: int, match_end: int) -> bool:
    word = _word_before(text, dot_index)
    if word in ALWAYS_NONTERMINAL:
        return True
    if not word:
        return False
    if word in SOMETIMES_NONTERMINAL:
        rest = text[match_end:].lstrip()
        return bool(rest) and rest[0].islower()
    if re.fullmatch(r"(?:[a-z]\.){2,}[a-z]?", word + "."):
        rest = text[match_end:].lstrip()
        return bool(rest) and rest[0].islower()
    return False


def _is_decimal(text: str, dot_index: int) -> bool:
    before = text[dot_index - 1] if dot_index > 0 else ""
    after = text[dot_index + 1] if dot_index + 1 < len(text) else ""
    return before.isdigit() and after.isdigit()


def split_sentences(text: str) -> list[str]:
    """Split text into sentences without breaking abbreviations or decimals."""
    text = text.strip()
    if not text:
        return []

    sentences: list[str] = []
    start = 0
    cursor = 0
    while True:
        match = _SENTENCE_END.search(text, cursor)
        if match is None:
            break
        dot_index = match.start()
        if match.group().startswith(".") and (
            _is_decimal(text, dot_index)
            or _is_nonterminal_abbreviation(text, dot_index, match.end())
        ):
            cursor = match.end()
            continue
        end = match.end()
        piece = text[start:end].strip()
        if piece:
            sentences.append(piece)
        start = end
        cursor = end
    tail = text[start:].strip()
    if tail:
        sentences.append(tail)
    return sentences


class SentenceSplitter:
    """Incremental splitter used while tokens stream from the model."""

    def __init__(self) -> None:
        self._buffer = ""

    def feed(self, token: str) -> list[str]:
        self._buffer += token
        completed: list[str] = []
        while True:
            cursor = 0
            terminal = None
            while True:
                match = _SENTENCE_END.search(self._buffer, cursor)
                if match is None:
                    break
                if match.group().startswith(".") and (
                    _is_decimal(self._buffer, match.start())
                    or _is_nonterminal_abbreviation(self._buffer, match.start(), match.end())
                ):
                    cursor = match.end()
                    continue
                terminal = match
                break
            if terminal is None:
                break
            end = terminal.end()
            piece = self._buffer[:end].strip()
            if piece:
                completed.append(piece)
            self._buffer = self._buffer[end:]
        return completed

    def flush(self) -> str:
        tail = self._buffer.strip()
        self._buffer = ""
        return tail
