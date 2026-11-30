"""Planificateur APScheduler, à lancer dans un processus séparé :  python run_scheduler.py"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from apscheduler.schedulers.blocking import BlockingScheduler

from config import settings
from database import db
from services import notification_service

INTERVAL_MINUTES = 5
logger = logging.getLogger("kt.scheduler")


def tick() -> str:
    """Un passage : vérifie ce qui est dû. L'heure d'envoi est gérée par la campagne."""
    conn = db.connect()
    try:
        settings.set_many(conn, {"scheduler_heartbeat": db.now_utc()})
        report = notification_service.run_due(conn)
        settings.set_many(conn, {"scheduler_heartbeat": db.now_utc()})
        logger.info(report.message)
        for error in report.errors:
            logger.error(error)
        return report.message
    except Exception:
        logger.exception("Erreur pendant le passage du planificateur")
        return "Erreur"
    finally:
        conn.close()


def is_alive(conn, now: datetime | None = None) -> bool:
    beat = settings.get(conn, "scheduler_heartbeat")
    if not beat:
        return False
    age = (now or datetime.now(timezone.utc)) - datetime.fromisoformat(beat)
    return age < timedelta(minutes=INTERVAL_MINUTES * 3)


def build_scheduler() -> BlockingScheduler:
    scheduler = BlockingScheduler(timezone="Africa/Douala")
    scheduler.add_job(tick, "interval", minutes=INTERVAL_MINUTES, id="kt_tick",
                      max_instances=1, coalesce=True, misfire_grace_time=600,
                      next_run_time=datetime.now(timezone.utc))
    return scheduler
