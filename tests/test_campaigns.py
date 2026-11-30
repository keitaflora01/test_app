import smtplib
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from config import settings
from database import db
from modules import analytics, campaigns, testers, tracking
from services import notification_service as notify
from services import scheduler

ZONE = ZoneInfo("Africa/Douala")
START = date(2026, 1, 5)


def at(day, hour=9, minute=5):
    return datetime(2026, 1, 5, hour, minute, tzinfo=ZONE) + timedelta(days=day)


@pytest.fixture
def campaign(conn, people):
    campaigns.create(conn, "Bêta", START, people)
    return campaigns.current(conn)


def run(conn, config, smtp, moment):
    return notify.run_due(conn, config, smtp, now=moment, sleep=lambda _: None)


def steps_sent(conn, email="flora@example.com"):
    return [r[0] for r in conn.execute(
        "SELECT step FROM send_attempts WHERE recipient=? AND result='sent' ORDER BY id", (email,))]


def test_calendrier_par_defaut(campaign):
    offsets = campaigns.schedule_offsets(campaign)
    assert [h // 24 for h in offsets.values()] == [0, 2, 4, 6, 8, 10, 12, 14]


def test_derniere_relance_au_jour_13(conn, people):
    campaigns.create(conn, "B", START, people, last_reminder_day=13)
    assert campaigns.schedule_offsets(campaigns.current(conn))["reminder_6"] == 13 * 24


def test_rien_avant_l_heure_prevue(conn, config, smtp, campaign):
    assert run(conn, config, smtp, at(0, 8, 59)).sent == 0
    assert run(conn, config, smtp, at(0)).sent == 2


def test_campagne_complete_sans_doublon_puis_cloture(conn, config, smtp, campaign):
    for day in range(0, 20):
        run(conn, config, smtp, at(day))
        assert run(conn, config, smtp, at(day, 9, 10)).sent == 0  # second passage : aucun doublon
    assert steps_sent(conn) == ["welcome", *[f"reminder_{i}" for i in range(1, 7)], "thank_you"]
    assert len(smtp.outbox) == 16
    assert campaigns.current(conn) is None
    assert campaigns.latest(conn)["state"] == "finished"


def test_pas_de_rattrapage_en_rafale(conn, config, smtp, campaign):
    run(conn, config, smtp, at(0))
    assert run(conn, config, smtp, at(7)).sent == 2
    assert steps_sent(conn) == ["welcome", "reminder_3"]
    assert run(conn, config, smtp, at(7, 18)).sent == 0
    run(conn, config, smtp, at(8))
    assert steps_sent(conn)[-1] == "reminder_4"


def test_accueil_tardif_ne_declenche_pas_de_relances_perimees(conn, config, smtp, campaign):
    run(conn, config, smtp, at(5))
    assert run(conn, config, smtp, at(5, 18)).sent == 0
    assert run(conn, config, smtp, at(6)).sent == 2
    assert steps_sent(conn) == ["welcome", "reminder_3"]


def test_aucune_relance_apres_la_fin(conn, config, smtp, campaign):
    run(conn, config, smtp, at(0))
    run(conn, config, smtp, at(30))
    assert steps_sent(conn) == ["welcome", "thank_you"]


@pytest.mark.parametrize("change", [{"status": "Désinscrit"}, {"stop_requested": True},
                                    {"paused": True}])
def test_arret_total_des_messages(conn, config, smtp, campaign, people, change):
    testers.update(conn, people[0], **change)
    for day in range(0, 16):
        run(conn, config, smtp, at(day))
    assert steps_sent(conn) == []
    assert steps_sent(conn, "jean@example.com")


@pytest.mark.parametrize("change", [{"reminders_enabled": False}, {"status": "Inactif"}])
def test_relances_desactivees(conn, config, smtp, campaign, people, change):
    run(conn, config, smtp, at(0))
    testers.update(conn, people[0], **change)
    for day in range(1, 16):
        run(conn, config, smtp, at(day))
    assert steps_sent(conn) == ["welcome", "thank_you"]


def test_desinscrit_exclu_au_lancement(conn, people):
    testers.update(conn, people[0], status="Désinscrit")
    cid = campaigns.create(conn, "B", START, people)
    assert [m["id"] for m in campaigns.members(conn, cid)] == [people[1]]


def test_stop_pendant_un_lot(conn, config, smtp, campaign, people):
    settings.set_many(conn, {"delay_seconds": "1"})

    def stop_second(_):
        testers.update(conn, people[1], stop_requested=True)

    notify.run_due(conn, config, smtp, now=at(0), sleep=stop_second)
    assert [m["To"] for m in smtp.outbox] == ["flora@example.com"]


def test_mode_test_n_envoie_rien(conn, config, smtp, campaign):
    settings.set_many(conn, {"test_mode": "1"})
    report = run(conn, config, smtp, at(0))
    assert report.remaining == 2 and smtp.outbox == []
    assert conn.execute("SELECT COUNT(*) FROM deliveries").fetchone()[0] == 0


def test_lien_play_obligatoire(conn, config, smtp, campaign):
    settings.set_many(conn, {"play_link": ""})
    assert "lien" in run(conn, config, smtp, at(0)).message and smtp.outbox == []


def test_limites_quotidienne_et_par_lot(conn, config, smtp, campaign):
    settings.set_many(conn, {"daily_limit": "1"})
    report = run(conn, config, smtp, at(0))
    assert (report.sent, report.remaining) == (1, 1)
    assert run(conn, config, smtp, at(0, 12)).sent == 0
    assert run(conn, config, smtp, at(1, 12)).sent == 1  # fenêtre de 24 h écoulée


def test_echec_journalise_et_trois_essais_maximum(conn, config, smtp, campaign, refused):
    smtp.failures = {"flora@example.com": refused}
    for minute in range(5, 60, 10):
        run(conn, config, smtp, at(0, 9, minute))
    rows = conn.execute("SELECT error FROM send_attempts WHERE result='failed'").fetchall()
    assert len(rows) == 3 and "554" in rows[0]["error"]
    assert analytics.kpis(conn)["emails_failed"] == 3
    assert campaigns.uncertain(conn)[0]["email"] == "flora@example.com"


def test_coupure_pendant_envoi_jamais_renvoyee_automatiquement(conn, config, smtp, campaign, people):
    smtp.failures = {"jean@example.com": smtplib.SMTPServerDisconnected("coupure")}
    assert run(conn, config, smtp, at(0)).uncertain == 1
    smtp.failures = {}
    assert run(conn, config, smtp, at(0, 10)).sent == 0
    campaigns.resolve(conn, campaign["id"], people[1], "welcome", "retry")
    assert run(conn, config, smtp, at(0, 11)).sent == 1


def test_erreur_d_authentification_ne_consomme_aucun_essai(conn, config, smtp, campaign):
    smtp.login_error = smtplib.SMTPAuthenticationError(535, b"Bad credentials")
    report = run(conn, config, smtp, at(0))
    assert report.errors and conn.execute("SELECT COUNT(*) FROM deliveries").fetchone()[0] == 0


def test_reservation_atomique_entre_deux_processus(conn, campaign, people):
    other = db.connect()
    stamp = db.now_utc()
    assert notify.claim(conn, campaign["id"], people[0], "welcome", stamp)
    assert not notify.claim(other, campaign["id"], people[0], "welcome", stamp)
    other.close()


def test_pause_de_campagne(conn, config, smtp, campaign):
    campaigns.set_state(conn, campaign["id"], "paused")
    assert run(conn, config, smtp, at(0)).sent == 0


def test_une_seule_campagne_ouverte(conn, people, campaign):
    with pytest.raises(campaigns.CampaignError):
        campaigns.create(conn, "Deux", START, people)


def test_retardataire_a_son_propre_calendrier(conn, config, smtp, campaign):
    late = testers.add(conn, "Awa", "awa@example.com")
    campaigns.add_members(conn, campaign["id"], [late], START + timedelta(days=3))
    for day in range(0, 25):
        run(conn, config, smtp, at(day))
    assert len(steps_sent(conn, "awa@example.com")) == 8
    assert campaigns.latest(conn)["state"] == "finished"


def test_suivi_et_calendrier(conn, config, smtp, campaign):
    for day in range(0, 5):
        run(conn, config, smtp, at(day))
    row = tracking.rows(conn, campaign, START + timedelta(days=7))[0]
    assert (row["elapsed"], row["progress"], row["reminders"]) == (7, 50, 2)
    days = tracking.calendar(campaign, START)
    assert len(days) == 15 and days[2]["label"] == "Première relance"


def test_planificateur(conn):
    job = scheduler.build_scheduler().get_jobs()[0]
    assert job.id == "kt_tick" and job.max_instances == 1
    assert not scheduler.is_alive(conn)
    assert scheduler.tick() == "Aucune campagne active."
    assert scheduler.is_alive(conn)
