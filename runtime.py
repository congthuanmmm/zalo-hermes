"""Profile-local state and policy primitives for Zalo Personal."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import tempfile
import time
from contextlib import suppress
from pathlib import Path

from hermes_constants import get_hermes_home

MAX_TEXT_CHARS = 1800
HANDOFF_SECONDS = 24 * 60 * 60
HANDOFF_MARKER = "[[CHUYEN_NGUOI]]"
RESUME_PHRASES = {"trợ lý trả lời tiếp", "tro ly tra loi tiep"}
ESCALATION_TERMS = (
    "khiếu nại", "khieu nai", "hoàn tiền", "hoan tien", "thanh toán", "thanh toan",
    "chuyển khoản", "chuyen khoan", "người thật", "nguoi that", "tư vấn viên", "tu van vien",
    "mật khẩu", "mat khau", "otp", "thẻ", "the",
)


def plugin_home() -> Path:
    path = get_hermes_home() / "zalo_personal"
    path.mkdir(parents=True, exist_ok=True)
    return path


def credential_path() -> Path:
    return plugin_home() / "credentials.json"


def qr_path() -> Path:
    return plugin_home() / "login-qr.png"


def safe_id(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:12]


def needs_handoff(text: str) -> bool:
    normalized = " ".join((text or "").lower().split())
    return any(term in normalized for term in ESCALATION_TERMS)


def split_text(text: str, limit: int = MAX_TEXT_CHARS) -> list[str]:
    remaining = (text or "").strip()
    if not remaining:
        return ["Mình chưa nhận được nội dung. Anh/chị nhắn lại giúp mình nhé."]
    result: list[str] = []
    while len(remaining) > limit:
        cut = max(remaining.rfind("\n", 0, limit), remaining.rfind(" ", 0, limit))
        if cut < max(1, limit // 2):
            cut = limit
        result.append(remaining[:cut].strip())
        remaining = remaining[cut:].strip()
    if remaining:
        result.append(remaining)
    return result


def atomic_json_write(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix="zalo-personal-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        with suppress(OSError):
            os.chmod(path, 0o600)
    finally:
        with suppress(OSError):
            os.unlink(temporary)


class StateStore:
    """Persistent operational state. It never stores message text or cookies."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or plugin_home() / "state.sqlite3"
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS events (event_id TEXT PRIMARY KEY, created_at INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS peers (
                thread_id TEXT NOT NULL, thread_type TEXT NOT NULL, sender_id TEXT NOT NULL,
                display_name TEXT NOT NULL, last_seen INTEGER NOT NULL,
                PRIMARY KEY(thread_id, sender_id)
            );
            CREATE TABLE IF NOT EXISTS pauses (
                thread_id TEXT NOT NULL, sender_id TEXT NOT NULL, paused_until INTEGER NOT NULL,
                PRIMARY KEY(thread_id, sender_id)
            );
            CREATE TABLE IF NOT EXISTS bot_messages (message_id TEXT PRIMARY KEY, created_at INTEGER NOT NULL);
        """)
        self.conn.commit()

    def claim_event(self, event_id: str) -> bool:
        if not event_id:
            return True
        try:
            self.conn.execute("INSERT INTO events(event_id, created_at) VALUES (?, ?)", (event_id, int(time.time())))
            self.conn.execute("DELETE FROM events WHERE created_at < ?", (int(time.time()) - 7 * 86400,))
            self.conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False

    def record_peer(self, thread_id: str, thread_type: str, sender_id: str, display_name: str) -> None:
        self.conn.execute(
            "INSERT INTO peers(thread_id,thread_type,sender_id,display_name,last_seen) VALUES(?,?,?,?,?) "
            "ON CONFLICT(thread_id,sender_id) DO UPDATE SET display_name=excluded.display_name,last_seen=excluded.last_seen",
            (thread_id, thread_type, sender_id, display_name or "(không rõ)", int(time.time())),
        )
        self.conn.commit()

    def peers(self) -> list[tuple[str, str, str, str, int]]:
        return self.conn.execute(
            "SELECT thread_id,thread_type,sender_id,display_name,last_seen FROM peers ORDER BY last_seen DESC"
        ).fetchall()

    def pause(self, thread_id: str, sender_id: str, seconds: int = HANDOFF_SECONDS) -> None:
        self.conn.execute(
            "INSERT INTO pauses(thread_id,sender_id,paused_until) VALUES(?,?,?) "
            "ON CONFLICT(thread_id,sender_id) DO UPDATE SET paused_until=excluded.paused_until",
            (thread_id, sender_id, int(time.time()) + seconds),
        )
        self.conn.commit()

    def is_paused(self, thread_id: str, sender_id: str) -> bool:
        now = int(time.time())
        rows = self.conn.execute(
            "SELECT paused_until FROM pauses WHERE thread_id=? AND sender_id IN (?, '*')", (thread_id, sender_id)
        ).fetchall()
        self.conn.execute("DELETE FROM pauses WHERE paused_until <= ?", (now,))
        self.conn.commit()
        return any(int(row[0]) > now for row in rows)

    def resume(self, thread_id: str, sender_id: str) -> None:
        self.conn.execute("DELETE FROM pauses WHERE thread_id=? AND sender_id IN (?, '*')", (thread_id, sender_id))
        self.conn.commit()

    def record_bot_message(self, message_id: str) -> None:
        if message_id:
            self.conn.execute("INSERT OR REPLACE INTO bot_messages(message_id,created_at) VALUES(?,?)", (message_id, int(time.time())))
            self.conn.commit()

    def is_bot_message(self, message_id: str) -> bool:
        return bool(message_id and self.conn.execute("SELECT 1 FROM bot_messages WHERE message_id=?", (message_id,)).fetchone())

    def close(self) -> None:
        self.conn.close()
