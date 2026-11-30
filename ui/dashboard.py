from html import escape

import pandas as pd
import plotly.express as px
import streamlit as st

from modules import analytics, campaigns, tracking
from ui.common import PALETTE, bar_h, cards, chart, database, header, local_time


def render() -> None:
    with database() as conn:
        header("Dashboard", "Vue d'ensemble de votre campagne de test KT Finance.")
        k = analytics.kpis(conn)
        campaign = campaigns.latest(conn)
        cards([
            ("Testeurs enregistrés", k["total"], "users"),
            ("Testeurs actifs", k["active"], "pulse"),
            ("Installations confirmées", k["installed"], "check"),
            ("En attente d'installation", k["pending"], "clock"),
            ("Testeurs avec un retour", k["with_feedback"], "chat"),
            ("E-mails envoyés", k["emails_sent"], "send"),
            ("E-mails échoués", k["emails_failed"], "alert", k["emails_failed"] > 0),
            ("Inscrits Play depuis 14 jours", f"{k['opted_in_14']} / {analytics.PLAY_MIN_TESTERS}", "target"),
        ])
        title = escape(campaign["name"]) if campaign else "Aucune campagne lancée"
        st.markdown(
            f'<div class="progress-panel"><div class="row"><span><b>{title}</b> · progression globale</span>'
            f'<b>{k["progress"]} %</b></div><div class="bar"><i style="width:{k["progress"]}%"></i></div></div>',
            unsafe_allow_html=True)
        st.caption(
            f"{k['opted_in']} inscription(s) au programme Play confirmée(s) manuellement. Les installations "
            "et participations sont déclaratives : l'application ne détecte rien sur les téléphones. "
            "Seule la Play Console fait foi pour la règle des 12 testeurs pendant 14 jours consécutifs "
            "(comptes personnels concernés).")

        left, right = st.columns(2)
        with left:
            chart("Répartition par statut", analytics.status_distribution(conn),
                  lambda f: px.pie(f, names="Statut", values="Testeurs", hole=.62,
                                   color_discrete_sequence=PALETTE), "Ajoutez ou importez des testeurs.")
        with right:
            chart("Évolution des e-mails", analytics.emails_by_day(conn),
                  lambda f: px.bar(f, x="Jour", y="E-mails", color="Résultat",
                                   color_discrete_map={"Envoyés": "#168052", "Échoués": "#B4432F",
                                                       "À vérifier": "#E0A100"}).update_xaxes(type="category"),
                  "Aucun e-mail de campagne envoyé pour le moment.")
        left, right = st.columns(2)
        with left:
            rows = tracking.rows(conn, campaign)
            frame = analytics.progress_distribution(rows, campaign["duration_days"]) if rows else pd.DataFrame()
            chart("Progression des 14 jours", frame,
                  lambda f: px.bar(f, x="Jour atteint", y="Testeurs", color_discrete_sequence=PALETTE),
                  "Lancez une campagne pour suivre la progression.")
        with right:
            chart("Retours reçus", analytics.feedback_by_class(conn),
                  lambda f: bar_h(f, "Retours", "Classification"), "Aucun retour enregistré.")
        chart("Participation des testeurs", analytics.funnel(conn),
              lambda f: bar_h(f, "Testeurs", "Étape"), "Aucune donnée.")

        st.subheader("Activités récentes")
        events = analytics.recent_activity(conn)
        if not events:
            st.info("Les événements apparaîtront ici. Commencez par la page « Gestion des testeurs ».")
        else:
            items = "".join(
                f"<div><time>{local_time(conn, e['created_at'])}</time><b>{escape(e['event'])}</b>"
                f"<span>{escape(e['detail'])}</span></div>" for e in events)
            st.markdown(f'<div class="activity">{items}</div>', unsafe_allow_html=True)
