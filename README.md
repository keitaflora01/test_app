# KT Finance Tester Manager

## 1. Présentation

Application locale pour gérer les testeurs de **KT Finance** (application Android de gestion financière) pendant un test fermé Google Play, et automatiser les e-mails envoyés avec Gmail.

**Règle Google à connaître.** Les comptes développeur personnels créés après le 13 novembre 2023 doivent avoir au moins **12 testeurs inscrits sans interruption pendant les 14 derniers jours** au moment de demander l'accès à la production ([aide Play Console](https://support.google.com/googleplay/android-developer/answer/14151465)). Google ne demande pas ici une ouverture quotidienne : les rappels servent à obtenir des tests réels et des retours. Remplir la condition des testeurs permet de **demander** l'accès ; Google examine ensuite la demande.

**Ce que l'application ne fait pas.** Elle ne détecte ni l'inscription au programme, ni l'installation, ni l'ouverture sur Android. Ces informations sont saisies à la main. Elle ne lit pas non plus votre boîte Gmail : les réponses, les « STOP » et les e-mails revenus en erreur (adresse inexistante) sont à traiter par vous. « Envoyé » signifie « accepté par Gmail », pas « reçu ».

## 2. Fonctionnalités

- Dashboard : 8 indicateurs, progression globale, 5 graphiques, activités récentes.
- Testeurs : ajout, modification, suppression, pause, arrêt des relances, recherche, filtre, confirmations groupées, import et export CSV.
- Campagnes : accueil (J0), relances J2, J4, J6, J8, J10, J12 (ou J13), remerciement (J14) ; retardataires avec leur propre calendrier ; pause et reprise.
- 8 modèles HTML responsives avec version texte, modifiables et prévisualisables.
- Suivi individuel, calendrier, participations déclarées, retours classés.
- Rapports, exports CSV, journal des opérations, sauvegarde SQLite vérifiée.

### Règles d'envoi

| Règle | Comportement |
|---|---|
| Doublons | Une seule ligne possible par campagne, testeur et message (verrou SQLite). Une seule campagne ouverte à la fois. Une **nouvelle** campagne renvoie la série. |
| Ordinateur éteint | Pas de rafale au retour : seule la relance la plus récente part. |
| Cadence | Au moins 20 h entre deux messages à la même personne. |
| Désinscrit, STOP, en pause | Aucun message de campagne. |
| Relances désactivées ou statut Inactif | Plus de relances ; l'accueil et le remerciement restent possibles (utilisez STOP ou Pause pour tout bloquer). |
| Fin | Plus de relance à partir du jour 14 ; remerciement aux personnes ayant reçu l'accueil, puis clôture automatique. |
| Refus SMTP | 3 essais au maximum, chacun journalisé. |
| Coupure pendant un envoi | État « à vérifier » : **jamais** renvoyé automatiquement. Consultez « Messages envoyés » dans Gmail, puis tranchez dans « Historique et erreurs ». |
| Limites | Par défaut 150 envois sur 24 h, 100 par lot, 3 s entre deux e-mails. |
| Confidentialité | Un e-mail par destinataire, sans CC ni BCC. |

## 3. Architecture

```
app.py                  Point d'entrée Streamlit
run_scheduler.py        Planificateur (processus séparé)
config/                 settings.py, email_config.py
database/               db.py, models.py, backups/
modules/                testers, campaigns, tracking, feedback, analytics
services/               gmail_service, notification_service, default_templates, scheduler, csv_service
ui/                     Une page par fichier, plus common.py
templates/emails/       _base, _features, welcome, reminder, thank_you
assets/                 css/style.css, images/logo.png
tests/                  Tests automatisés (faux serveur SMTP)
data/                   Base SQLite et liste de testeurs (privées, ignorées par Git)
```

L'interface appelle `modules/` et `services/` ; la logique métier ne dépend pas de Streamlit.

## 4. Prérequis

Python 3.11 ou plus récent, un navigateur, une connexion Internet, un compte Gmail et le lien d'inscription à votre test fermé.

## 5. Installer Python

**Ubuntu / Linux**
```bash
sudo apt update && sudo apt install python3 python3-venv python3-pip
python3 --version
```
Si la version est inférieure à 3.11, installez une version plus récente (Ubuntu 24.04 fournit Python 3.12).

**Windows** : installez Python depuis https://www.python.org/downloads/ en cochant « Add python.exe to PATH », puis vérifiez avec `py --version`.

## 6 et 7. Environnement virtuel et dépendances

Placez-vous dans le dossier `KT_Finance_Tester_Manager`.

**Linux**
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

**Windows (PowerShell)**
```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```
Si PowerShell bloque l'activation : `Set-ExecutionPolicy -Scope Process RemoteSigned`.

## 8. Configurer Gmail

La connexion utilise SMTP (`smtp.gmail.com:587`, STARTTLS) avec un **mot de passe d'application**. OAuth2 n'est pas implémenté.

1. Activez la validation en deux étapes sur votre compte Google.
2. Ouvrez https://myaccount.google.com/apppasswords et créez un mot de passe nommé « KT Tester Manager ».
3. Copiez les 16 caractères.

L'option peut être absente sur certains comptes (Protection avancée, restrictions Google Workspace). Changer le mot de passe du compte révoque les mots de passe d'application.

Gmail a ses propres quotas, susceptibles de changer (souvent donnés à 500 destinataires par 24 h pour un compte personnel). Rester dessous ne garantit pas l'absence de classement en spam.

