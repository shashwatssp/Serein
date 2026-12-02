"""Environment check: Python, memory, disk, audio devices and models."""

from __future__ import annotations

import ctypes
import platform
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "harness"))

from serein_harness.config import REPO_ROOT, load_config  # noqa: E402
from serein_harness.models import load_manifest, missing_models  # noqa: E402


def total_ram_bytes() -> int:
    if sys.platform == "win32":

        class MemoryStatus(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        status = MemoryStatus()
        status.dwLength = ctypes.sizeof(MemoryStatus)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
        return int(status.ullTotalPhys)
    try:
        page_size = __import__("os").sysconf("SC_PAGE_SIZE")
        pages = __import__("os").sysconf("SC_PHYS_PAGES")
        return int(page_size * pages)
    except (AttributeError, ValueError, OSError):
        return 0


def main() -> int:
    from rich.console import Console
    from rich.table import Table

    console = Console()
    table = Table(title="Serein doctor")
    table.add_column("Check")
    table.add_column("Result")
    table.add_column("Notes")

    ok = True
    py_version = platform.python_version()
    py_ok = sys.version_info >= (3, 11)
    ok = ok and py_ok
    table.add_row("Python", py_version, "OK" if py_ok else "Python 3.11+ required")

    ram = total_ram_bytes()
    ram_gb = ram / (1024**3) if ram else 0
    table.add_row(
        "RAM",
        f"{ram_gb:.1f} GB" if ram else "unknown",
        "OK"
        if ram_gb == 0 or ram_gb >= 6
        else "6 GB recommended for the phone; desktop can be lower",
    )

    disk = shutil.disk_usage(REPO_ROOT)
    free_gb = disk.free / (1024**3)
    disk_ok = free_gb >= 3
    ok = ok and disk_ok
    table.add_row("Free disk", f"{free_gb:.1f} GB", "OK" if disk_ok else "need about 3 GB")

    try:
        import sounddevice as sd

        devices = sd.query_devices()
        table.add_row(
            "Audio devices", str(len(devices)), "OK" if len(devices) else "no devices found"
        )
    except Exception as exc:  # noqa: BLE001 - doctor must not crash
        table.add_row("Audio devices", "unavailable", str(exc))

    try:
        import sherpa_onnx  # noqa: F401

        table.add_row("sherpa-onnx", "installed", "OK")
    except Exception as exc:  # noqa: BLE001
        table.add_row("sherpa-onnx", "missing", str(exc))

    try:
        config = load_config()
        table.add_row("Config", str(config.root / "harness" / "serein.toml"), "OK")
    except Exception as exc:  # noqa: BLE001
        ok = False
        table.add_row("Config", "invalid", str(exc))

    entries = load_manifest()
    missing = missing_models(entries, REPO_ROOT)
    if missing:
        table.add_row(
            "Models",
            f"{len(entries) - len(missing)}/{len(entries)} present",
            "run `make models` for: " + ", ".join(entry.name for entry in missing),
        )
    else:
        table.add_row("Models", "all present and verified", "OK")

    console.print(table)
    if not ok:
        console.print("[red]Doctor found a blocking problem.[/red]")
        return 1
    console.print("[green]Doctor checks passed.[/green]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
