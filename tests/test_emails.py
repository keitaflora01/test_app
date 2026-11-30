import smtplib

import pytest

from config import settings
from config.email_config import EmailConfig, load_email_config, save_env
from database.models import STEPS
from services import gmail_service, notification_service as notify
from conftest import LINK


@pytest.mark.parametrize("step", STEPS)
def test_generation_des_huit_modeles(conn, config, step):
    mail = notify.render(conn, step, "Flora Test", config)
    assert mail.subject and "Bonjour Flora," in mail.html and "Bonjour Flora," in mail.text
    assert "L&#39;équipe KT Finance" in mail.html or "L'équipe KT Finance" in mail.html
    assert "{" not in mail.text and "STOP" in mail.text
    if step != "thank_you":
        assert f'href="{LINK}"' in mail.html and LINK in mail.text


def test_nom_absent_et_html_echappe(conn, config):
    assert "Bonjour," in notify.render(conn, "welcome", "", config).text
    html = notify.render(conn, "welcome", "<script>alert(1)</script>", config).html
    assert "<script>" not in html


def test_aucune_obligation_d_ouverture_quotidienne(conn, config):
    text = " ".join(notify.render(conn, s, "A", config).text.lower() for s in STEPS)
    assert "chaque jour" not in text and "tous les jours" not in text


def test_message_individuel_sans_cc_ni_bcc(conn, config):
    mail = notify.render(conn, "welcome", "A", config)
    message = gmail_service.build_message(config, "a@example.com", mail.subject, mail.html, mail.text)
    assert message["To"] == "a@example.com" and message["Cc"] is None and message["Bcc"] is None
    types = [part.get_content_type() for part in message.walk()]
    assert {"text/plain", "text/html", "image/png"} <= set(types)
    assert "STOP" in message["List-Unsubscribe"]


def test_modele_modifiable_et_reinitialisable(conn, config):
    notify.save_template(conn, "welcome", "Salut {prenom}", "Titre", "A\n\nB", "OK")
    assert notify.render(conn, "welcome", "Awa", config).subject == "Salut Awa"
    notify.reset_template(conn, "welcome")
    assert "Bienvenue" in notify.get_template(conn, "welcome")["subject"]
    with pytest.raises(ValueError):
        notify.save_template(conn, "welcome", "", "T", "C", "B")


def test_configuration_gmail_absente(conn, smtp):
    with pytest.raises(gmail_service.ConfigError, match="GMAIL_ADDRESS"):
        gmail_service.check_connection(EmailConfig(), smtp)


def test_mot_de_passe_de_mauvaise_longueur():
    assert EmailConfig(address="a@gmail.com", app_password="court").errors()


def test_authentification_refusee(config, smtp):
    smtp.login_error = smtplib.SMTPAuthenticationError(535, b"5.7.8 Bad credentials")
    with pytest.raises(gmail_service.ConnectionFailed, match="535"):
        gmail_service.check_connection(config, smtp)


def test_secret_masque_et_enregistre_dans_env():
    save_env({"GMAIL_ADDRESS": "a@gmail.com", "GMAIL_APP_PASSWORD": "abcd efgh ijkl mnop"})
    save_env({"GMAIL_APP_PASSWORD": ""})  # vide = on conserve
    loaded = load_email_config()
    assert loaded.app_password == "abcdefghijklmnop"
    assert "abcdefgh" not in repr(loaded)
    assert settings.ENV_PATH.exists()
    with pytest.raises(ValueError):
        save_env({"REPLY_TO": "a@x.com\nGMAIL_ADDRESS=b@x.com"})


def test_envoi_test_uniquement_a_soi(conn, config, people, smtp):
    assert notify.send_test(conn, "welcome", "Flora", config, smtp) == "sender@gmail.com"
    assert [m["To"] for m in smtp.outbox] == ["sender@gmail.com"]
    assert smtp.outbox[0]["Subject"].startswith("[TEST]")
    assert conn.execute("SELECT COUNT(*) FROM deliveries").fetchone()[0] == 0
