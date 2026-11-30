from datetime import date

import pandas as pd
import streamlit as st

from database import db
from database.models import FEEDBACK_CLASSES, FEEDBACK_TYPES
from modules import campaigns, feedback, testers, tracking
from services import csv_service
from ui.common import database, done, header, tester_label


def _individual(conn, campaign) -> None:
    rows = tracking.rows(conn, campaign)
    text = st.text_input("Rechercher un participant")
    shown = [r for r in rows if text.lower() in (r["name"] + " " + r["email"]).lower()]
    frame = pd.DataFrame([{
        "Nom": r["name"] or "—", "E-mail": r["email"],
        "Entrée campagne": date.fromisoformat(r["joined_date"]).strftime("%d/%m/%Y"),
        "Inscription Play": date.fromisoformat(r["play_opt_in_date"]).strftime("%d/%m/%Y")
        if r["play_opt_in_date"] else "Non confirmée",
        "Jours inscrits Play": "—" if r["play_days"] is None else str(r["play_days"]),
        "Installation": "Confirmée" if r["install_confirmed_date"] else "En attente",
        "Rappels": r["reminders"], "Jours": r["elapsed"], "Progression": r["progress"],
        "Retours": r["feedback_count"], "Participations notées": r["checkins"],
        "Participation": r["participation"],
    } for r in shown])
    st.dataframe(frame, hide_index=True, width="stretch", height=470, column_config={
        "Progression": st.column_config.ProgressColumn("Progression", min_value=0, max_value=100,
                                                       format="%d%%")})
    st.caption("« Jours » compte depuis l'entrée dans la campagne de messages. « Jours inscrits Play » "
               "compte depuis la date Google Play que vous avez confirmée. Ces deux dates sont distinctes.")
    st.download_button("Exporter le suivi (CSV)", csv_service.to_csv(rows), "suivi_14_jours.csv", "text/csv")
    st.info("Pour corriger les informations d'un testeur (dates, statut, pause), utilisez "
            "« Gestion des testeurs ». La date d'entrée dans la campagne se corrige ci-dessous.")
    if rows:
        with st.expander("Corriger une date d'entrée dans la campagne"):
            by_id = {r["id"]: r for r in rows}
            tester_id = st.selectbox("Participant", list(by_id), key="join_who",
                                     format_func=lambda i: tester_label(by_id[i]))
            new = st.date_input("Date d'entrée", date.fromisoformat(by_id[tester_id]["joined_date"]),
                                key=f"join_{tester_id}", format="DD/MM/YYYY")
            if st.button("Enregistrer la date"):
                with conn:
                    conn.execute("UPDATE members SET joined_date=? WHERE campaign_id=? AND tester_id=?",
                                 (new.isoformat(), campaign["id"], tester_id))
                db.log(conn, "Suivi modifié", f"{by_id[tester_id]['email']} : entrée au {new}")
                done("Date corrigée. Les messages déjà envoyés ne seront pas renvoyés.")


def _calendar(campaign) -> None:
    boxes = "".join(
        f'<div class="day {d["state"]}"><small>{d["date"]:%d/%m/%Y}</small><strong>Jour {d["day"]}</strong>'
        + (f'<br><em>{d["label"]}</em>' if d["label"] else "") + "</div>"
        for d in tracking.calendar(campaign))
    st.markdown(f'<div class="calendar">{boxes}</div>', unsafe_allow_html=True)
    st.caption("Calendrier de la cohorte entrée au lancement. Les retardataires ont leur propre décalage.")


def _record(conn) -> None:
    people = {r["id"]: r for r in testers.search(conn)}
    if not people:
        st.info("Aucun testeur.")
        return
    left, right = st.columns([3, 2])
    with left:
        st.markdown("**Enregistrer un retour reçu**")
        with st.form("feedback", clear_on_submit=True):
            who = st.selectbox("Testeur", list(people), format_func=lambda i: tester_label(people[i]))
            c1, c2 = st.columns(2)
            kind = c1.selectbox("Nature", FEEDBACK_TYPES)
            classification = c2.selectbox("Classification", FEEDBACK_CLASSES)
            message = st.text_area("Contenu du retour", max_chars=5000, height=150)
            received = st.date_input("Reçu le", date.today(), max_value=date.today(), format="DD/MM/YYYY")
            if st.form_submit_button("Enregistrer le retour", type="primary"):
                try:
                    feedback.add(conn, who, kind, classification, message, received)
                    done("Retour enregistré.")
                except testers.ValidationError as exc:
                    st.error(str(exc))
    with right:
        st.markdown("**Noter une participation**")
        with st.form("checkin", clear_on_submit=True):
            who = st.selectbox("Participant", list(people), format_func=lambda i: tester_label(people[i]))
            day = st.date_input("Jour", date.today(), max_value=date.today(), format="DD/MM/YYYY")
            note = st.text_input("Note", placeholder="Ex. : a signalé avoir testé les rapports")
            if st.form_submit_button("Noter"):
                tracking.add_checkin(conn, who, day, note)
                done("Participation notée.")
        st.caption("Facultatif et déclaratif. Google n'impose pas d'ouvrir l'application chaque jour.")


def _feedback_list(conn) -> None:
    items = feedback.listing(conn)
    if not items:
        st.info("Aucun retour enregistré.")
        return
    chosen = st.multiselect("Filtrer par classification", FEEDBACK_CLASSES)
    items = [i for i in items if not chosen or i["classification"] in chosen]
    st.dataframe(pd.DataFrame([{
        "N°": i["id"], "Reçu le": i["received_date"], "Testeur": i["name"] or i["email"],
        "Nature": i["kind"], "Classification": i["classification"], "Message": i["message"],
        "Traité": bool(i["handled"])} for i in items]), hide_index=True, width="stretch")
    st.download_button("Exporter les retours (CSV)", csv_service.to_csv(items), "retours.csv", "text/csv")
    if items:
        by_id = {i["id"]: i for i in items}
        fid = st.selectbox("Retour à mettre à jour", list(by_id),
                           format_func=lambda i: f"N°{i} · {by_id[i]['message'][:60]}")
        c1, c2, c3 = st.columns(3)
        if c1.button("Basculer traité / à traiter", width="stretch"):
            feedback.set_handled(conn, fid, not by_id[fid]["handled"])
            done("Retour mis à jour.")
        if c3.checkbox("Confirmer la suppression", key=f"fb_{fid}") and c2.button("Supprimer", width="stretch"):
            feedback.delete(conn, fid)
            done("Retour supprimé.")


def render() -> None:
    with database() as conn:
        header("Suivi des 14 jours", "La participation de chaque testeur, jour après jour.")
        campaign = campaigns.latest(conn)
        follow, cal, record, listing = st.tabs(
            ["Suivi individuel", "Calendrier", "Saisir un retour", "Tous les retours"])
        with follow:
            _individual(conn, campaign) if campaign else st.info("Lancez d'abord une campagne.")
        with cal:
            _calendar(campaign) if campaign else st.info("Lancez d'abord une campagne.")
        with record:
            _record(conn)
        with listing:
            _feedback_list(conn)
