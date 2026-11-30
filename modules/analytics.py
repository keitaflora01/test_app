"""Indicateurs et séries pour les graphiques."""
from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

import pandas as pd

from config import settings
from database.models import ACTIVE_STATUSES, STATUSES
from modules import campaigns, tracking

PLAY_MIN_TESTERS = 12
PLAY_MIN_DAYS = 14


def _count(conn, sql: str, params: tuple = ()) -> int:
    return conn.execute(sql, params).fetchone()[0]


def kpis(conn, today: date | None = None) -> dict:
    marks = ",".join("?" * len(ACTIVE_STATUSES))
    campaign = campaigns.latest(conn)
    followed = tracking.rows(conn, campaign, today)
    zone = ZoneInfo(settings.get(conn, "timezone"))
    today = today or datetime.now(zone).date()
    opt_dates = [r[0] for r in conn.execute(
        "SELECT play_opt_in_date FROM testers WHERE play_opt_in_date IS NOT NULL AND status!='Désinscrit'")]
    return {
        "total": _count(conn, "SELECT COUNT(*) FROM testers"),
        "active": _count(conn, f"SELECT COUNT(*) FROM testers WHERE paused=0 AND status IN ({marks})",
                         tuple(ACTIVE_STATUSES)),
        "installed": _count(conn, "SELECT COUNT(*) FROM testers WHERE install_confirmed_date IS NOT NULL "
                                  "AND status!='Désinscrit'"),
        "pending": _count(conn, "SELECT COUNT(*) FROM testers WHERE install_confirmed_date IS NULL "
                                "AND status!='Désinscrit'"),
        "with_feedback": _count(conn, "SELECT COUNT(DISTINCT tester_id) FROM feedback"),
        "emails_sent": _count(conn, "SELECT COUNT(*) FROM send_attempts WHERE result='sent' AND is_test=0"),
        "emails_failed": _count(conn, "SELECT COUNT(*) FROM send_attempts WHERE result='failed' AND is_test=0"),
        "progress": round(sum(r["progress"] for r in followed) / len(followed)) if followed else 0,
        "opted_in": len(opt_dates),
        "opted_in_14": sum(1 for d in opt_dates if tracking.days_since(d, today) >= PLAY_MIN_DAYS),
    }


def status_distribution(conn) -> pd.DataFrame:
    counts = dict(conn.execute("SELECT status, COUNT(*) FROM testers GROUP BY status").fetchall())
    return pd.DataFrame([(s, counts[s]) for s in STATUSES if s in counts], columns=["Statut", "Testeurs"])


def emails_by_day(conn) -> pd.DataFrame:
    zone = settings.get(conn, "timezone")
    frame = pd.DataFrame([tuple(r) for r in conn.execute(
        "SELECT created_at, result FROM send_attempts WHERE is_test=0")], columns=["at", "result"])
    if frame.empty:
        return pd.DataFrame(columns=["Jour", "Résultat", "E-mails"])
    frame["Jour"] = pd.to_datetime(frame["at"], utc=True).dt.tz_convert(zone).dt.strftime("%Y-%m-%d")
    frame["Résultat"] = frame["result"].map(
        {"sent": "Envoyés", "failed": "Échoués", "uncertain": "À vérifier"})
    return frame.groupby(["Jour", "Résultat"]).size().reset_index(name="E-mails")


def feedback_by_class(conn) -> pd.DataFrame:
    return pd.DataFrame([tuple(r) for r in conn.execute(
        "SELECT classification, COUNT(*) FROM feedback GROUP BY classification ORDER BY 2 DESC")],
        columns=["Classification", "Retours"])


def funnel(conn) -> pd.DataFrame:
    k = kpis(conn)
    return pd.DataFrame({
        "Étape": ["Enregistrés", "Inscription Play confirmée", "Installation confirmée", "Retour reçu"],
        "Testeurs": [k["total"], k["opted_in"], k["installed"], k["with_feedback"]],
    })


def progress_distribution(rows: list[dict], duration: int) -> pd.DataFrame:
    return pd.DataFrame({
        "Jour atteint": list(range(duration + 1)),
        "Testeurs": [sum(1 for r in rows if r["elapsed"] == d) for d in range(duration + 1)],
    })


def checkins_by_day(conn) -> pd.DataFrame:
    return pd.DataFrame([tuple(r) for r in conn.execute(
        "SELECT day, COUNT(*) FROM checkins GROUP BY day ORDER BY day")],
        columns=["Jour", "Participations signalées"])


def recent_activity(conn, limit: int = 8) -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT * FROM activity_log ORDER BY id DESC LIMIT ?", (limit,))]
