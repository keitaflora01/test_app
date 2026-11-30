from datetime import date

import pandas as pd
import streamlit as st

from database.models import STATUSES
from modules import testers
from services import csv_service
from ui.common import database, done, header, tester_label


def _table(rows: list[dict]) -> None:
    if not rows:
        st.info("Aucun testeur à afficher.")
        return
    frame = pd.DataFrame([{
        "Nom": r["name"] or "—", "E-mail": r["email"], "Statut": r["status"],
        "Inscription Play": r["play_opt_in_date"] or "—",
        "Installation": r["install_confirmed_date"] or "—",
        "Retours": r["feedback_count"],
        "Messages": "Arrêtés" if r["stop_requested"] or r["status"] == "Désinscrit"
        else "En pause" if r["paused"] else "Sans relances" if not r["reminders_enabled"] else "Actifs",
    } for r in rows])
    st.dataframe(frame, hide_index=True, width="stretch", height=430)


def _edit(conn, rows: list[dict]) -> None:
    if not rows:
        st.info("Aucun testeur à modifier.")
        return
    by_id = {r["id"]: r for r in rows}
    tester_id = st.selectbox("Testeur", list(by_id), format_func=lambda i: tester_label(by_id[i]))
    row = by_id[tester_id]
    with st.form(f"edit_{tester_id}"):
        c1, c2 = st.columns(2)
        name = c1.text_input("Nom", row["name"])
        email = c2.text_input("E-mail", row["email"])
        status = st.selectbox("Statut", STATUSES, index=STATUSES.index(row["status"]))
        c1, c2, c3 = st.columns(3)
        paused = c1.checkbox("En pause", bool(row["paused"]), help="Suspend tous les messages de campagne.")
        reminders = c2.checkbox("Relances activées", bool(row["reminders_enabled"]))
        stop = c3.checkbox("A demandé l'arrêt des messages", bool(row["stop_requested"]),
                           help="À cocher dès réception d'une réponse « STOP ».")
        c1, c2 = st.columns(2)
        opt_in = c1.date_input(
            "Date d'inscription au programme Google Play (confirmée)",
            date.fromisoformat(row["play_opt_in_date"]) if row["play_opt_in_date"] else None,
            max_value=date.today(), format="DD/MM/YYYY")
        install = c2.date_input(
            "Date d'installation confirmée",
            date.fromisoformat(row["install_confirmed_date"]) if row["install_confirmed_date"] else None,
            max_value=date.today(), format="DD/MM/YYYY")
        sources = ["", "Confirmé par le testeur", "Enregistré par l'administrateur"]
        source = st.selectbox("Source de la confirmation d'installation", sources,
                              index=sources.index(row["install_source"]) if row["install_source"] in sources else 0)
        notes = st.text_area("Notes", row["notes"], max_chars=2000)
        if st.form_submit_button("Enregistrer", type="primary"):
            if install and not source:
                st.error("Indiquez la source de la confirmation d'installation.")
            else:
                try:
                    testers.update(conn, tester_id, name=name, email=email, status=status, paused=paused,
                                   reminders_enabled=reminders, stop_requested=stop, play_opt_in_date=opt_in,
                                   install_confirmed_date=install,
                                   install_source=source if install else "", notes=notes)
                    done("Fiche mise à jour.")
                except testers.ValidationError as exc:
                    st.error(str(exc))
    with st.expander("Supprimer définitivement ce testeur"):
        st.warning("La fiche, ses retours et son suivi seront effacés. Les sauvegardes antérieures "
                   "la contiennent encore.")
        if st.checkbox("Je confirme la suppression", key=f"confirm_{tester_id}"):
            if st.button("Supprimer", key=f"delete_{tester_id}"):
                testers.delete(conn, tester_id)
                done("Testeur supprimé.")


def _bulk(conn) -> None:
    st.write("Pour traiter plusieurs confirmations d'un coup, par exemple après vérification des réponses reçues.")
    everyone = {r["id"]: r for r in testers.search(conn)}
    chosen = st.multiselect("Testeurs", list(everyone), format_func=lambda i: tester_label(everyone[i]))
    when = st.date_input("Date de confirmation", date.today(), max_value=date.today(), format="DD/MM/YYYY")
    c1, c2 = st.columns(2)
    if c1.button("Confirmer l'inscription au programme Play", disabled=not chosen, width="stretch"):
        done(f"{testers.confirm_opt_in(conn, chosen, when)} inscription(s) enregistrée(s).")
    if c2.button("Confirmer l'installation (par l'administrateur)", disabled=not chosen, width="stretch"):
        for tester_id in chosen:
            testers.confirm_installation(conn, tester_id, when, "Enregistré par l'administrateur")
        done(f"{len(chosen)} installation(s) enregistrée(s).")


def _import_export(conn) -> None:
    st.markdown("**Importer un CSV** : colonnes `name,email`, ou simplement une adresse par ligne.")
    upload = st.file_uploader("Fichier CSV", type=["csv", "txt"])
    if upload and st.button("Lancer l'import", type="primary"):
        try:
            st.session_state["import_report"] = csv_service.import_csv(conn, upload.getvalue())
        except testers.ValidationError as exc:
            st.error(str(exc))
        else:
            st.rerun()
    report = st.session_state.get("import_report")
    if report:
        st.success(f"{report.imported} contact(s) importé(s).")
        if report.duplicates:
            with st.expander(f"{len(report.duplicates)} doublon(s) ignoré(s)"):
                st.text("\n".join(report.duplicates))
        if report.errors:
            st.error(f"{len(report.errors)} erreur(s)")
            st.text("\n".join(report.errors[:100]))
    st.divider()
    st.download_button("Exporter les testeurs (CSV)", csv_service.export_testers(conn),
                       "testeurs_kt_finance_export.csv", "text/csv")
    st.caption("Ce fichier contient des données personnelles : ne le partagez pas.")


def render() -> None:
    with database() as conn:
        header("Gestion des testeurs", "Ajoutez, suivez et mettez à jour les participants.")
        listing, add, edit, bulk, io_tab = st.tabs(
            ["Liste", "Ajouter", "Modifier ou supprimer", "Confirmations groupées", "Import et export"])
        with listing:
            c1, c2 = st.columns([2, 1])
            text = c1.text_input("Rechercher par nom ou e-mail")
            status = c2.selectbox("Filtrer par statut", ["Tous", *STATUSES])
            rows = testers.search(conn, text, None if status == "Tous" else status)
            st.caption(f"{len(rows)} testeur(s)")
            _table(rows)
        with add:
            with st.form("add_tester", clear_on_submit=True):
                name = st.text_input("Nom (facultatif, sert à personnaliser les e-mails)")
                email = st.text_input("Adresse e-mail")
                status = st.selectbox("Statut", STATUSES)
                if st.form_submit_button("Ajouter le testeur", type="primary"):
                    try:
                        testers.add(conn, name, email, status)
                        done("Testeur ajouté.")
                    except testers.ValidationError as exc:
                        st.error(str(exc))
        with edit:
            _edit(conn, testers.search(conn))
        with bulk:
            _bulk(conn)
        with io_tab:
            _import_export(conn)