## 9. Fichier `.env`

Remplissez-le à la main ou depuis **Paramètres → Gmail** :

```ini
GMAIL_ADDRESS=votre.adresse@gmail.com
GMAIL_APP_PASSWORD=les16caracteres
SENDER_NAME="L'équipe KT Finance"
REPLY_TO=
SUPPORT_EMAIL=
PLAY_OPT_IN_LINK=
```

`.env` contient un secret en clair : ne l'envoyez à personne et ne le commitez jamais. `PLAY_OPT_IN_LINK` n'est qu'une valeur initiale ; la valeur enregistrée dans les Paramètres est prioritaire.

## 10. Importer les testeurs

Format :
```csv
name,email
Flora,flora@example.com
Jean,jean@example.com
```
Le nom peut rester vide. Une simple liste d'adresses (une par ligne) est aussi acceptée. Le prénom est le premier mot du nom ; sans nom, l'e-mail commence par « Bonjour, ». Le prénom n'est jamais deviné d'après l'adresse.

Allez dans **Gestion des testeurs → Import et export**. Si le fichier `data/testeurs_kt_finance.csv` est présent, il regroupe vos deux listes (80 adresses, sans doublon exact, noms vides).

Importer un testeur ici ne l'ajoute **pas** à la Play Console : son adresse doit être dans votre liste de testeurs Google Play, et la personne doit accepter l'invitation via le lien.

## 11. Démarrer l'application

```bash
streamlit run app.py
```
Ouvrez http://localhost:8501. L'accès est limité à cet ordinateur et l'application n'a pas d'authentification : ne la publiez pas sur Internet et ne changez pas `address` dans `.streamlit/config.toml`.

### Premier lancement, dans l'ordre

1. **Paramètres → Campagne et envois** : lien `https://play.google.com/apps/testing/…`, heure, dernière relance.
2. **Paramètres → Gmail** : identifiants, puis « Tester la connexion ».
3. Importez les testeurs.
4. **Modèles de messages** : relisez les huit e-mails.
5. **Campagnes e-mail → E-mail de test** : envoyez-les à vous-même ; vérifiez sur téléphone et dans les spams.
6. Créez la campagne.
7. Désactivez le **mode test**.
8. Lancez le planificateur, ou cliquez sur « Envoyer les messages dus maintenant ».

Tant que le mode test est actif, aucun e-mail de campagne ne part vers les testeurs.

⚠️ Si le planificateur tourne et que le mode test est désactivé, les messages dus partent sans autre confirmation.

## 12. Lancer le planificateur

Dans un **second terminal**, environnement virtuel activé :
```bash
python run_scheduler.py
```
Il vérifie toutes les 5 minutes les messages dus, selon l'heure et le fuseau de la campagne (par défaut 09:00, Africa/Douala). Il ne fonctionne que si l'ordinateur est allumé, connecté et non en veille. Arrêt : `Ctrl+C`.

La date de lancement est celle choisie à la création de la campagne. Un lancement le jour même après l'heure d'envoi rend l'accueil dû immédiatement.

## 13. Sauvegarder la base

La base est `data/kt_finance.db`. Utilisez **Paramètres → Sauvegarde** : la copie est cohérente, vérifiée et placée dans `database/backups/`.

**Restaurer** : arrêtez l'application et le planificateur, mettez de côté `kt_finance.db`, `kt_finance.db-wal` et `kt_finance.db-shm`, puis copiez la sauvegarde sous le nom `data/kt_finance.db`. Attention : une ancienne sauvegarde ignore les envois faits ensuite. Réactivez le mode test et vérifiez « Messages envoyés » avant de reprendre.

La suppression d'un testeur efface sa fiche, ses retours et son adresse dans les historiques de la base, mais pas les anciennes sauvegardes ni vos exports.

## 14. Dépannage

| Problème | Solution |
|---|---|
| `535 Username and Password not accepted` | Utilisez un mot de passe d'application et vérifiez l'adresse. |
| Connexion impossible ou délai dépassé | Vérifiez Internet ; certains réseaux ou antivirus bloquent le port 587. |
| `550 5.4.5` | Quota Gmail atteint : attendez 24 h et baissez la limite. |
| « Envoi bloqué : lien Google Play » | Renseignez le lien dans les Paramètres. |
| Rien ne part | Vérifiez : mode test désactivé, campagne active, heure atteinte, planificateur « en marche », pas de message dans les 20 dernières heures. |
| Un testeur ne peut pas rejoindre le test | Son adresse doit figurer dans la liste Play Console et il doit utiliser ce compte Google. |
| `streamlit` introuvable | Activez `.venv`, ou lancez `python -m streamlit run app.py`. |
| Port 8501 occupé | `streamlit run app.py --server.port 8502` |

## Tests automatisés

```bash
python -m pytest -q
```
Les tests utilisent une base temporaire et un faux serveur SMTP : aucun e-mail réel n'est envoyé. La connexion à votre vrai compte Gmail doit être vérifiée depuis les Paramètres.

## Confidentialité

Les adresses sont des données personnelles. Écrivez uniquement aux personnes qui ont accepté de recevoir vos messages, traitez les « STOP » sans délai (case « A demandé l'arrêt des messages »), et ne partagez ni la base, ni les sauvegardes, ni les exports CSV.

## test email 
streamlit run app.py --server.address localhost