from datetime import date

import pandas as pd
import streamlit as st

from config import settings
from config.email_config import load_email_config
from database.models import STEP_LABELS, STEPS
from modules import campaigns, testers
from services import notification_service as notify
from services import scheduler
from ui.common import database, done, header, local_time, tester_label


def _launch(conn) -> None:
    values = settings.get_all(conn)
    people = {r["id"]: r for r in testers.search(conn)
              if r["status"] != "Désinscrit" and not r["stop_requested"]}
    st.subheader("Lancer une campagne")
    if not people:
        st.info("Importez d'abord des testeurs depuis « Gestion des testeurs ».")
        return
    with st.form("launch"):
        name = st.text_input("Nom", "Test fermé KT Finance")
        default = date.fromisoformat(values["launch_date"]) if values["launch_date"] else date.today()
        start = st.date_input("Date de lancement", max(default, date.today()), min_value=date.today(),
                              format="DD/MM/YYYY")
        everyone = st.checkbox(f"Inclure les {len(people)} testeurs éligibles", True)
        chosen = st.multiselect("Sinon, choisir les participants", list(people),
                                format_func=lambda i: tester_label(people[i]))
        st.caption(f"{values['duration_days']} jours · rappel toutes les {values['frequency_hours']} h · "
                   f"envoi à {values['send_time']} ({values['timezone']}). Modifiable dans les paramètres "
                   "avant le lancement.")
        if st.form_submit_button("Lancer la campagne", type="primary"):
            try:
                campaigns.create(conn, name, start, list(people) if everyone else chosen)
                done("Campagne créée. L'accueil partira à la date et à l'heure prévues, "
                     "une fois le mode test désactivé.")
            except campaigns.CampaignError as exc:
                st.error(str(exc))


def _manage(conn, campaign) -> None:
    values = settings.get_all(conn)
    start = date.fromisoformat(campaign["start_date"])
    state = "Active" if campaign["state"] == "active" else "En pause"
    st.subheader(campaign["name"])
    st.write(f"**{state}** · début le {start:%d/%m/%Y} · {campaign['duration_days']} jours · "
             f"envoi à {campaign['send_time']} ({campaign['timezone']})")
    c1, c2, c3 = st.columns(3)
    if campaign["state"] == "active":
        if c1.button("Mettre en pause", width="stretch"):
            campaigns.set_state(conn, campaign["id"], "paused")
            done("Campagne en pause.")
    elif c1.button("Reprendre", width="stretch", type="primary"):
        campaigns.set_state(conn, campaign["id"], "active")
        done("Campagne reprise.")
    if c3.checkbox("Confirmer l'arrêt définitif"):
        if c2.button("Terminer la campagne", width="stretch"):
            campaigns.set_state(conn, campaign["id"], "finished")
            done("Campagne terminée : plus aucun envoi.")

    present = {m["id"] for m in campaigns.members(conn, campaign["id"])}
    others = {r["id"]: r for r in testers.search(conn)
              if r["id"] not in present and r["status"] != "Désinscrit" and not r["stop_requested"]}
    if others:
        with st.expander(f"Ajouter des retardataires ({len(others)} disponible(s))"):
            chosen = st.multiselect("Testeurs à ajouter", list(others),
                                    format_func=lambda i: tester_label(others[i]))
            everyone = st.checkbox("Les ajouter tous")
            if st.button("Ajouter à la campagne", disabled=not (chosen or everyone)):
                joined = max(campaigns.local_now(campaign).date(), start)
                n = campaigns.add_members(conn, campaign["id"], list(others) if everyone else chosen, joined)
                done(f"{n} participant(s) ajouté(s). Leur calendrier de 14 jours démarre le {joined:%d/%m/%Y}.")

    st.subheader("Envois dus")
    if not scheduler.is_alive(conn):
        st.warning("Le planificateur n'est pas détecté. Lancez `python run_scheduler.py` dans un second "
                   "terminal pour les envois automatiques.")
    jobs = campaigns.plan(conn, campaign)
    if jobs:
        st.dataframe(pd.DataFrame([{"Destinataire": j["tester"]["email"],
                                    "Message": STEP_LABELS[j["step"]]} for j in jobs]),
                     hide_index=True, width="stretch", height=250)
    else:
        st.caption("Rien à envoyer pour le moment.")
    quota = notify.sent_last_24h(conn)
    st.caption(f"{quota} / {values['daily_limit']} envois sur les dernières 24 h · "
               f"lot maximal : {values['batch_limit']}")
    if values["test_mode"] == "1":
        st.info("**Mode test actif** : aucun message de campagne ne part vers les testeurs. "
                "Vérifiez vos e-mails de test, puis désactivez-le dans les paramètres.")
    ready = bool(jobs) and values["test_mode"] != "1"
    confirm = st.checkbox("J'ai prévisualisé et testé les messages ; je confirme l'envoi collectif.",
                          disabled=not ready)
    if st.button("Envoyer les messages dus maintenant", type="primary", disabled=not (ready and confirm)):
        with st.spinner("Envoi individuel en cours, ne fermez pas la page..."):
            report = notify.run_due(conn)
        st.session_state["run_report"] = report
        st.rerun()
    report = st.session_state.get("run_report")
    if report:
        (st.error if report.errors else st.success)(report.message)
        for error in report.errors[:20]:
            st.text(error)


