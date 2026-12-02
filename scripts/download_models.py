"""Download and verify every model in shared/models_manifest.json."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "harness"))

from serein_harness.config import REPO_ROOT  # noqa: E402
from serein_harness.models import (  # noqa: E402
    ModelError,
    ensure_model,
    load_manifest,
    print_license_summary,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--only", action="append", help="download only this model name (repeatable)"
    )
    parser.add_argument(
        "--role", action="append", help="download only this role: llm, stt, tts, vad"
    )
    parser.add_argument("--force", action="store_true", help="redownload even if valid")
    parser.add_argument("--list", action="store_true", help="list manifest entries and exit")
    args = parser.parse_args()

    entries = load_manifest()
    if args.only:
        entries = [entry for entry in entries if entry.name in set(args.only)]
    if args.role:
        entries = [entry for entry in entries if entry.role in set(args.role)]
    if not entries:
        print("No matching manifest entries.", file=sys.stderr)
        return 2
    if args.list:
        for entry in entries:
            print(
                f"{entry.name:28} {entry.role:4} {entry.size_bytes / 1e6:8.1f} MB  {entry.license}"
            )
        return 0

    print_license_summary(entries)
    print()
    for entry in entries:
        print(f"Checking {entry.name} ({entry.size_bytes / 1e6:.1f} MB)...")
        try:
            path = ensure_model(entry, REPO_ROOT, force=args.force)
        except ModelError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1
        print(f"  ready: {path.relative_to(REPO_ROOT)}")
    print("\nAll requested models are present and verified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
