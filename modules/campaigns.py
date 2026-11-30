"""Campagnes : calendrier des messages et règles d'éligibilité."""
from __future__ import annotations

import sqlite3
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from config import settings
from database import db
from database.models import REMINDER_STEPS

MAX_ATTEMPTS = 3
MIN_GAP = timedelta(hours=20)  # jamais deux messages à la même personne le même jour


class CampaignError(ValueError):
    pass


def current(conn):
    """Campagne ouverte (active ou en pause), sinon None."""
    return conn.execute(
        "SELECT * FROM campaigns WHERE state IN ('active','paused') ORDER BY id DESC LIMIT 1"
    ).fetchone()


def latest(conn):
    return current(conn) or conn.execute("SELECT * FROM campaigns ORDER BY id DESC LIMIT 1").fetchone()


def create(conn, name: str, start_date: date, tester_ids: list[int], **overrides) -> int:
    values = settings.get_all(conn)
    values.update({k: str(v) for k, v in overrides.items()})
    problems = settings.validate_settings(values)
    if problems:
        raise CampaignError(" ".join(problems))
    if not name.strip():
        raise CampaignError("Donnez un nom à la campagne.")
    if not tester_ids:
        raise CampaignError("Sélectionnez au moins un testeur.")
    try:
        with conn:
            campaign_id = conn.execute(
                "INSERT INTO campaigns(name,start_date,duration_days,frequency_hours,last_reminder_day,"
                "send_time,timezone,created_at) VALUES(?,?,?,?,?,?,?,?)",
                (name.strip()[:120], start_date.isoformat(), int(values["duration_days"]),
                 int(values["frequency_hours"]), int(values["last_reminder_day"]),
                 values["send_time"], values["timezone"], db.now_utc()),
            ).lastrowid
    except sqlite3.IntegrityError:
        raise CampaignError("Une campagne est déjà ouverte. Terminez-la d'abord.") from None
    added = add_members(conn, campaign_id, tester_ids, start_date)
    db.log(conn, "Campagne lancée", f"{name} : {added} participant(s), début le {start_date:%d/%m/%Y}")
    return campaign_id


def add_members(conn, campaign_id: int, tester_ids: list[int], joined: date) -> int:
    added = 0
    with conn:
        for tester_id in tester_ids:
            added += conn.execute(
                "INSERT OR IGNORE INTO members(campaign_id,tester_id,joined_date) "
                "SELECT ?, id, ? FROM testers WHERE id=? AND status!='Désinscrit' AND stop_requested=0",
                (campaign_id, joined.isoformat(), tester_id),
            ).rowcount
    return added


def set_state(conn, campaign_id: int, state: str) -> None:
    with conn:
        conn.execute("UPDATE campaigns SET state=? WHERE id=?", (state, campaign_id))
    label = {"active": "reprise", "paused": "mise en pause", "finished": "terminée"}[state]
    db.log(conn, "Campagne", f"Campagne n°{campaign_id} {label}")


def schedule_offsets(campaign) -> dict[str, int]:
    """Décalage en heures de chaque étape depuis l'entrée du testeur dans la campagne.

    Avec les réglages par défaut : J0, J2, J4, J6, J8, J10, J12 puis J14 (remerciement).
    """
    duration_hours = campaign["duration_days"] * 24
    frequency = campaign["frequency_hours"]
    offsets = {"welcome": 0}
    for index, step in enumerate(REMINDER_STEPS, 1):
        hours = index * frequency
        if step == "reminder_6":
            hours = max(campaign["last_reminder_day"] * 24, 5 * frequency + 24)
        if hours < duration_hours:
            offsets[step] = hours
    offsets["thank_you"] = duration_hours
    return offsets


def due_time(campaign, joined_date: str, offset_hours: int) -> datetime:
    hour, minute = map(int, campaign["send_time"].split(":"))
    start = datetime.combine(
        date.fromisoformat(joined_date), time(hour, minute), ZoneInfo(campaign["timezone"])
    )
    return start + timedelta(hours=offset_hours)


def local_now(campaign, now: datetime | None = None) -> datetime:
    zone = ZoneInfo(campaign["timezone"])
    return now.astimezone(zone) if now else datetime.now(zone)


def block_reason(tester, step: str) -> str | None:
    """Pourquoi ce testeur ne doit pas recevoir ce message (None = autorisé)."""
    if tester["status"] == "Désinscrit":
        return "désinscrit"
    if tester["stop_requested"]:
        return "a demandé l'arrêt des messages"
    if tester["paused"]:
        return "en pause"
    if step in REMINDER_STEPS:
        if not tester["reminders_enabled"]:
            return "relances désactivées"
        if tester["status"] == "Inactif":
            return "inactif"
    return None


