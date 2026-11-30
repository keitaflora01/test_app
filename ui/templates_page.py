import streamlit as st

from config.email_config import load_email_config
from database.models import STEP_LABELS, STEPS
from services import notification_service as notify
from ui.common import database, done, header


def render() -> None:
    with database() as conn:
        header("Modèles de messages", "Personnalisez les huit e-mails et voyez le rendu avant l'envoi.")
        step = st.selectbox("Message", STEPS, format_func=STEP_LABELS.get)
        template = notify.get_template(conn, step)
        editor, preview = st.columns([5, 7])
        with editor:
            with st.form(f"tpl_{step}"):
                subject = st.text_input("Objet", template["subject"])
                headline = st.text_input("Titre principal", template["headline"])
                body = st.text_area("Message", template["body"], height=300)
                button = st.text_input("Texte du bouton", template["button"],
                                       help="Le remerciement n'affiche pas de bouton.")
                st.caption("Variables : {prenom} {jour} {duree} {jours_restants}. "
                           "Une ligne vide sépare deux paragraphes.")
                if st.form_submit_button("Enregistrer le modèle", type="primary"):
                    try:
                        notify.save_template(conn, step, subject, headline, body, button)
                        done("Modèle enregistré.")
                    except ValueError as exc:
                        st.error(str(exc))
            if st.button("Rétablir le texte d'origine"):
                notify.reset_template(conn, step)
                done("Texte d'origine rétabli.")
        with preview:
            name = st.text_input("Prénom pour l'aperçu", "Flora")
            mail = notify.render(conn, step, name, load_email_config(), preview=True)
            st.markdown(f"**Objet :** {mail.subject}")
            html_tab, text_tab = st.tabs(["Version HTML", "Version texte"])
            with html_tab:
                st.iframe(mail.html, height=760)
            with text_tab:
                st.code(mail.text, language=None, wrap_lines=True)
            st.caption("L'aperçu reflète la dernière version enregistrée.")
