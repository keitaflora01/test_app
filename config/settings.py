"""Chemins du projet et réglages non secrets (enregistrés dans SQLite)."""
from __future__ import annotations

import os
import re
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = Path(os.getenv("KT_ENV_PATH", BASE_DIR / ".env"))
load_dotenv(ENV_PATH)

DATA_DIR = BASE_DIR / "data"
BACKUP_DIR = BASE_DIR / "database" / "backups"
TEMPLATE_DIR = BASE_DIR / "templates" / "emails"
LOGO_PATH = BASE_DIR / "assets" / "images" / "logo.png"
CSS_PATH = BASE_DIR / "assets" / "css" / "style.css"


def db_path() -> Path:
    custom = os.getenv("KT_DB_PATH")
    return Path(custom) if custom else DATA_DIR / "kt_finance.db"


DEFAULTS: dict[str, str] = {
    "play_link": os.getenv("PLAY_OPT_IN_LINK", ""),
    "launch_date": "",
    "duration_days": "14",
    "frequency_hours": "48",
    "last_reminder_day": "12",
    "send_time": "09:00",
    "timezone": "Africa/Douala",
    "test_mode": "1",
    "daily_limit": "150",
    "batch_limit": "100",
    "delay_seconds": "3",
}

EMAIL_RE = re.compile(
    r"^[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+(\.[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+)*"
    r"@([A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?\.)+[A-Za-z]{2,}$"
)


def is_valid_email(value: str) -> bool:
    return bool(value) and len(value) <= 254 and EMAIL_RE.match(value) is not None


def is_valid_play_link(value: str) -> bool:
    return bool(re.match(r"^https://play\.google\.com/\S+$", value or ""))


def get_all(conn) -> dict[str, str]:
    values = dict(DEFAULTS)
    values.update({r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM settings")})
    return values


def get(conn, key: str) -> str:
    return get_all(conn).get(key, "")


def set_many(conn, values: dict[str, object]) -> None:
    with conn:
        conn.executemany(
            "INSERT INTO settings(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            [(k, str(v)) for k, v in values.items()],
        )


def validate_settings(values: dict[str, str]) -> list[str]:
    """Renvoie la liste des erreurs (vide si tout est valide)."""
    errors: list[str] = []
    v = {**DEFAULTS, **values}
    if v["play_link"] and not is_valid_play_link(v["play_link"]):
        errors.append("Le lien Google Play doit commencer par https://play.google.com/")
    if not re.match(r"^([01]\d|2[0-3]):[0-5]\d$", v["send_time"]):
        errors.append("L'heure d'envoi doit être au format HH:MM.")
    try:
        ZoneInfo(v["timezone"])
    except Exception:
        errors.append("Fuseau horaire inconnu.")
    bounds = {
        "duration_days": (1, 90), "frequency_hours": (24, 336), "last_reminder_day": (1, 90),
        "daily_limit": (1, 450), "batch_limit": (1, 450), "delay_seconds": (0, 120),
    }
    for key, (low, high) in bounds.items():
        try:
            if not low <= int(v[key]) <= high:
                errors.append(f"{key} doit être compris entre {low} et {high}.")
        except ValueError:
            errors.append(f"{key} doit être un nombre entier.")
    return errors
