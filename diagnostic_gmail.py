import smtplib, ssl
from config.email_config import load_email_config

c = load_email_config()
p = c.app_password
print("Format du mot de passe correct :", len(p) == 16 and p.isascii() and p.isalpha() and p.islower())
print("Adresse en @gmail.com :", c.address.lower().endswith("@gmail.com"))

for port in (587, 465):
    print(f"\n--- Port {port} ---")
    etape, s = "connexion", None
    try:
        ctx = ssl.create_default_context()
        if port == 465:
            s = smtplib.SMTP_SSL("smtp.gmail.com", port, timeout=30, context=ctx)
        else:
            s = smtplib.SMTP("smtp.gmail.com", port, timeout=30)
            etape = "chiffrement"
            s.starttls(context=ctx)
        etape = "salutation"
        s.ehlo()
        etape = "identification"
        s.login(c.address, p)
        print("SUCCES : connexion et identification OK")
    except Exception as e:
        print(f"ECHEC à l'étape « {etape} » : {type(e).__name__} : {str(e).replace(c.address or chr(0), '[adresse]')}")
    finally:
        if s:
            s.close()
