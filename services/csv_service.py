"""Import et export CSV."""
from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field

from database import db
from modules import testers

MAX_ROWS = 5000


@dataclass
class ImportReport:
    imported: int = 0
    duplicates: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def decode(raw: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise testers.ValidationError("Encodage du fichier non reconnu (utilisez UTF-8).")


def import_csv(conn, content: str | bytes) -> ImportReport:
    """Accepte « name,email » (avec en-tête) ou une simple liste d'adresses, une par ligne."""
    text = decode(content) if isinstance(content, bytes) else content.lstrip("﻿")
    report = ImportReport()
    first = next((line for line in text.splitlines() if line.strip()), "")
    delimiter = ";" if first.count(";") > first.count(",") else ","
    rows = [(n, r) for n, r in enumerate(csv.reader(io.StringIO(text), delimiter=delimiter), 1)
            if any(c.strip() for c in r)]
    if not rows:
        report.errors.append("Le fichier est vide.")
        return report
    if len(rows) > MAX_ROWS:
        report.errors.append(f"Fichier trop volumineux ({MAX_ROWS} lignes maximum).")
        return report

    header = [c.strip().lower() for c in rows[0][1]]
    if "email" in header:
        email_col = header.index("email")
        name_col = header.index("name") if "name" in header else None
        rows = rows[1:]
    elif len(header) == 1 and "@" in header[0]:
        email_col, name_col = 0, None
    else:
        report.errors.append("En-tête attendu : name,email (ou une liste d'adresses, une par ligne).")
        return report

    seen: set[str] = set()
    for number, row in rows:
        email = row[email_col].strip().lower() if len(row) > email_col else ""
        name = row[name_col] if name_col is not None and len(row) > name_col else ""
        if email in seen or (
            email and conn.execute("SELECT 1 FROM testers WHERE email=?", (email,)).fetchone()
        ):
            report.duplicates.append(f"Ligne {number} : {email}")
            continue
        try:
            testers.add(conn, name, email, log=False)
        except testers.ValidationError as exc:
            report.errors.append(f"Ligne {number} : {exc}")
            continue
        seen.add(email)
        report.imported += 1
    db.log(conn, "Import CSV", f"{report.imported} importé(s), {len(report.duplicates)} doublon(s), "
                               f"{len(report.errors)} erreur(s)")
    return report


def _safe_cell(value) -> str:
    """Neutralise l'injection de formules à l'ouverture dans un tableur."""
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text


def to_csv(rows: list[dict], columns: list[str] | None = None) -> bytes:
    columns = columns or (list(rows[0].keys()) if rows else ["name", "email"])
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(columns)
    for row in rows:
        writer.writerow([_safe_cell(row.get(c)) for c in columns])
    return out.getvalue().encode("utf-8-sig")


def export_testers(conn) -> bytes:
    columns = ["name", "email", "status", "play_opt_in_date", "install_confirmed_date",
               "install_source", "paused", "reminders_enabled", "stop_requested",
               "feedback_count", "notes"]
    return to_csv(testers.search(conn), columns)
