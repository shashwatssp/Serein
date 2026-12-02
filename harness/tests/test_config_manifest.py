from __future__ import annotations

from pathlib import Path

from serein_harness.config import load_config
from serein_harness.models import load_manifest


def test_default_config_uses_executorch_only() -> None:
    config = load_config()
    assert config.engine.name == "executorch"
    assert config.engine.executorch_model.name == "QAT-LoRA_fine_tuned_model.pte"
    assert config.engine.executorch_tokenizer.name == "tokenizer.bin"
    assert config.engine.n_ctx >= 1024
    assert config.safety.rules.is_file()


def test_manifest_has_exactly_one_llm_and_no_falcon() -> None:
    entries = load_manifest()
    llms = [entry for entry in entries if entry.role == "llm"]
    assert len(llms) == 1
    assert llms[0].primary is True
    assert "emosapp" in llms[0].name.lower()
    assert not any("falcon" in entry.name.lower() for entry in entries)
    assert not any("falcon" in entry.dest.lower() for entry in entries)


def test_every_manifest_destination_is_inside_the_repo() -> None:
    root = Path(__file__).resolve().parents[2]
    for entry in load_manifest():
        destination = (root / entry.dest).resolve()
        assert destination.is_relative_to(root.resolve())
