"""Envoi SMTP via Gmail (STARTTLS + mot de passe d'application)."""
from __future__ import annotations

import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr, make_msgid

from config import settings
from config.email_config import EmailConfig


class ConfigError(Exception):
    """Configuration Gmail incomplète ou invalide."""


class ConnectionFailed(Exception):
    """Connexion ou authentification impossible : rien n'a été envoyé."""


class SendFailed(Exception):
    """Le serveur a refusé le message : il n'est pas parti."""


class SendUncertain(Exception):
    """Coupure pendant l'envoi : le message est peut-être parti."""


def _detail(exc: Exception) -> str:
    code = getattr(exc, "smtp_code", None)
    raw = getattr(exc, "smtp_error", None)
    if code:
        text = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)
        return f"SMTP {code} : {text}"[:500]
    return f"{type(exc).__name__} : {exc}"[:500]


def build_message(config: EmailConfig, recipient: str, subject: str, html: str, text: str) -> EmailMessage:
    """Un message = un seul destinataire. Ni CC ni BCC."""
    if not settings.is_valid_email(recipient):
        raise SendFailed("Destinataire invalide.")
    message = EmailMessage()
    message["From"] = formataddr((config.sender_name, config.address))
    message["To"] = recipient
    message["Reply-To"] = config.effective_reply_to
    message["Subject"] = " ".join(subject.split())
    message["Message-ID"] = make_msgid(domain=config.address.split("@")[-1] or "localhost")
    message["List-Unsubscribe"] = f"<mailto:{config.effective_reply_to}?subject=STOP>"
    message.set_content(text)
    message.add_alternative(html, subtype="html")
    if "cid:ktlogo" in html and settings.LOGO_PATH.exists():
        message.get_payload()[1].add_related(
            settings.LOGO_PATH.read_bytes(), maintype="image", subtype="png",
            cid="<ktlogo>", filename="kt-finance.png", disposition="inline",
        )
    return message


class GmailSender:
    """Gestionnaire de contexte : une connexion pour un lot de messages."""

    def __init__(self, config: EmailConfig, smtp_factory=smtplib.SMTP):
        self.config = config
        self.smtp_factory = smtp_factory
        self.server = None

    def __enter__(self):
        problems = self.config.errors()
        if problems:
            raise ConfigError(" ".join(problems))
        try:
            self.server = self.smtp_factory(self.config.host, self.config.port, timeout=30)
            self.server.starttls(context=ssl.create_default_context())
            # Une seule méthode (AUTH PLAIN) : smtplib.login() en essaie une seconde après un
            # refus, et si Gmail coupe alors la connexion, le vrai code 535 est masqué.
            self.server.ehlo()
            self.server.user, self.server.password = self.config.address, self.config.app_password
            self.server.auth("PLAIN", self.server.auth_plain)
        except smtplib.SMTPAuthenticationError as exc:
            self._close()
            raise ConnectionFailed(
                "Gmail a refusé l'authentification. Vérifiez l'adresse et le mot de passe "
                f"d'application. {_detail(exc)}") from None
        except (smtplib.SMTPException, OSError) as exc:
            self._close()
            raise ConnectionFailed(f"Connexion à Gmail impossible. {_detail(exc)}") from None
        return self

    def __exit__(self, *_):
        self._close()

    def _close(self):
        if self.server is not None:
            try:
                self.server.quit()
            except (smtplib.SMTPException, OSError):
                pass
            self.server = None

    def send(self, recipient: str, subject: str, html: str, text: str) -> None:
        message = build_message(self.config, recipient, subject, html, text)
        if self.server is None:
            raise SendFailed("Connexion SMTP fermée.")
        try:
            self.server.send_message(message)
        except (smtplib.SMTPRecipientsRefused,) as exc:
            codes = "; ".join(f"{c} {m!r}" for c, m in exc.recipients.values())
            raise SendFailed(f"Destinataire refusé : {codes}"[:500]) from None
        except (smtplib.SMTPResponseException,) as exc:
            raise SendFailed(_detail(exc)) from None
        except (smtplib.SMTPServerDisconnected, OSError) as exc:
            self.server = None
            raise SendUncertain(_detail(exc)) from None
        except smtplib.SMTPException as exc:
            raise SendFailed(_detail(exc)) from None


def check_connection(config: EmailConfig, smtp_factory=smtplib.SMTP) -> None:
    with GmailSender(config, smtp_factory):
        pass
    