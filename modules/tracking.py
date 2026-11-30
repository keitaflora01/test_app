"""Suivi individuel et calendrier de la campagne."""
from __future__ import annotations

from datetime import date, timedelta

from database import db
from database.models import REMINDER_STEPS, STEP_LABELS
from modules import campaigns


def days_since(start: str, today: date) -> int:
    return max((today - date.fromisoformat(start)).days, 0)


def participation_label(tester, elapsed: int, duration: int, started: bool) -> str:
    if tester["status"] == "Désinscrit":
        return "Désinscrit"
    if tester["paused"]:
        return "En pause"
    if tester["status"] == "Inactif":
        return "Inactif"
    if not started:
        return "À venir"
    if elapsed >= duration:
        return "Période terminée"
    return "En cours"


def rows(conn, campaign, today: date | None = None) -> list[dict]:
    if campaign is None:
        return []
    today = today or campaigns.local_now(campaign).date()
    result = []
    for t in campaigns.members(conn, campaign["id"]):
        done = campaigns.deliveries_for(conn, campaign["id"], t["id"])
        started = date.fromisoformat(t["joined_date"]) <= today
        elapsed = min(days_since(t["joined_date"], today), campaign["duration_days"])
        feedback_count = conn.execute(
            "SELECT COUNT(*) FROM feedback WHERE tester_id=?", (t["id"],)).fetchone()[0]
        checkins = conn.execute(
            "SELECT COUNT(*) FROM checkins WHERE tester_id=? AND day>=?",
            (t["id"], t["joined_date"])).fetchone()[0]
        result.append({
            "id": t["id"], "name": t["name"], "email": t["email"], "status": t["status"],
            "joined_date": t["joined_date"], "play_opt_in_date": t["play_opt_in_date"],
            "play_days": days_since(t["play_opt_in_date"], today)
            if t["play_opt_in_date"] and t["status"] != "Désinscrit" else None,
            "install_confirmed_date": t["install_confirmed_date"],
            "reminders": sum(1 for s in REMINDER_STEPS if s in done and done[s]["state"] == "sent"),
            "elapsed": elapsed, "progress": round(100 * elapsed / campaign["duration_days"]),
            "feedback_count": feedback_count, "checkins": checkins,
            "participation": participation_label(t, elapsed, campaign["duration_days"], started),
        })
    return result


def calendar(campaign, today: date | None = None) -> list[dict]:
    """Une case par jour, avec le message prévu pour la cohorte du jour de lancement."""
    start = date.fromisoformat(campaign["start_date"])
    today = today or campaigns.local_now(campaign).date()
    steps = {hours // 24: step for step, hours in campaigns.schedule_offsets(campaign).items()}
    return [{
        "day": n, "date": start + timedelta(days=n),
        "label": STEP_LABELS.get(steps.get(n, ""), ""),
        "state": "today" if start + timedelta(days=n) == today
        else "past" if start + timedelta(days=n) < today else "future",
    } for n in range(campaign["duration_days"] + 1)]


def add_checkin(conn, tester_id: int, day: date, note: str = "") -> None:
    if day > date.today():
        raise ValueError("Impossible de noter une participation future.")
    with conn:
        conn.execute(
            "INSERT INTO checkins VALUES(?,?,?) ON CONFLICT(tester_id,day) DO UPDATE SET note=excluded.note",
            (tester_id, day.isoformat(), note.strip()[:300]))
    db.log(conn, "Participation notée", f"Testeur n°{tester_id}, {day:%d/%m/%Y}")
