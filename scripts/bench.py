"""Measure local STT/TTS latency and, when configured, LLM latency."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "harness"))

from serein_harness.bench import run_bench  # noqa: E402
from serein_harness.config import load_config  # noqa: E402


def main() -> int:
    from rich.console import Console
    from rich.table import Table

    console = Console()
    config = load_config()
    table = Table(title="Serein benchmark")
    table.add_column("Stage")
    table.add_column("Seconds", justify="right")
    table.add_column("Detail")
    for row in run_bench(config):
        table.add_row(row.name, f"{row.seconds:.2f}", row.detail)
    console.print(table)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