def members(conn, campaign_id: int) -> list:
    return conn.execute(
        "SELECT t.*, m.joined_date FROM members m JOIN testers t ON t.id=m.tester_id "
        "WHERE m.campaign_id=? ORDER BY t.email", (campaign_id,)
    ).fetchall()


def deliveries_for(conn, campaign_id: int, tester_id: int) -> dict:
    return {
        r["step"]: r for r in conn.execute(
            "SELECT * FROM deliveries WHERE campaign_id=? AND tester_id=?", (campaign_id, tester_id)
        )
    }


def plan(conn, campaign, now: datetime | None = None) -> list[dict]:
    """Messages à envoyer maintenant : au maximum UN par testeur.

    Les relances manquées (ordinateur éteint) ne sont pas rattrapées en rafale :
    seule la plus récente est proposée, les autres sont marquées « skipped ».
    """
    if campaign is None or campaign["state"] != "active":
        return []
    moment = local_now(campaign, now)
    offsets = schedule_offsets(campaign)
    jobs = []
    for tester in members(conn, campaign["id"]):
        done = deliveries_for(conn, campaign["id"], tester["id"])

        def open_step(step: str) -> bool:
            row = done.get(step)
            return row is None or (row["state"] == "failed" and row["attempts"] < MAX_ATTEMPTS)

        def is_due(step: str) -> bool:
            return moment >= due_time(campaign, tester["joined_date"], offsets[step])

        last_sent = max(
            (datetime.fromisoformat(r["updated_at"]) for r in done.values() if r["state"] == "sent"),
            default=None,
        )
        if last_sent and moment - last_sent < MIN_GAP:
            continue

        chosen, skipped = None, []
        if is_due("thank_you"):
            # Fin de campagne : plus aucune relance. Le remerciement exige un accueil réellement reçu.
            welcomed = "welcome" in done and done["welcome"]["state"] == "sent"
            if welcomed and open_step("thank_you"):
                chosen = "thank_you"
        elif open_step("welcome") and is_due("welcome"):
            chosen = "welcome"
        elif "welcome" in done and done["welcome"]["state"] in ("sent", "uncertain"):
            due = [s for s in REMINDER_STEPS if s in offsets and is_due(s)]
            if due:
                latest_due = due[-1]
                skipped = [s for s in due[:-1] if s not in done]
                # Si l'accueil est parti après l'échéance (retard), la relance est sans objet.
                welcome_at = datetime.fromisoformat(done["welcome"]["updated_at"])
                if due_time(campaign, tester["joined_date"], offsets[latest_due]) > welcome_at:
                    if open_step(latest_due):
                        chosen = latest_due
        if chosen and block_reason(tester, chosen) is None:
            jobs.append({"tester": tester, "step": chosen, "skipped": skipped})
    return jobs


def close_if_complete(conn, campaign, now: datetime | None = None) -> bool:
    """Clôture automatique : fin atteinte et aucun remerciement encore à envoyer."""
    if campaign is None or campaign["state"] != "active":
        return False
    moment = local_now(campaign, now)
    offsets = schedule_offsets(campaign)
    for tester in members(conn, campaign["id"]):
        if moment < due_time(campaign, tester["joined_date"], offsets["thank_you"]):
            return False
        if block_reason(tester, "thank_you"):
            continue
        done = deliveries_for(conn, campaign["id"], tester["id"])
        if "welcome" not in done or done["welcome"]["state"] != "sent":
            continue
        thanks = done.get("thank_you")
        if thanks is None or (thanks["state"] == "failed" and thanks["attempts"] < MAX_ATTEMPTS):
            return False
    set_state(conn, campaign["id"], "finished")
    return True


def uncertain(conn) -> list[dict]:
    """Envois au résultat inconnu : jamais renvoyés sans décision humaine."""
    return [dict(r) for r in conn.execute(
        "SELECT d.*, t.email FROM deliveries d JOIN testers t ON t.id=d.tester_id "
        "WHERE d.state IN ('uncertain','sending') OR (d.state='failed' AND d.attempts>=?)",
        (MAX_ATTEMPTS,),
    )]


def resolve(conn, campaign_id: int, tester_id: int, step: str, action: str) -> None:
    """action = 'sent' (confirmé dans « Messages envoyés ») ou 'retry'."""
    with conn:
        if action == "sent":
            conn.execute(
                "UPDATE deliveries SET state='sent', updated_at=? WHERE campaign_id=? AND tester_id=? AND step=?",
                (db.now_utc(), campaign_id, tester_id, step))
        elif action == "retry":
            conn.execute(
                "DELETE FROM deliveries WHERE campaign_id=? AND tester_id=? AND step=? AND state!='sent'",
                (campaign_id, tester_id, step))
        else:
            raise CampaignError("Action inconnue.")
    db.log(conn, "Envoi vérifié", f"Testeur n°{tester_id}, {step} : {action}")
