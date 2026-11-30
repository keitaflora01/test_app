"""Configuration Gmail : les secrets vivent uniquement dans le fichier .env."""
from __future__ import annotations

import os
from dataclasses import dataclass, field

from dotenv import dotenv_values, set_key

from config import settings

SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 587

ENV_KEYS = ("GMAIL_ADDRESS", "GMAIL_APP_PASSWORD", "SENDER_NAME", "REPLY_TO", "SUPPORT_EMAIL")


@dataclass
class EmailConfig:
    address: str = ""
    app_password: str = field(default="", repr=False)  # jamais affiché dans les journaux
    sender_name: str = "L'équipe KT Finance"
    reply_to: str = ""
    support_email: str = ""
    host: str = SMTP_HOST
    port: int = SMTP_PORT

    def errors(self) -> list[str]:
        problems = []
        if not settings.is_valid_email(self.address):
            problems.append("Adresse Gmail d'expédition absente ou invalide (GMAIL_ADDRESS).")
        if not self.app_password:
            problems.append("Mot de passe d'application absent (GMAIL_APP_PASSWORD).")
        elif len(self.app_password) != 16:
            problems.append("Le mot de passe d'application Google doit contenir 16 caractères.")
        for label, value in (("de réponse", self.reply_to), ("de support", self.support_email)):
            if value and not settings.is_valid_email(value):
                problems.append(f"Adresse {label} invalide.")
        return problems

    @property
    def effective_reply_to(self) -> str:
        return self.reply_to or self.address

    @property
    def effective_support(self) -> str:
        return self.support_email or self.effective_reply_to


def load_email_config() -> EmailConfig:
    file_values = dotenv_values(settings.ENV_PATH) if settings.ENV_PATH.exists() else {}

    def read(key: str, default: str = "") -> str:
        return (file_values.get(key) or os.getenv(key) or default).strip()

    return EmailConfig(
        address=read("GMAIL_ADDRESS"),
        app_password="".join(read("GMAIL_APP_PASSWORD").split()),
        sender_name=read("SENDER_NAME", "L'équipe KT Finance"),
        reply_to=read("REPLY_TO"),
        support_email=read("SUPPORT_EMAIL"),
    )


def save_env(values: dict[str, str]) -> None:
    """Écrit les valeurs dans .env. Un mot de passe vide ne remplace pas l'existant."""
    path = settings.ENV_PATH
    path.touch(exist_ok=True)
    for key, value in values.items():
        if key not in ENV_KEYS:
            raise ValueError(f"Clé non autorisée : {key}")
        value = (value or "").strip()
        if "\n" in value or "\r" in value:
            raise ValueError("Les retours à la ligne sont interdits.")
        if key == "GMAIL_APP_PASSWORD":
            value = "".join(value.split())  
            if not value:
                continue
        set_key(str(path), key, value)
        os.environ[key] = value
    try:
        path.chmod(0o600)
    except OSError:
        pass
