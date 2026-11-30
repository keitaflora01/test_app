from datetime import date, time
from zoneinfo import available_timezones

import streamlit as st

from config import settings
from config.email_config import load_email_config, save_env
from database import db
from services import gmail_service
from ui.common import database, done, header


def _gmail() -> None:
    config = load_email_config()
    st.caption("Ces informations sont écrites dans le fichier local .env, jamais dans la base ni dans le code.")
    with st.form("gmail", clear_on_submit=False):
        address = st.text_input("Adresse Gmail d'expédition", config.address)
        password = st.text_input(
            "Mot de passe d'application Google (16 caractères)", "", type="password",
            placeholder="Déjà enregistré : laisser vide pour le conserver" if config.app_password else "")
        sender = st.text_input("Nom d'expéditeur", config.sender_name)
        reply = st.text_input("Adresse de réponse", config.reply_to)
        support = st.text_input("Adresse de support", config.support_email)
        if st.form_submit_button("Enregistrer la configuration Gmail", type="primary"):
            invalid = [v for v in (address, reply, support) if v and not settings.is_valid_email(v.strip())]
            if invalid:
                st.error(f"Adresse invalide : {', '.join(invalid)}")
            else:
                try:
                    save_env({"GMAIL_ADDRESS": address, "GMAIL_APP_PASSWORD": password,
                              "SENDER_NAME": sender, "REPLY_TO": reply, "SUPPORT_EMAIL": support})
                    done("Configuration enregistrée dans .env.")
                except (ValueError, OSError) as exc:
                    st.error(str(exc))
    if st.button("Tester la connexion à Gmail (sans envoyer d'e-mail)"):
        try:
            with st.spinner("Connexion..."):
                gmail_service.check_connection(load_email_config())
            st.success("Connexion et authentification réussies.")
        except (gmail_service.ConfigError, gmail_service.ConnectionFailed) as exc:
            st.error(str(exc))


def _campaign(conn) -> None:
    v = settings.get_all(conn)
    zones = sorted(available_timezones())
    with st.form("campaign_settings"):
        link = st.text_input("Lien d'inscription au test Google Play", v["play_link"],
                             placeholder="https://play.google.com/apps/testing/votre.package")
        c1, c2, c3 = st.columns(3)
        launch = c1.date_input("Date de lancement",
                               date.fromisoformat(v["launch_date"]) if v["launch_date"] else None,
                               format="DD/MM/YYYY")
        duration = c2.number_input("Durée (jours)", 1, 90, int(v["duration_days"]))
        frequency = c3.number_input("Fréquence des rappels (heures)", 24, 336, int(v["frequency_hours"]), 24)
        c1, c2, c3 = st.columns(3)
        last = c1.selectbox("Jour de la dernière relance", [12, 13],
                            index=1 if v["last_reminder_day"] == "13" else 0)
        send_time = c2.time_input("Heure d'envoi", time.fromisoformat(v["send_time"]), step=300)
        zone = c3.selectbox("Fuseau horaire", zones, index=zones.index(v["timezone"]))
        st.markdown("**Protection contre les abus**")
        c1, c2, c3 = st.columns(3)
        daily = c1.number_input("Limite sur 24 h", 1, 450, int(v["daily_limit"]))
        batch = c2.number_input("Maximum par lot", 1, 450, int(v["batch_limit"]))
        delay = c3.number_input("Pause entre deux e-mails (s)", 0, 120, int(v["delay_seconds"]))
        test_mode = st.toggle("Mode test (aucun envoi de campagne aux testeurs)", v["test_mode"] == "1")
        if st.form_submit_button("Enregistrer les paramètres", type="primary"):
            new = {"play_link": link.strip(), "launch_date": launch.isoformat() if launch else "",
                   "duration_days": str(duration), "frequency_hours": str(frequency),
                   "last_reminder_day": str(last), "send_time": send_time.strftime("%H:%M"),
                   "timezone": zone, "daily_limit": str(daily), "batch_limit": str(batch),
                   "delay_seconds": str(delay), "test_mode": "1" if test_mode else "0"}
            errors = settings.validate_settings(new)
            if errors:
                st.error(" ".join(errors))
            else:
                settings.set_many(conn, new)
                db.log(conn, "Paramètres modifiés", "Mode test " + ("activé" if test_mode else "désactivé"))
                done("Paramètres enregistrés.")
    st.caption("Durée, fréquence, heure et fuseau s'appliquent aux prochaines campagnes. Une campagne "
               "déjà lancée garde son calendrier. Le lien, les limites et le mode test s'appliquent aussitôt.")


def _data(conn) -> None:
    if st.button("Créer une sauvegarde maintenant", type="primary"):
        st.session_state["backup"] = str(db.backup(conn))
    path = st.session_state.get("backup")
    if path:
        from pathlib import Path
        file = Path(path)
        if file.exists():
            st.success(f"Sauvegarde créée et vérifiée : {file.name}")
            st.download_button("Télécharger la sauvegarde", file.read_bytes(), file.name)
    st.caption("Les sauvegardes sont dans database/backups/. Elles contiennent des données personnelles.")


def render() -> None:
    with database() as conn:
        header("Paramètres", "Gmail, Google Play, calendrier et sauvegardes.")
        campaign, gmail, data = st.tabs(["Campagne et envois", "Gmail", "Sauvegarde"])
        with campaign:
            _campaign(conn)
        with gmail:
            _gmail()
        with data:
            _data(conn)
