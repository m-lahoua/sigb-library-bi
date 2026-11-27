"""
etl_bua.py – Integration script for bua.xls (Arabic-language book catalog)
Loads ~10,180 records from Feuil1 into the SIGB SQLite database.

Columns: Cote | Titre | Auteur | Lieu | Edition | Annee | Nb_Pages | Matiere | Inventaire
"""

import sqlite3
import os
import re
import logging
import xlrd

logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(message)s")
log = logging.getLogger("etl_bua")

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
XLS_PATH = os.path.join(BASE_DIR, "bua.xls")
DB_PATH  = os.path.join(BASE_DIR, "db", "sigb.db")

# Column indices in Feuil1 (0-based): Cote, Titre, Auteur, Lieu, Edition, Annee, Nb_Pages, Matiere, Inventaire
COL_COTE = 0; COL_TITRE = 1; COL_AUTEUR = 2; COL_LIEU = 3
COL_EDIT = 4; COL_ANNEE = 5; COL_PAGES  = 6; COL_MAT  = 7; COL_INV = 8

# ── Helpers (same as etl_buf.py) ──────────────────────────────────────────────

def clean(val):
    if val is None:
        return None
    v = str(val).strip()
    return v if v else None


def parse_int(val):
    try:
        v = str(val).strip().split(".")[0]
        return int(v) if v else None
    except (ValueError, AttributeError):
        return None


def get_or_create(cursor, table, id_col, search_col, value):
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


# ── Main ETL ───────────────────────────────────────────────────────────────────

def run(conn: sqlite3.Connection):
    cur = conn.cursor()

    # Arabic books — detect or create Arabic language
    id_langue_ar = get_or_create(cur, "langue", "id_langue", "libelle", "عربي")

    wb = xlrd.open_workbook(XLS_PATH)
    ws = wb.sheet_by_name("Feuil1")

    log.info(f"BUA Feuil1: {ws.nrows} rows × {ws.ncols} cols")

    stats = {"inserted": 0, "skipped_dup": 0, "skipped_header": 0, "skipped_no_title": 0, "errors": 0}

    for row_idx in range(ws.nrows):
        raw = ws.row_values(row_idx)

        # Skip header row
        if row_idx == 0:
            stats["skipped_header"] += 1
            continue

        def cell(col):
            try:
                return raw[col]
            except IndexError:
                return None

        cote        = clean(cell(COL_COTE))
        titre       = clean(cell(COL_TITRE))
        auteur_raw  = clean(cell(COL_AUTEUR))
        lieu        = clean(cell(COL_LIEU))
        edition     = clean(cell(COL_EDIT))
        annee       = parse_int(cell(COL_ANNEE))
        nb_pages    = parse_int(cell(COL_PAGES))
        matiere_raw = clean(cell(COL_MAT))
        inventaire  = clean(cell(COL_INV))

        if not titre:
            stats["skipped_no_title"] += 1
            continue

        if not cote:
            cote = f"BUA-AUTO-{row_idx}"

        # --- Editeur
        id_editeur = get_or_create_editeur(cur, edition, lieu)

        # --- Insert livre
        try:
            cur.execute(
                """INSERT INTO livre (cote, titre, annee, nb_pages, id_editeur, id_langue, source)
                   VALUES (?,?,?,?,?,?,?)""",
                (cote, titre, annee, nb_pages, id_editeur, id_langue_ar, "BUA")
            )
            id_livre = cur.lastrowid
        except sqlite3.IntegrityError:
            stats["skipped_dup"] += 1
            continue
        except Exception as e:
            log.warning(f"Row {row_idx}: livre insert error: {e}")
            stats["errors"] += 1
            continue

        # --- Auteurs
        if auteur_raw:
            # Arabic names often separated by comma or parenthetical notes
            parts = re.split(r"[,،;/]", auteur_raw)
            for part in parts:
                nom = clean(part)
                if nom and len(nom) > 1:
                    id_auteur = get_or_create(cur, "auteur", "id_auteur", "nom", nom)
                    cur.execute(
                        "INSERT OR IGNORE INTO livre_auteur (id_livre, id_auteur) VALUES (?,?)",
                        (id_livre, id_auteur)
                    )

        # --- Matieres
        if matiere_raw:
            parts = re.split(r"\s*[\./،]\s*", matiere_raw)
            for part in parts:
                libelle = clean(part)
                if libelle and len(libelle) > 1:
                    id_mat = get_or_create(cur, "matiere", "id_matiere", "libelle", libelle)
                    cur.execute(
                        "INSERT OR IGNORE INTO livre_matiere (id_livre, id_matiere) VALUES (?,?)",
                        (id_livre, id_mat)
                    )

        # --- Exemplaire
        if inventaire:
            inv_code = f"BUA-{parse_int(inventaire) or inventaire}"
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
        f"BUA ETL done ► inserted={stats['inserted']}  "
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
