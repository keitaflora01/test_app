import smtplib, ssl, base64
from config.email_config import load_email_config

c = load_email_config()
jeton = base64.b64encode(f"\0{c.address}\0{c.app_password}".encode()).decode()

try:
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30, context=ssl.create_default_context()) as s:
        s.ehlo()
        code, reponse = s.docmd("AUTH", "PLAIN " + jeton)
        texte = reponse.decode(errors="replace").replace(c.address, "[adresse]")
        print("Code :", code)
        print("Réponse :", texte if code != 334 else "(demande supplémentaire)")
except Exception as e:
    print("Coupure ou erreur :", type(e).__name__)
