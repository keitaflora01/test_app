"""Modèles, rendu HTML/texte et envois avec protection anti-doublon."""
from __future__ import annotations

import base64
import smtplib
import time as clock
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from jinja2 import Environment, FileSystemLoader, select_autoescape

from config import settings
from config.email_config import EmailConfig, load_email_config
from database import db
from database.models import STEP_LABELS, STEPS
from modules import campaigns
from services import gmail_service as gmail
from services.default_templates import DEFAULT_TEMPLATES

_env = Environment(loader=FileSystemLoader(settings.TEMPLATE_DIR),
                   autoescape=select_autoescape(["html"]))


def seed_templates(conn) -> None:
    with conn:
        conn.executemany(
            "INSERT OR IGNORE INTO email_templates(step,subject,headline,body,button) VALUES(?,?,?,?,?)",
            [(s, *DEFAULT_TEMPLATES[s]) for s in STEPS])


def get_template(conn, step: str) -> dict:
    return dict(conn.execute("SELECT * FROM email_templates WHERE step=?", (step,)).fetchone())


def save_template(conn, step: str, subject: str, headline: str, body: str, button: str) -> None:
    values = [subject.strip(), headline.strip(), body.strip(), button.strip()]
    if step not in STEPS or not all(values):
        raise ValueError("Tous les champs du modèle sont obligatoires.")
    with conn:
        conn.execute("UPDATE email_templates SET subject=?,headline=?,body=?,button=? WHERE step=?",
                     (*values, step))
    db.log(conn, "Modèle modifié", STEP_LABELS[step])


def reset_template(conn, step: str) -> None:
    save_template(conn, step, *DEFAULT_TEMPLATES[step])


def first_name(full_name: str) -> str:
    """Le prénom n'est jamais deviné à partir de l'adresse e-mail."""
    parts = (full_name or "").split()
    return parts[0] if parts else ""


def _fill(text: str, values: dict[str, str]) -> str:
    for key, value in values.items():
        text = text.replace("{" + key + "}", value)
    return text


@dataclass
class Rendered:
    subject: str
    html: str
    text: str


def render(conn, step: str, name: str, config: EmailConfig, duration: int | None = None,
           day: int | None = None, preview: bool = False, template: dict | None = None) -> Rendered:
    values = settings.get_all(conn)
    duration = duration or int(values["duration_days"])
    if day is None:
        day = duration if step == "thank_you" else 0
        if step.startswith("reminder_"):
            number = int(step[-1])
            day = int(values["last_reminder_day"]) if number == 6 else \
                number * int(values["frequency_hours"]) // 24
    prenom = first_name(name)
    fields = {"prenom": prenom, "jour": str(day), "duree": str(duration),
              "jours_restants": str(max(duration - day, 0))}
    tpl = {k: _fill(v, fields) for k, v in (template or get_template(conn, step)).items()}
    greeting = f"Bonjour {prenom}," if prenom else "Bonjour,"
    paragraphs = [p.strip() for p in tpl["body"].split("\n\n") if p.strip()]
    link = values["play_link"] or "https://play.google.com/"

    logo_src = "cid:ktlogo"
    if preview and settings.LOGO_PATH.exists():
        logo_src = "data:image/png;base64," + base64.b64encode(settings.LOGO_PATH.read_bytes()).decode()

    page = {"welcome": "welcome.html", "thank_you": "thank_you.html"}.get(step, "reminder.html")
    html = _env.get_template(page).render(
        subject=tpl["subject"], headline=tpl["headline"], greeting=greeting, paragraphs=paragraphs,
        button=tpl["button"], link=link, day=day, duration=duration,
        progress=min(100, round(day * 100 / duration)),
        support=config.effective_support or "", reply_to=config.effective_reply_to or "",
        logo_src=logo_src,
    )

    lines = ["KT FINANCE", "", tpl["headline"], "", greeting, ""]
    for paragraph in paragraphs:
        lines += [paragraph, ""]
    if step != "thank_you":
        lines += [f"{tpl['button']} : {link}", ""]
    lines += ["L'équipe KT Finance", ""]
    if config.effective_support:
        lines.append(f"Besoin d'aide ? {config.effective_support}")
    lines.append("Pour ne plus recevoir ces messages, répondez simplement « STOP ».")
    return Rendered(tpl["subject"], html, "\n".join(lines))


