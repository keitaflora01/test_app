"""Retours des testeurs (saisis par l'administrateur)."""
from __future__ import annotations

from datetime import date

from database import db
from database.models import FEEDBACK_CLASSES, FEEDBACK_TYPES
from modules import testers


def add(conn, tester_id: int, kind: str, classification: str, message: str, received: date) -> int:
    tester = testers.get(conn, tester_id)
    message = (message or "").strip()
    if tester is None:
        raise testers.ValidationError("Testeur introuvable.")
    if kind not in FEEDBACK_TYPES or classification not in FEEDBACK_CLASSES:
        raise testers.ValidationError("Type ou classification inconnu.")
    if not message or len(message) > 5000:
        raise testers.ValidationError("Le message est obligatoire (5000 caractères maximum).")
    if received > date.today():
        raise testers.ValidationError("La date de réception ne peut pas être future.")
    with conn:
        feedback_id = conn.execute(
            "INSERT INTO feedback(tester_id,kind,classification,message,received_date,created_at) "
            "VALUES(?,?,?,?,?,?)",
            (tester_id, kind, classification, message, received.isoformat(), db.now_utc())).lastrowid
    db.log(conn, "Retour enregistré", f"{classification} de {tester['email']}")
    if tester["status"] not in ("Inactif", "Désinscrit"):
        testers.update(conn, tester_id, status="Retour reçu")
    return feedback_id


def listing(conn) -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT f.*, t.name, t.email FROM feedback f JOIN testers t ON t.id=f.tester_id "
        "ORDER BY f.received_date DESC, f.id DESC")]


def set_handled(conn, feedback_id: int, handled: bool) -> None:
    with conn:
        conn.execute("UPDATE feedback SET handled=? WHERE id=?", (int(handled), feedback_id))
    db.log(conn, "Retour mis à jour", f"Retour n°{feedback_id} : {'traité' if handled else 'à traiter'}")


def delete(conn, feedback_id: int) -> None:
    with conn:
        conn.execute("DELETE FROM feedback WHERE id=?", (feedback_id,))
    db.log(conn, "Retour supprimé", f"Retour n°{feedback_id}")
