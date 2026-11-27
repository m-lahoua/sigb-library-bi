"""
etl_buf.py – Integration script for buf.csv (French-language book catalog)
Loads ~15,190 records into the SIGB SQLite database.

Format: semicolon-separated, latin-1 encoding, NO header row
Columns: Cote;Titre;Auteur;Lieu;Edition;Annee;Nb_Pages;Matiere;Inventaire
"""

import csv
import sqlite3
import os
import sys
import re
import logging

logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(message)s")
log = logging.getLogger("etl_buf")

# ── Paths ──────────────────────────────────────────────────────────────────────
BASE_DIR   = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSV_PATH   = os.path.join(BASE_DIR, "buf.csv")
DB_PATH    = os.path.join(BASE_DIR, "db", "sigb.db")

COLUMNS = ["cote", "titre", "auteur", "lieu", "edition", "annee", "nb_pages", "matiere", "inventaire"]

# ── Helpers ────────────────────────────────────────────────────────────────────

def clean(val):
    """Strip and normalise a string value."""
    if val is None:
        return None
    v = str(val).strip()
    return v if v else None


def parse_int(val):
    """Convert a value to int, return None on failure."""
    try:
        v = str(val).strip().split(".")[0]   # remove decimals like "436.0"
        return int(v) if v else None
    except (ValueError, AttributeError):
        return None


def get_or_create(cursor, table, id_col, search_col, value):
    """Return the id of an existing row, or insert and return the new id."""
    if not value:
        return None
    cursor.execute(f"SELECT {id_col} FROM {table} WHERE {search_col} = ?", (value,))
    row = cursor.fetchone()
    if row:
        return row[0]
    cursor.execute(f"INSERT OR IGNORE INTO {table} ({search_col}) VALUES (?)", (value,))
    cursor.execute(f"SELECT {id_col} FROM {table} WHERE {search_col} = ?", (value,))
    return cursor.fetchone()[0]


def get_or_create_editeur(cursor, nom, ville):
    """Insert editeur with (nom, ville) unique constraint."""
    if not nom:
        return None
    cursor.execute(
        "SELECT id_editeur FROM editeur WHERE nom=? AND (ville=? OR (ville IS NULL AND ? IS NULL))",
        (nom, ville, ville)
    )
    row = cursor.fetchone()
    if row:
        return row[0]
    cursor.execute("INSERT OR IGNORE INTO editeur (nom, ville) VALUES (?,?)", (nom, ville))
    cursor.execute(
        "SELECT id_editeur FROM editeur WHERE nom=? AND (ville=? OR (ville IS NULL AND ? IS NULL))",
        (nom, ville, ville)
    )
    return cursor.fetchone()[0]


# ── Langue detection ───────────────────────────────────────────────────────────

def detect_langue(cursor):
    """Return id for 'Français' (BUF is entirely French)."""
    return get_or_create(cursor, "langue", "id_langue", "libelle", "Français")


# ── Main ETL ───────────────────────────────────────────────────────────────────

def run(conn: sqlite3.Connection):
    cur = conn.cursor()

    id_langue_fr = detect_langue(cur)
    log.info(f"Langue 'Français' id={id_langue_fr}")

    stats = {"inserted": 0, "skipped_dup": 0, "skipped_no_title": 0, "errors": 0}

    with open(CSV_PATH, encoding="latin-1", newline="") as f:
        reader = csv.reader(f, delimiter=";")
        for line_no, raw in enumerate(reader, start=1):
            # Pad row to 9 cols if needed
            while len(raw) < 9:
                raw.append("")

            row = dict(zip(COLUMNS, raw))

            cote       = clean(row["cote"])
            titre      = clean(row["titre"])
            auteur_raw = clean(row["auteur"])
            lieu       = clean(row["lieu"])
            edition    = clean(row["edition"])
            annee      = parse_int(row["annee"])
            nb_pages   = parse_int(row["nb_pages"])
            matiere_raw= clean(row["matiere"])
            inventaire = clean(row["inventaire"])

            if not titre:
                stats["skipped_no_title"] += 1
                continue

            if not cote:
                cote = f"BUF-AUTO-{line_no}"

            # --- Editeur
            id_editeur = get_or_create_editeur(cur, edition, lieu)

            # --- Insert livre
            try:
                cur.execute(
                    """INSERT INTO livre (cote, titre, annee, nb_pages, id_editeur, id_langue, source)
                       VALUES (?,?,?,?,?,?,?)""",
                    (cote, titre, annee, nb_pages, id_editeur, id_langue_fr, "BUF")
                )
                id_livre = cur.lastrowid
            except sqlite3.IntegrityError:
                # Duplicate cote – skip silently
                stats["skipped_dup"] += 1
                continue
            except Exception as e:
                log.warning(f"Line {line_no}: livre insert error: {e}")
                stats["errors"] += 1
                continue

            # --- Auteurs (may be comma or semicolon-separated)
            if auteur_raw:
                # Split on common separators
                parts = re.split(r"[,;/]", auteur_raw)
                for part in parts:
                    nom = clean(part)
                    if nom and len(nom) > 1:
                        id_auteur = get_or_create(cur, "auteur", "id_auteur", "nom", nom)
                        cur.execute(
                            "INSERT OR IGNORE INTO livre_auteur (id_livre, id_auteur) VALUES (?,?)",
                            (id_livre, id_auteur)
                        )

            # --- Matieres (may be multi-value separated by ".")
            if matiere_raw:
                parts = re.split(r"\s*\.\s*", matiere_raw)
                for part in parts:
                    libelle = clean(part)
                    if libelle and len(libelle) > 2:
                        id_mat = get_or_create(cur, "matiere", "id_matiere", "libelle", libelle)
                        cur.execute(
                            "INSERT OR IGNORE INTO livre_matiere (id_livre, id_matiere) VALUES (?,?)",
                            (id_livre, id_mat)
                        )

            # --- Exemplaire auto-created from Inventaire number
            if inventaire:
                inv_code = f"BUF-{inventaire}"
                try:
                    cur.execute(
                        "INSERT OR IGNORE INTO exemplaire (id_livre, code_inventaire, etat) VALUES (?,?,?)",
                        (id_livre, inv_code, "Disponible")
                    )
                except Exception:
                    pass

            stats["inserted"] += 1

            if stats["inserted"] % 2000 == 0:
                conn.commit()
                log.info(f"  … {stats['inserted']} books inserted so far")

    conn.commit()
    log.info(
        f"BUF ETL done ► inserted={stats['inserted']}  "
        f"dup={stats['skipped_dup']}  no_title={stats['skipped_no_title']}  errors={stats['errors']}"
    )
    return stats


if __name__ == "__main__":
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        run(conn)
    finally:
        conn.close()
