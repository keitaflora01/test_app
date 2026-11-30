"""Fixtures : base temporaire et faux serveur SMTP. Aucun e-mail réel n'est envoyé."""
import smtplib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import settings  # noqa: E402
from config.email_config import EmailConfig  # noqa: E402
from database import db  # noqa: E402
from modules import testers  # noqa: E402

LINK = "https://play.google.com/apps/testing/com.example.ktfinance"


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "ENV_PATH", tmp_path / ".env")
    monkeypatch.setenv("KT_DB_PATH", str(tmp_path / "test.db"))
    for key in ("GMAIL_ADDRESS", "GMAIL_APP_PASSWORD", "SENDER_NAME", "REPLY_TO", "SUPPORT_EMAIL"):
        monkeypatch.delenv(key, raising=False)


@pytest.fixture
def conn():
    connection = db.connect()
    settings.set_many(connection, {"play_link": LINK, "test_mode": "0", "delay_seconds": "0"})
    yield connection
    connection.close()


@pytest.fixture
def config():
    return EmailConfig(address="sender@gmail.com", app_password="a" * 16,
                       support_email="support@example.com")


@pytest.fixture
def people(conn):
    return [testers.add(conn, "Flora Test", "flora@example.com"),
            testers.add(conn, "Jean", "jean@example.com")]


class FakeSMTP:
    outbox: list = []
    failures: dict = {}
    login_error = None

    def __init__(self, host, port, timeout=None):
        self.host = host

    def starttls(self, context=None):
        assert context is not None

    def login(self, user, password):
        if FakeSMTP.login_error:
            raise FakeSMTP.login_error

    def send_message(self, message):
        error = FakeSMTP.failures.get(message["To"])
        if error:
            raise error
        FakeSMTP.outbox.append(message)

    def quit(self):
        pass


@pytest.fixture
def smtp():
    FakeSMTP.outbox, FakeSMTP.failures, FakeSMTP.login_error = [], {}, None
    return FakeSMTP


@pytest.fixture
def refused():
    return smtplib.SMTPDataError(554, b"Message refused")
