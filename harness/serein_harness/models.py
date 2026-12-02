"""Model manifest, download, SHA-256 verification and extraction."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tarfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from .config import REPO_ROOT


class ModelError(RuntimeError):
    """Raised for a manifest, download or verification failure."""


@dataclass(frozen=True)
class ModelEntry:
    name: str
    role: str
    url: str
    size_bytes: int
    sha256: str
    dest: str
    license: str
    license_url: str
    non_commercial: bool
    primary: bool = False
    archive: str = ""
    files: tuple[str, ...] = ()

    @property
    def is_archive(self) -> bool:
        return bool(self.archive)


def load_manifest(path: str | Path | None = None) -> list[ModelEntry]:
    manifest_path = Path(path) if path else REPO_ROOT / "shared" / "models_manifest.json"
    with manifest_path.open("r", encoding="utf-8") as handle:
        raw = json.load(handle)
    entries: list[ModelEntry] = []
    for item in raw.get("models", []):
        try:
            entry = ModelEntry(
                name=str(item["name"]),
                role=str(item["role"]),
                url=str(item["url"]),
                size_bytes=int(item["size_bytes"]),
                sha256=str(item["sha256"]).lower(),
                dest=str(item["dest"]),
                license=str(item.get("license", "unknown")),
                license_url=str(item.get("license_url", "")),
                non_commercial=bool(item.get("non_commercial", False)),
                primary=bool(item.get("primary", False)),
                archive=str(item.get("archive", "")),
                files=tuple(str(name) for name in item.get("files", [])),
            )
        except KeyError as exc:
            raise ModelError(f"manifest entry missing field: {exc}") from exc
        if len(entry.sha256) != 64:
            raise ModelError(f"manifest entry {entry.name!r} has an invalid SHA-256")
        entries.append(entry)
    if not entries:
        raise ModelError("manifest contains no models")
    return entries


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_file(path: Path, expected_sha256: str, expected_size: int | None = None) -> bool:
    if not path.is_file():
        return False
    if expected_size is not None and path.stat().st_size != expected_size:
        return False
    return sha256_file(path) == expected_sha256.lower()


def _download_with_resume(url: str, target: Path, expected_size: int, label: str) -> None:
    from rich.progress import (
        BarColumn,
        DownloadColumn,
        Progress,
        TextColumn,
        TimeRemainingColumn,
        TransferSpeedColumn,
    )

    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    offset = part.stat().st_size if part.exists() else 0
    headers = {"User-Agent": "Serein/0.1 (+https://github.com/shashwatssp/Serein)"}
    if offset:
        headers["Range"] = f"bytes={offset}-"
    request = urllib.request.Request(url, headers=headers)
    try:
        response = urllib.request.urlopen(request, timeout=120)
    except urllib.error.URLError as exc:
        raise ModelError(f"could not download {label}: {exc}") from exc

    with response:
        if offset and response.status != 206:
            offset = 0
            part.unlink(missing_ok=True)
        mode = "ab" if offset else "wb"
        with Progress(
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            DownloadColumn(),
            TransferSpeedColumn(),
            TimeRemainingColumn(),
        ) as progress:
            task = progress.add_task(label, total=expected_size, completed=offset)
            with part.open(mode) as handle:
                while True:
                    chunk = response.read(1024 * 256)
                    if not chunk:
                        break
                    handle.write(chunk)
                    progress.update(task, advance=len(chunk))

    actual_size = part.stat().st_size
    if actual_size != expected_size:
        raise ModelError(
            f"{label}: expected {expected_size} bytes but downloaded {actual_size}; "
            "partial file kept for a later resume"
        )
    os.replace(part, target)


def _safe_extract(archive: Path, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    root = destination.resolve()
    with tarfile.open(archive, "r:bz2") as tar:
        for member in tar.getmembers():
            member_path = (destination / member.name).resolve()
            if root not in member_path.parents and member_path != root:
                raise ModelError(f"unsafe archive member: {member.name}")
        tar.extractall(destination)


def _archive_member_root(archive: Path) -> str:
    with tarfile.open(archive, "r:bz2") as tar:
        names = [member.name for member in tar.getmembers() if member.name]
    if not names:
        raise ModelError(f"archive {archive.name} is empty")
    return names[0].split("/")[0]


def ensure_model(entry: ModelEntry, root: Path, force: bool = False) -> Path:
    destination = root / entry.dest
    if entry.is_archive:
        archive_dir = root / "models" / "_archives"
        archive_path = archive_dir / Path(entry.url).name
        if force or not verify_file(archive_path, entry.sha256, entry.size_bytes):
            archive_path.unlink(missing_ok=True)
            _download_with_resume(entry.url, archive_path, entry.size_bytes, entry.name)
            if not verify_file(archive_path, entry.sha256, entry.size_bytes):
                archive_path.unlink(missing_ok=True)
                raise ModelError(f"{entry.name}: SHA-256 verification failed")
        missing = [name for name in entry.files if not (destination / name).exists()]
        if force or missing:
            if destination.exists():
                shutil.rmtree(destination)
            destination.mkdir(parents=True, exist_ok=True)
            _safe_extract(archive_path, destination)
            member_root = _archive_member_root(archive_path)
            extracted_root = destination / member_root
            if extracted_root.is_dir():
                for child in extracted_root.iterdir():
                    shutil.move(str(child), destination / child.name)
                extracted_root.rmdir()
        missing = [name for name in entry.files if not (destination / name).exists()]
        if missing:
            raise ModelError(f"{entry.name}: archive is missing {', '.join(missing)}")
        return destination

    if not force and verify_file(destination, entry.sha256, entry.size_bytes):
        return destination
    destination.unlink(missing_ok=True)
    _download_with_resume(entry.url, destination, entry.size_bytes, entry.name)
    if not verify_file(destination, entry.sha256, entry.size_bytes):
        destination.unlink(missing_ok=True)
        raise ModelError(f"{entry.name}: SHA-256 verification failed")
    return destination


def missing_models(entries: list[ModelEntry], root: Path) -> list[ModelEntry]:
    missing: list[ModelEntry] = []
    for entry in entries:
        destination = root / entry.dest
        if entry.is_archive:
            if any(not (destination / name).exists() for name in entry.files):
                missing.append(entry)
        elif not verify_file(destination, entry.sha256, entry.size_bytes):
            missing.append(entry)
    return missing


def print_license_summary(entries: list[ModelEntry]) -> None:
    from rich.console import Console

    console = Console()
    console.print("[bold]Model license summary[/bold]")
    for entry in entries:
        flag = " [red](non-commercial)[/red]" if entry.non_commercial else ""
        console.print(f"  {entry.name}: {entry.license}{flag}")
    if any(entry.non_commercial for entry in entries):
        console.print(
            "\n[yellow]EmoSApp is licensed for personal, non-commercial, non-clinical "
            "research use only. It also carries the Llama 3.2 Community License. "
            "Do not redistribute the weights.[/yellow]"
        )
