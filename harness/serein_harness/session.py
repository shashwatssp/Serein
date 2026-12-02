"""In-memory and optional encrypted-at-rest session history."""

from __future__ import annotations

import json
import os
import sqlite3
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from .llm import Message, trim_messages


@dataclass
class Turn:
    role: str
    content: str
    created_at: str
    crisis_route: str = "none"


@dataclass
class Session:
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    started_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    region: str = "IN"
    turns: list[Turn] = field(default_factory=list)

    def add(self, role: str, content: str, crisis_route: str = "none") -> None:
        self.turns.append(
            Turn(
                role=role,
                content=content,
                created_at=datetime.now(UTC).isoformat(),
                crisis_route=crisis_route,
            )
        )

    def messages(self, max_context_tokens: int = 1500) -> list[Message]:
        messages = [Message(turn.role, turn.content) for turn in self.turns]
        return trim_messages(messages, max_context_tokens)


class SessionStore:
    """Sessions are off by default. Enable only with an explicit SQLCipher key."""

    def __init__(self, enabled: bool, log_dir: Path, key: str | None = None) -> None:
        self.enabled = enabled
        self.log_dir = log_dir
        self._connection: sqlite3.Connection | None = None
        if not enabled:
            return
        try:
            import sqlcipher3  # type: ignore[import-not-found]
        except ModuleNotFoundError as exc:
            raise RuntimeError(
                "SEREIN_SAVE_SESSIONS requires sqlcipher3-binary. "
                "Install it or leave session saving disabled."
            ) from exc
        database_key = key or os.environ.get("SEREIN_DB_KEY", "")
        if not database_key:
            raise RuntimeError("SEREIN_SAVE_SESSIONS requires SEREIN_DB_KEY")
        log_dir.mkdir(parents=True, exist_ok=True)
        path = log_dir / "sessions.db"
        self._connection = sqlcipher3.connect(str(path))
        safe_key = database_key.replace("'", "''")
        self._connection.execute(f"PRAGMA key = '{safe_key}'")
        self._connection.execute(
            "CREATE TABLE IF NOT EXISTS sessions ("
            "id TEXT PRIMARY KEY, started_at TEXT, ended_at TEXT, region TEXT)"
        )
        self._connection.execute(
            "CREATE TABLE IF NOT EXISTS turns ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, role TEXT, "
            "content TEXT, created_at TEXT, crisis_route TEXT)"
        )
        self._connection.commit()

    def save_turn(self, session: Session, turn: Turn) -> None:
        if not self.enabled or self._connection is None:
            return
        self._connection.execute(
            "INSERT INTO sessions(id, started_at, region) VALUES(?, ?, ?) "
            "ON CONFLICT(id) DO NOTHING",
            (session.id, session.started_at, session.region),
        )
        self._connection.execute(
            "INSERT INTO turns(session_id, role, content, created_at, crisis_route) "
            "VALUES(?, ?, ?, ?, ?)",
            (session.id, turn.role, turn.content, turn.created_at, turn.crisis_route),
        )
        self._connection.commit()

    def close(self) -> None:
        if self._connection is not None:
            self._connection.close()
            self._connection = None

    def export_json(self, session: Session, path: Path) -> None:
        payload = {
            "id": session.id,
            "started_at": session.started_at,
            "region": session.region,
            "turns": [turn.__dict__ for turn in session.turns],
        }
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