def _test_send(conn) -> None:
    st.subheader("M'envoyer un e-mail de test")
    config = load_email_config()
    st.caption(f"Destinataire unique : {config.address or 'configurez Gmail dans les paramètres'}")
    c1, c2 = st.columns(2)
    step = c1.selectbox("Modèle", STEPS, format_func=STEP_LABELS.get, key="test_step")
    name = c2.text_input("Prénom d'exemple", "Flora")
    if not settings.get(conn, "play_link"):
        st.caption("Sans lien Play enregistré, le bouton du test ouvre l'accueil de Google Play.")
    if st.button("Envoyer le test à moi-même"):
        try:
            with st.spinner("Envoi..."):
                address = notify.send_test(conn, step, name)
            st.success(f"Test envoyé à {address}. Vérifiez aussi le dossier Spam.")
        except Exception as exc:  # affiché tel quel : l'erreur SMTP doit être visible
            st.error(str(exc))


def _history(conn) -> None:
    st.subheader("Historique des tentatives")
    rows = conn.execute("SELECT * FROM send_attempts ORDER BY id DESC LIMIT 500").fetchall()
    if rows:
        labels = {"sent": "Envoyé", "failed": "Échec", "uncertain": "À vérifier"}
        st.dataframe(pd.DataFrame([{
            "Date": local_time(conn, r["created_at"]), "Destinataire": r["recipient"],
            "Message": STEP_LABELS.get(r["step"], r["step"]), "Résultat": labels[r["result"]],
            "Test": "Oui" if r["is_test"] else "", "Erreur SMTP": r["error"]} for r in rows]),
            hide_index=True, width="stretch")
    else:
        st.caption("Aucune tentative d'envoi.")
    pending = campaigns.uncertain(conn)
    if pending:
        st.warning("Envois bloqués à vérifier dans les « Messages envoyés » de Gmail. Rien n'est renvoyé "
                   "automatiquement. Un état « sending » pendant un envoi en cours est normal.")
        index = st.selectbox("Envoi à traiter", range(len(pending)),
                             format_func=lambda i: f"{pending[i]['email']} · "
                             f"{STEP_LABELS[pending[i]['step']]} · {pending[i]['state']}")
        item = pending[index]
        key = (item["campaign_id"], item["tester_id"], item["step"])
        c1, c2 = st.columns(2)
        if c1.button("Le message est bien parti", width="stretch"):
            campaigns.resolve(conn, *key, "sent")
            done("Marqué comme envoyé.")
        if c2.button("Il n'est pas parti : autoriser un nouvel essai", width="stretch"):
            campaigns.resolve(conn, *key, "retry")
            done("Nouvel essai autorisé.")


def render() -> None:
    with database() as conn:
        header("Campagnes e-mail", "Lancez, testez et contrôlez vos envois.")
        main, test, history = st.tabs(["Campagne", "E-mail de test", "Historique et erreurs"])
        with main:
            campaign = campaigns.current(conn)
            _manage(conn, campaign) if campaign else _launch(conn)
        with test:
            _test_send(conn)
        with history:
            _history(conn)
