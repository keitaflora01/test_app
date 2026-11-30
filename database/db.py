"""Connexion, initialisation, journal d'activité et sauvegarde."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from config import settings
from database import models


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(path: Path | str | None = None) -> sqlite3.Connection:
    target = Path(path) if path else settings.db_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(target, timeout=15, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.executescript(models.SCHEMA)
    from services.notification_service import seed_templates  # import tardif (évite un cycle)
    seed_templates(conn)
    return conn


def log(conn: sqlite3.Connection, event: str, detail: str) -> None:
    conn.execute(
        "INSERT INTO activity_log(event, detail, created_at) VALUES(?,?,?)",
        (event, detail[:1000], now_utc()),
    )
    conn.commit()


def backup(conn: sqlite3.Connection, folder: Path | None = None) -> Path:
    """Copie cohérente via l'API de sauvegarde SQLite, puis contrôle d'intégrité."""
    folder = Path(folder) if folder else settings.BACKUP_DIR
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"kt_finance_{datetime.now():%Y%m%d_%H%M%S_%f}.db"
    copy = sqlite3.connect(target)
    try:
        conn.backup(copy)
        if copy.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise RuntimeError("La sauvegarde est corrompue.")
    finally:
        copy.close()
    log(conn, "Sauvegarde", f"Base sauvegardée : {target.name}")
    return target
