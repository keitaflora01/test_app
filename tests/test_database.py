import sqlite3
from datetime import date, timedelta

import pytest

from config import settings
from database import db
from database.models import STATUSES
from modules import analytics, feedback, testers, tracking
from services import csv_service


def test_ajout_et_normalisation(conn):
    tid = testers.add(conn, "  Flora   K ", " Flora@Example.COM ")
    row = testers.get(conn, tid)
    assert (row["name"], row["email"], row["status"]) == ("Flora K", "flora@example.com", "Invité")


@pytest.mark.parametrize("email", ["", "abc", "a@b", "a b@x.com", "a@x..com", "a@x.com\nBcc:y@z.com",
                                   "a@x.com, b@x.com"])
def test_email_invalide_refuse(conn, email):
    with pytest.raises(testers.ValidationError):
        testers.add(conn, "X", email)


def test_doublon_refuse_sans_tenir_compte_de_la_casse(conn, people):
    with pytest.raises(testers.ValidationError, match="existe déjà"):
        testers.add(conn, "Autre", "FLORA@example.com")


def test_recherche_et_filtre(conn, people):
    assert len(testers.search(conn, "flora")) == 1
    assert len(testers.search(conn, "%")) == 0
    testers.update(conn, people[1], status="Inactif")
    assert [r["email"] for r in testers.search(conn, status="Inactif")] == ["jean@example.com"]


@pytest.mark.parametrize("status", STATUSES)
def test_tous_les_statuts_modifiables(conn, people, status):
    testers.update(conn, people[0], status=status)
    assert testers.get(conn, people[0])["status"] == status


def test_statut_inconnu_et_champ_interdit(conn, people):
    with pytest.raises(testers.ValidationError):
        testers.update(conn, people[0], status="Pirate")
    with pytest.raises(testers.ValidationError):
        testers.update(conn, people[0], **{"id=1;--": 1})


def test_dates_play_et_installation_separees(conn, people):
    testers.confirm_opt_in(conn, [people[0]], date.today() - timedelta(days=15))
    row = testers.get(conn, people[0])
    assert row["status"] == "Inscrit au programme" and row["install_confirmed_date"] is None
    testers.confirm_installation(conn, people[0], date.today(), "Confirmé par le testeur")
    assert testers.get(conn, people[0])["status"] == "Installation confirmée"
    k = analytics.kpis(conn)
    assert (k["opted_in"], k["opted_in_14"], k["installed"], k["pending"]) == (1, 1, 1, 1)
    with pytest.raises(testers.ValidationError):
        testers.update(conn, people[0], play_opt_in_date=date.today() + timedelta(days=2))


def test_retour_met_a_jour_le_statut(conn, people):
    feedback.add(conn, people[0], "Bug", "Bug mineur", "Un bouton ne répond pas", date.today())
    assert testers.get(conn, people[0])["status"] == "Retour reçu"
    assert analytics.kpis(conn)["with_feedback"] == 1
    with pytest.raises(testers.ValidationError):
        feedback.add(conn, people[0], "Bug", "Bug mineur", "   ", date.today())


def test_suppression_efface_les_donnees_personnelles(conn, people):
    feedback.add(conn, people[0], "Suggestion", "Suggestion", "Idée", date.today())
    testers.delete(conn, people[0])
    assert testers.get(conn, people[0]) is None
    assert feedback.listing(conn) == []
    assert not any("flora@example.com" in e["detail"] for e in analytics.recent_activity(conn, 100))


def test_import_csv(conn, people):
    content = "﻿name,email\nAwa,awa@example.com\nAwa bis,AWA@example.com\nX,pas-une-adresse\n" \
              "Flora,flora@example.com\n\nPaul,paul@example.com\n"
    report = csv_service.import_csv(conn, content.encode("utf-8"))
    assert (report.imported, len(report.duplicates), len(report.errors)) == (2, 2, 1)
    assert "Ligne 4" in report.errors[0]


def test_import_liste_sans_entete_et_point_virgule(conn):
    assert csv_service.import_csv(conn, "a@example.com\nb@example.com\n").imported == 2
    assert csv_service.import_csv(conn, "name;email\nC;c@example.com\n").imported == 1
    assert csv_service.import_csv(conn, "nom,courriel\nD,d@example.com\n").errors
    assert csv_service.import_csv(conn, "").errors


def test_export_neutralise_les_formules(conn):
    testers.add(conn, "=HYPERLINK(1)", "x@example.com")
    assert "'=HYPERLINK(1)" in csv_service.export_testers(conn).decode("utf-8-sig")


def test_sauvegarde(conn, people, tmp_path):
    path = db.backup(conn, tmp_path / "sauvegardes")
    copy = sqlite3.connect(path)
    assert copy.execute("SELECT COUNT(*) FROM testers").fetchone()[0] == 2
    assert copy.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    copy.close()


def test_parametres_par_defaut_et_validation():
    assert settings.DEFAULTS["timezone"] == "Africa/Douala"
    assert settings.DEFAULTS["frequency_hours"] == "48"
    assert settings.DEFAULTS["test_mode"] == "1"
    assert settings.validate_settings({"play_link": "http://evil.example", "send_time": "25:00",
                                       "timezone": "Mars/Base", "daily_limit": "10000"}).__len__() == 4


def test_participation_future_refusee(conn, people):
    with pytest.raises(ValueError):
        tracking.add_checkin(conn, people[0], date.today() + timedelta(days=1))
