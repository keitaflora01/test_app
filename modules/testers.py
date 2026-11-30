"""Gestion (CRUD) des testeurs."""
from __future__ import annotations

import sqlite3
from datetime import date

from config.settings import is_valid_email
from database import db
from database.models import STATUSES

EDITABLE = {
    "name", "email", "status", "paused", "reminders_enabled", "stop_requested",
    "play_opt_in_date", "install_confirmed_date", "install_source", "notes",
}
FLAG_LABELS = {"paused": "pause", "reminders_enabled": "relances actives", "stop_requested": "arrêt demandé"}


class ValidationError(ValueError):
    pass


def clean_name(name: str) -> str:
    name = " ".join((name or "").split())
    if len(name) > 100:
        raise ValidationError("Le nom est trop long (100 caractères maximum).")
    return name


def clean_email(email: str) -> str:
    email = (email or "").strip().lower()
    if not is_valid_email(email):
        raise ValidationError(f"Adresse e-mail invalide : {email or '(vide)'}")
    return email


def add(conn, name: str, email: str, status: str = "Invité", *, log: bool = True) -> int:
    name, email = clean_name(name), clean_email(email)
    if status not in STATUSES:
        raise ValidationError("Statut inconnu.")
    stamp = db.now_utc()
    try:
        with conn:
            cur = conn.execute(
                "INSERT INTO testers(name,email,status,created_at,updated_at) VALUES(?,?,?,?,?)",
                (name, email, status, stamp, stamp),
            )
    except sqlite3.IntegrityError:
        raise ValidationError(f"Ce testeur existe déjà : {email}") from None
    if log:
        db.log(conn, "Testeur ajouté", email)
    return cur.lastrowid


def get(conn, tester_id: int):
    return conn.execute("SELECT * FROM testers WHERE id=?", (tester_id,)).fetchone()


def search(conn, text: str = "", status: str | None = None) -> list[dict]:
    sql = (
        "SELECT t.*, (SELECT COUNT(*) FROM feedback f WHERE f.tester_id=t.id) AS feedback_count "
        "FROM testers t WHERE 1=1"
    )
    params: list = []
    if text.strip():
        pattern = "%" + text.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        sql += " AND (t.name LIKE ? ESCAPE '\\' OR t.email LIKE ? ESCAPE '\\')"
        params += [pattern, pattern]
    if status:
        sql += " AND t.status=?"
        params.append(status)
    sql += " ORDER BY t.email"
    return [dict(r) for r in conn.execute(sql, params)]


def update(conn, tester_id: int, **changes) -> None:
    current = get(conn, tester_id)
    if current is None:
        raise ValidationError("Testeur introuvable.")
    unknown = set(changes) - EDITABLE
    if unknown:
        raise ValidationError(f"Champs non modifiables : {unknown}")
    if "name" in changes:
        changes["name"] = clean_name(changes["name"])
    if "email" in changes:
        changes["email"] = clean_email(changes["email"])
    if "status" in changes and changes["status"] not in STATUSES:
        raise ValidationError("Statut inconnu.")
    for key in ("paused", "reminders_enabled", "stop_requested"):
        if key in changes:
            changes[key] = int(bool(changes[key]))
    for key in ("play_opt_in_date", "install_confirmed_date"):
        if key in changes:
            value = changes[key]
            if isinstance(value, date):
                value = value.isoformat()
            if value:
                try:
                    parsed = date.fromisoformat(value)
                except ValueError:
                    raise ValidationError("Date invalide (AAAA-MM-JJ).") from None
                if parsed > date.today():
                    raise ValidationError("Une confirmation ne peut pas être datée du futur.")
            changes[key] = value or None

    diff = {k: v for k, v in changes.items() if current[k] != v}
    if not diff:
        return
    columns = ", ".join(f"{k}=?" for k in diff)  # noms issus de la liste blanche EDITABLE
    try:
        with conn:
            conn.execute(
                f"UPDATE testers SET {columns}, updated_at=? WHERE id=?",
                (*diff.values(), db.now_utc(), tester_id),
            )
    except sqlite3.IntegrityError:
        raise ValidationError("Une autre fiche utilise déjà cette adresse.") from None

    email = diff.get("email", current["email"])
    db.log(conn, "Testeur modifié", f"{email} : {', '.join(diff)}")
    if "status" in diff:
        db.log(conn, "Changement de statut", f"{email} : {current['status']} → {diff['status']}")
    stopped = (
        diff.get("stop_requested") == 1 or diff.get("reminders_enabled") == 0
        or diff.get("paused") == 1 or diff.get("status") == "Désinscrit"
    )
    if stopped:
        db.log(conn, "Arrêt des relances", email)


def delete(conn, tester_id: int) -> None:
    """Suppression définitive, y compris l'adresse dans l'historique des envois."""
    row = get(conn, tester_id)
    if row is None:
        raise ValidationError("Testeur introuvable.")
    with conn:
        conn.execute(
            "UPDATE send_attempts SET recipient='(supprimé)', error='' WHERE tester_id=?", (tester_id,)
        )
        conn.execute(
            "UPDATE activity_log SET detail=REPLACE(detail, ?, '(supprimé)') WHERE instr(detail, ?) > 0",
            (row["email"], row["email"]),
        )
        conn.execute("DELETE FROM testers WHERE id=?", (tester_id,))
    db.log(conn, "Testeur supprimé", f"Fiche n°{tester_id}")


def confirm_installation(conn, tester_id: int, when: date, source: str) -> None:
    """Enregistre une confirmation HUMAINE (testeur ou administrateur)."""
    row = get(conn, tester_id)
    changes = {"install_confirmed_date": when, "install_source": source}
    if row["status"] in ("Invité", "Inscrit au programme"):
        changes["status"] = "Installation confirmée"
    update(conn, tester_id, **changes)


def confirm_opt_in(conn, tester_ids: list[int], when: date) -> int:
    count = 0
    for tester_id in tester_ids:
        row = get(conn, tester_id)
        if row is None or row["status"] == "Désinscrit":
            continue
        changes = {"play_opt_in_date": when}
        if row["status"] == "Invité":
            changes["status"] = "Inscrit au programme"
        update(conn, tester_id, **changes)
        count += 1
    return count
