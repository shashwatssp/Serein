from __future__ import annotations

from serein_harness.voice.sentence_splitter import SentenceSplitter, split_sentences


def test_does_not_split_abbreviations() -> None:
    text = "Dr. Smith met Mr. Rao at 3 p.m. They talked for a while."
    assert split_sentences(text) == [
        "Dr. Smith met Mr. Rao at 3 p.m.",
        "They talked for a while.",
    ]


def test_does_not_split_decimals() -> None:
    assert split_sentences("I slept 7.5 hours. I still feel tired.") == [
        "I slept 7.5 hours.",
        "I still feel tired.",
    ]


def test_streaming_splitter_yields_complete_sentences() -> None:
    splitter = SentenceSplitter()
    assert splitter.feed("That sounds hard") == []
    assert splitter.feed(". I am here") == ["That sounds hard."]
    assert splitter.feed(" with you.") == ["I am here with you."]
    assert splitter.flush() == ""


def test_streaming_flush_returns_tail() -> None:
    splitter = SentenceSplitter()
    assert splitter.feed("No full stop yet") == []
    assert splitter.flush() == "No full stop yet"
