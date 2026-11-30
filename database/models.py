"""Schéma SQLite et constantes métier."""

STATUSES = [
    "Invité", "Inscrit au programme", "Installation confirmée", "En cours de test",
    "Retour reçu", "Inactif", "Désinscrit",
]
ACTIVE_STATUSES = ["Inscrit au programme", "Installation confirmée", "En cours de test", "Retour reçu"]

FEEDBACK_TYPES = [
    "Suggestion", "Problème rencontré", "Bug", "Fonctionnalité appréciée", "Remarque générale",
]
FEEDBACK_CLASSES = ["Bug critique", "Bug mineur", "Suggestion", "Amélioration", "Avis positif"]

REMINDER_STEPS = [f"reminder_{i}" for i in range(1, 7)]
STEPS = ["welcome", *REMINDER_STEPS, "thank_you"]
STEP_LABELS = {
    "welcome": "Bienvenue",
    "reminder_1": "Première relance",
    "reminder_2": "Deuxième relance",
    "reminder_3": "Troisième relance",
    "reminder_4": "Quatrième relance",
    "reminder_5": "Cinquième relance",
    "reminder_6": "Dernière relance",
    "thank_you": "Remerciement",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS testers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL DEFAULT '',
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    status TEXT NOT NULL DEFAULT 'Invité',
    paused INTEGER NOT NULL DEFAULT 0,
    reminders_enabled INTEGER NOT NULL DEFAULT 1,
    stop_requested INTEGER NOT NULL DEFAULT 0,
    play_opt_in_date TEXT,
    install_confirmed_date TEXT,
    install_source TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS campaigns (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    start_date TEXT NOT NULL,
    duration_days INTEGER NOT NULL,
    frequency_hours INTEGER NOT NULL,
    last_reminder_day INTEGER NOT NULL,
    send_time TEXT NOT NULL,
    timezone TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'active' CHECK(state IN ('active','paused','finished')),
    created_at TEXT NOT NULL
);
-- Une seule campagne ouverte à la fois : évite les messages en double entre campagnes.
CREATE UNIQUE INDEX IF NOT EXISTS one_open_campaign
    ON campaigns((1)) WHERE state IN ('active','paused');
CREATE TABLE IF NOT EXISTS members (
    campaign_id INTEGER NOT NULL REFERENCES campaigns(id) ON DELETE CASCADE,
    tester_id INTEGER NOT NULL REFERENCES testers(id) ON DELETE CASCADE,
    joined_date TEXT NOT NULL,
    PRIMARY KEY (campaign_id, tester_id)
);
-- La clé primaire est le verrou anti-doublon : une ligne par (campagne, testeur, étape).
CREATE TABLE IF NOT EXISTS deliveries (
    campaign_id INTEGER NOT NULL REFERENCES campaigns(id) ON DELETE CASCADE,
    tester_id INTEGER NOT NULL REFERENCES testers(id) ON DELETE CASCADE,
    step TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('sending','sent','failed','uncertain','skipped')),
    attempts INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (campaign_id, tester_id, step)
);
CREATE TABLE IF NOT EXISTS send_attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER,
    tester_id INTEGER REFERENCES testers(id) ON DELETE SET NULL,
    recipient TEXT NOT NULL,
    step TEXT NOT NULL,
    subject TEXT NOT NULL,
    result TEXT NOT NULL CHECK(result IN ('sent','failed','uncertain')),
    error TEXT NOT NULL DEFAULT '',
    is_test INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tester_id INTEGER NOT NULL REFERENCES testers(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    classification TEXT NOT NULL,
    message TEXT NOT NULL,
    received_date TEXT NOT NULL,
    handled INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
-- Participation signalée par le testeur ou notée par l'administrateur (aucune détection Android).
CREATE TABLE IF NOT EXISTS checkins (
    tester_id INTEGER NOT NULL REFERENCES testers(id) ON DELETE CASCADE,
    day TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (tester_id, day)
);
CREATE TABLE IF NOT EXISTS email_templates (
    step TEXT PRIMARY KEY,
    subject TEXT NOT NULL,
    headline TEXT NOT NULL,
    body TEXT NOT NULL,
    button TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS activity_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event TEXT NOT NULL,
    detail TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""
