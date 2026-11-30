import pandas as pd
import plotly.express as px
import streamlit as st

from modules import analytics, campaigns, feedback, tracking
from services import csv_service
from ui.common import PALETTE, bar_h, chart, database, header


def render() -> None:
    with database() as conn:
        header("Rapports et statistiques", "Analysez la campagne et exportez vos données.")
        k = analytics.kpis(conn)
        attempts = k["emails_sent"] + k["emails_failed"]

        def rate(part, whole):
            return f"{round(100 * part / whole)} %" if whole else "—"

        summary = pd.DataFrame([
            ("Testeurs enregistrés", str(k["total"])),
            ("Inscriptions Play confirmées", f"{k['opted_in']} ({rate(k['opted_in'], k['total'])})"),
            ("Inscrits Play depuis au moins 14 jours", str(k["opted_in_14"])),
            ("Installations confirmées", f"{k['installed']} ({rate(k['installed'], k['total'])})"),
            ("Testeurs ayant donné un retour", f"{k['with_feedback']} ({rate(k['with_feedback'], k['total'])})"),
            ("Réussite des envois (hors envois à vérifier)", rate(k["emails_sent"], attempts)),
            ("Progression globale", f"{k['progress']} %"),
        ], columns=["Indicateur", "Valeur"])
        st.dataframe(summary, hide_index=True, width="stretch")

        left, right = st.columns(2)
        with left:
            chart("Entonnoir de participation", analytics.funnel(conn),
                  lambda f: bar_h(f, "Testeurs", "Étape"), "Aucune donnée.")
        with right:
            chart("Retours par classification", analytics.feedback_by_class(conn),
                  lambda f: bar_h(f, "Retours", "Classification"), "Aucun retour.")
        chart("Participations signalées par jour", analytics.checkins_by_day(conn),
              lambda f: px.line(f, x="Jour", y="Participations signalées", markers=True,
                                color_discrete_sequence=PALETTE).update_xaxes(type="category"),
              "Aucune participation notée.")
        chart("Évolution des e-mails", analytics.emails_by_day(conn),
              lambda f: px.bar(f, x="Jour", y="E-mails", color="Résultat",
                               color_discrete_sequence=PALETTE).update_xaxes(type="category"),
              "Aucun e-mail de campagne.")

        st.subheader("Exports")
        history = [dict(r) for r in conn.execute("SELECT * FROM activity_log ORDER BY id DESC")]
        sends = [dict(r) for r in conn.execute("SELECT * FROM send_attempts ORDER BY id DESC")]
        exports = [
            ("Synthèse", summary.to_dict("records"), "synthese.csv"),
            ("Testeurs", None, "testeurs.csv"),
            ("Suivi", tracking.rows(conn, campaigns.latest(conn)), "suivi.csv"),
            ("Retours", feedback.listing(conn), "retours.csv"),
            ("E-mails", sends, "emails.csv"),
            ("Journal", history, "journal.csv"),
        ]
        columns = st.columns(len(exports))
        for column, (label, rows, filename) in zip(columns, exports):
            data = csv_service.export_testers(conn) if rows is None else csv_service.to_csv(rows)
            column.download_button(label, data, filename, "text/csv", width="stretch")
        st.subheader("Journal des opérations")
        if history:
            st.dataframe(pd.DataFrame(history[:300])[["created_at", "event", "detail"]].rename(
                columns={"created_at": "Date (UTC)", "event": "Événement", "detail": "Détail"}),
                hide_index=True, width="stretch")
        else:
            st.caption("Journal vide.")