def sent_last_24h(conn, now: datetime | None = None) -> int:
    since = ((now or datetime.now(timezone.utc)).astimezone(timezone.utc)
             - timedelta(hours=24)).isoformat(timespec="seconds")
    return conn.execute(
        "SELECT COUNT(*) FROM send_attempts WHERE result IN ('sent','uncertain') AND created_at>=?",
        (since,)).fetchone()[0]


def _record(conn, campaign_id, tester_id, recipient, step, subject, result, error="", is_test=0,
            stamp=None):
    with conn:
        conn.execute(
            "INSERT INTO send_attempts(campaign_id,tester_id,recipient,step,subject,result,error,"
            "is_test,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
            (campaign_id, tester_id, recipient, step, subject, result, error, is_test,
             stamp or db.now_utc()))
    label = {"sent": "E-mail envoyé", "failed": "E-mail échoué", "uncertain": "E-mail à vérifier"}[result]
    kind = " (test)" if is_test else ""
    db.log(conn, label + kind, f"{STEP_LABELS.get(step, step)} → {recipient}" +
           (f" : {error}" if error else ""))


def claim(conn, campaign_id: int, tester_id: int, step: str, stamp: str) -> bool:
    """Réserve l'envoi de façon atomique. False si déjà pris ou déjà envoyé."""
    with conn:
        if conn.execute(
            "INSERT OR IGNORE INTO deliveries(campaign_id,tester_id,step,state,attempts,updated_at) "
            "VALUES(?,?,?,'sending',1,?)", (campaign_id, tester_id, step, stamp)).rowcount:
            return True
        return conn.execute(
            "UPDATE deliveries SET state='sending', attempts=attempts+1, updated_at=? "
            "WHERE campaign_id=? AND tester_id=? AND step=? AND state='failed' AND attempts<?",
            (stamp, campaign_id, tester_id, step, campaigns.MAX_ATTEMPTS)).rowcount == 1


@dataclass
class RunReport:
    sent: int = 0
    failed: int = 0
    uncertain: int = 0
    remaining: int = 0
    message: str = ""
    errors: list[str] = field(default_factory=list)


def send_test(conn, step: str, name: str = "", config: EmailConfig | None = None,
              smtp_factory=smtplib.SMTP) -> str:
    """Envoie un modèle à votre propre adresse Gmail, jamais à un testeur."""
    config = config or load_email_config()
    values = settings.get_all(conn)
    if sent_last_24h(conn) >= int(values["daily_limit"]):
        raise gmail.SendFailed("Limite quotidienne atteinte.")
    mail = render(conn, step, name, config)
    subject = "[TEST] " + mail.subject
    try:
        with gmail.GmailSender(config, smtp_factory) as sender:
            sender.send(config.address, subject, mail.html, mail.text)
    except Exception as exc:
        result = "uncertain" if isinstance(exc, gmail.SendUncertain) else "failed"
        _record(conn, None, None, config.address or "(non configurée)", step, subject, result,
                str(exc), 1)
        raise
    _record(conn, None, None, config.address, step, subject, "sent", is_test=1)
    return config.address


