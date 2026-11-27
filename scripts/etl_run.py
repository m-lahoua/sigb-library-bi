"""
etl_run.py -- Master ETL runner
Recreates the SIGB database from scratch and loads all source data.
Usage: python scripts/etl_run.py
"""

import sqlite3
import os
import sys
import time

sys.stdout.reconfigure(encoding='utf-8')

BASE_DIR  = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH   = os.path.join(BASE_DIR, "db", "sigb.db")
SQL_PATH  = os.path.join(BASE_DIR, "db", "schema.sql")

# Add scripts dir to path so we can import the ETL modules
sys.path.insert(0, os.path.join(BASE_DIR, "scripts"))
import etl_buf
import etl_bua


def create_schema(conn):
    with open(SQL_PATH, encoding="utf-8") as f:
        conn.executescript(f.read())
    print("[OK] Schema created")


def main():
    print("=" * 60)
    print("  SIGB – ETL Master Runner")
    print("=" * 60)

    # Remove existing DB
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
        print("[OK] Old database removed")

    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")

    # 1. Schema
    create_schema(conn)

    # 2. BUF (French catalog)
    print("\n── Loading BUF (French catalog) ──")
    t0 = time.time()
    buf_stats = etl_buf.run(conn)
    print(f"   Done in {time.time()-t0:.1f}s")

    # 3. BUA (Arabic catalog)
    print("\n── Loading BUA (Arabic catalog) ──")
    t0 = time.time()
    bua_stats = etl_bua.run(conn)
    print(f"   Done in {time.time()-t0:.1f}s")

    # 4. Final counts
    print("\n── Final Database Counts ──")
    tables = [
        "langue", "editeur", "matiere", "auteur",
        "livre", "livre_auteur", "livre_matiere",
        "exemplaire", "lecteur", "pret"
    ]
    for tbl in tables:
        n = conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
        print(f"   {tbl:<25} {n:>8} rows")

    conn.close()
    print(f"[OK] Database saved to: {DB_PATH}")
    print("=" * 60)


if __name__ == "__main__":
    main()
