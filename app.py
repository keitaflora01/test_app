"""KT Finance Tester Manager — point d'entrée :  streamlit run app.py"""
import streamlit as st

from config import settings
from modules import campaigns
from services import scheduler
from ui import (campaigns_page, dashboard, reports_page, settings_page, templates_page, testers_page,
                tracking_page)
from ui.common import database, load_css, logo_uri

st.set_page_config(page_title="KT Finance Tester Manager", layout="wide",
                   page_icon=str(settings.LOGO_PATH) if settings.LOGO_PATH.exists() else None)
load_css()

PAGES = [
    (dashboard.render, "Dashboard", ":material/dashboard:", "dashboard"),
    (testers_page.render, "Gestion des testeurs", ":material/group:", "testeurs"),
    (campaigns_page.render, "Campagnes e-mail", ":material/send:", "campagnes"),
    (templates_page.render, "Modèles de messages", ":material/mail:", "modeles"),
    (tracking_page.render, "Suivi des 14 jours", ":material/calendar_month:", "suivi"),
    (reports_page.render, "Rapports et statistiques", ":material/bar_chart:", "rapports"),
    (settings_page.render, "Paramètres", ":material/settings:", "parametres"),
]
pages = [st.Page(fn, title=title, icon=icon, url_path=url, default=url == "dashboard")
         for fn, title, icon, url in PAGES]
navigation = st.navigation(pages, position="hidden")

with st.sidebar:
    st.markdown(f'<div class="brand"><img src="{logo_uri()}" alt="KT Finance"><div><b>KT Finance</b>'
                '<span>Tester Manager</span></div></div>', unsafe_allow_html=True)
    for page in pages:
        st.page_link(page)
    with database() as conn:
        campaign = campaigns.current(conn)
        state = "aucune" if not campaign else ("active" if campaign["state"] == "active" else "en pause")
        test = "activé" if settings.get(conn, "test_mode") == "1" else "désactivé"
        beat = "en marche" if scheduler.is_alive(conn) else "arrêté"
    st.markdown(f'<div class="side-state">Campagne : <b>{state}</b><br>Mode test : <b>{test}</b>'
                f'<br>Planificateur : <b>{beat}</b></div>', unsafe_allow_html=True)

navigation.run()
