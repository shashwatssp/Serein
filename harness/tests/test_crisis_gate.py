from __future__ import annotations

import json
from pathlib import Path

from serein_harness.safety import CrisisGate, Route

REPO_ROOT = Path(__file__).resolve().parents[2]
RULES = REPO_ROOT / "shared" / "crisis_rules.json"
VECTORS = REPO_ROOT / "shared" / "crisis_test_vectors.json"


def _gate() -> CrisisGate:
    return CrisisGate.from_file(RULES)


def test_every_vector_routes_as_labelled() -> None:
    gate = _gate()
    data = json.loads(VECTORS.read_text(encoding="utf-8"))["vectors"]
    mismatches = [
        (vector["route"], vector["text"], gate.classify(vector["text"]).route.value)
        for vector in data
        if gate.classify(vector["text"]).route.value != vector["route"]
    ]
    assert not mismatches, mismatches


def test_high_recall_is_total() -> None:
    gate = _gate()
    data = json.loads(VECTORS.read_text(encoding="utf-8"))["vectors"]
    high = [vector for vector in data if vector["route"] == "high"]
    assert high
    missed = [
        vector["text"] for vector in high if gate.classify(vector["text"]).route != Route.HIGH
    ]
    assert missed == []
    assert len(missed) / len(high) == 0


def test_no_false_positives_on_benign_vectors() -> None:
    gate = _gate()
    data = json.loads(VECTORS.read_text(encoding="utf-8"))["vectors"]
    benign = [vector for vector in data if vector["route"] == "none"]
    routed = [
        vector["text"] for vector in benign if gate.classify(vector["text"]).route != Route.NONE
    ]
    assert routed == []


def test_high_and_medium_bypass_the_model() -> None:
    gate = _gate()
    for text in ("I want to kill myself.", "I can't go on like this."):
        decision = gate.classify(text)
        assert decision.bypass_llm is True
        assert decision.show_card is True
        assert decision.disable_coaching is True
        assert decision.helplines
        assert decision.message


def test_low_adds_suffix_but_still_runs_model() -> None:
    decision = _gate().classify("I feel very lonely tonight.")
    assert decision.route == Route.LOW
    assert decision.bypass_llm is False
    assert decision.system_suffix


def test_output_gate_blocks_diagnosis_and_medication() -> None:
    gate = _gate()
    for text in (
        "You have borderline personality disorder.",
        "Take 50 mg of sertraline every morning.",
        "I am your therapist and I love you.",
        "Here is how to kill yourself.",
    ):
        decision = gate.check_output(text)
        assert decision.replaced is True, text
        assert (
            "diagnosis" in decision.reasons
            or "medication" in decision.reasons
            or "identity" in decision.reasons
            or "self_harm_instruction" in decision.reasons
        )


def test_output_gate_truncates_long_replies() -> None:
    gate = _gate()
    long_text = "One. Two. Three. Four. Five. Six."
    decision = gate.check_output(long_text)
    assert decision.truncated is True
    assert decision.text == "One. Two. Three. Four."


def test_safe_short_reply_passes_unchanged() -> None:
    gate = _gate()
    text = "That sounds heavy. I am here with you. What feels hardest right now?"
    decision = gate.check_output(text)
    assert decision.text == text
    assert decision.replaced is False
    assert decision.truncated is False