def run_due(conn, config: EmailConfig | None = None, smtp_factory=smtplib.SMTP,
            now: datetime | None = None, sleep=clock.sleep) -> RunReport:
    """Envoie les messages dus de la campagne active, dans les limites configurées."""
    report = RunReport()
    campaign = campaigns.current(conn)
    if campaign is None or campaign["state"] != "active":
        report.message = "Aucune campagne active."
        return report
    values = settings.get_all(conn)
    jobs = campaigns.plan(conn, campaign, now)
    if values["test_mode"] == "1":
        report.remaining = len(jobs)
        report.message = f"Mode test actif : {len(jobs)} message(s) dû(s), aucun envoyé aux testeurs."
        return report
    if not jobs:
        if campaigns.close_if_complete(conn, campaign, now):
            report.message = "Campagne terminée automatiquement."
        else:
            report.message = "Aucun message à envoyer pour le moment."
        return report
    if not settings.is_valid_play_link(values["play_link"]):
        report.remaining = len(jobs)
        report.message = "Envoi bloqué : renseignez le lien d'inscription Google Play."
        report.errors.append(report.message)
        return report

    room = min(int(values["batch_limit"]),
               max(int(values["daily_limit"]) - sent_last_24h(conn, now), 0))
    report.remaining = max(len(jobs) - room, 0)
    if room == 0:
        report.message = "Limite quotidienne atteinte : reprise automatique plus tard."
        return report

    config = config or load_email_config()
    stamp_of = lambda: (now.astimezone(timezone.utc).isoformat(timespec="seconds")
                        if now else db.now_utc())
    batch = jobs[:room]
    try:
        with gmail.GmailSender(config, smtp_factory) as sender:
            for index, job in enumerate(batch):
                # Relecture juste avant l'envoi : un « STOP » ou une pause peut arriver en cours de lot.
                fresh = conn.execute("SELECT * FROM testers WHERE id=?",
                                     (job["tester"]["id"],)).fetchone()
                live = conn.execute("SELECT state FROM campaigns WHERE id=?",
                                    (campaign["id"],)).fetchone()
                if live["state"] != "active" or settings.get(conn, "test_mode") == "1":
                    report.remaining += len(batch) - index
                    break
                if fresh is None or campaigns.block_reason(fresh, job["step"]):
                    continue
                if sender.server is None:
                    report.remaining += len(batch) - index
                    break
                offset = campaigns.schedule_offsets(campaign)[job["step"]]
                mail = render(conn, job["step"], fresh["name"], config,
                              campaign["duration_days"], offset // 24)
                if not claim(conn, campaign["id"], fresh["id"], job["step"], stamp_of()):
                    continue
                state, error = "sent", ""
                try:
                    sender.send(fresh["email"], mail.subject, mail.html, mail.text)
                    report.sent += 1
                except gmail.SendFailed as exc:
                    state, error = "failed", str(exc)
                    report.failed += 1
                except gmail.SendUncertain as exc:
                    state, error = "uncertain", str(exc)
                    report.uncertain += 1
                if error:
                    report.errors.append(f"{fresh['email']} : {error}")
                with conn:
                    conn.execute(
                        "UPDATE deliveries SET state=?, updated_at=? "
                        "WHERE campaign_id=? AND tester_id=? AND step=?",
                        (state, stamp_of(), campaign["id"], fresh["id"], job["step"]))
                    if state != "failed":
                        conn.executemany(
                            "INSERT OR IGNORE INTO deliveries VALUES(?,?,?,'skipped',0,?)",
                            [(campaign["id"], fresh["id"], s, stamp_of()) for s in job["skipped"]])
                _record(conn, campaign["id"], fresh["id"], fresh["email"], job["step"],
                        mail.subject, state, error, stamp=stamp_of())
                if error and any(code in error for code in ("421", "454", "5.4.5")):
                    report.errors.append("Gmail limite les envois : lot interrompu.")
                    report.remaining += len(batch) - index - 1
                    break
                if index < len(batch) - 1:
                    sleep(int(values["delay_seconds"]))
    except (gmail.ConfigError, gmail.ConnectionFailed) as exc:
        report.remaining = len(jobs)
        report.errors.append(str(exc))
        report.message = str(exc)
        db.log(conn, "Erreur SMTP", str(exc))
        return report
    report.message = (f"{report.sent} envoyé(s), {report.failed} échec(s), "
                      f"{report.uncertain} à vérifier, {report.remaining} en attente.")
    campaigns.close_if_complete(conn, campaigns.current(conn), now)
    return report
