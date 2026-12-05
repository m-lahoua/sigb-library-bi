# SIGB — Système Intégré de Gestion de Bibliothèque

An **Integrated Library Management System (ILS)** and **Business Intelligence** web application built with **Python**, **Flask**, and **SQLite**, integrating heterogeneous French (`buf.csv`) and Arabic (`bua.xls`) university library catalogs into a normalized 3NF relational database with full CRUD workflows and an interactive analytics dashboard.

## Overview

Developed for the Business Intelligence course (Master IPS — Semester 2, Faculté des Sciences de Rabat), SIGB unifies two legacy catalog sources (~25,305 books total) into a single SQLite database (`db/sigb.db`)[cite: 18]. It separates bibliographic records (`livre`) from physical copies (`exemplaire`) and supports end-to-end management of library entities alongside real-time KPI and chart visualizations.

## Key Features

* **3NF Relational Schema & Views:** 10 normalized tables (`langue`, `editeur`, `matiere`, `auteur`, `livre`, `livre_auteur`, `livre_matiere`, `exemplaire`, `lecteur`, `pret`) and 2 SQL views (`v_livres_complet`, `v_prets_actifs`) with foreign-key and check constraints.
* **Multi-Source ETL Pipeline:** Orchestrated by `scripts/etl_run.py` to load `buf.csv` (Latin-1, semicolon-delimited) and `bua.xls` (`Feuil1` via `xlrd`), handling duplicate `cote` entries, missing titles, multi-valued authors/subjects (including Arabic comma `،` and `.` separators), and numeric normalization.
* **Full CRUD Web Application:** Flask routes in `app/app.py` with search, pagination, modal/form editors, searchable dropdowns, loan creation/return status updates (`Disponible` ↔ `Emprunte`), and safe constraint error handling.
* **Interactive BI Dashboard (`/dashboard`):** Displays 7 KPI cards and asynchronous JSON analytics (`/api/stats/*`) rendered with Chart.js across subjects, publication years, languages, decades (`BUF` vs. `BUA`), publishers, publication cities, and loan statuses.

## Tech Stack

* **Backend & Web Framework:** Python 3.10+ (`sqlite3`, `csv`, `re`), Flask
* **Database:** SQLite 3[cite: 18]
* **Spreadsheet Parsing:** `xlrd` (for `.xls` catalog ingestion)
* **Frontend & Visualization:** HTML5, CSS3, Vanilla JS, Chart.js, Tom Select

## Project Structure

```text
├── app/
│   ├── app.py                 # Flask routes, DB helpers, CRUD & BI JSON APIs
│   ├── static/style.css       # Frontend stylesheet
│   └── templates/             # Jinja2 HTML templates
├── db/
│   ├── schema.sql             # SQLite DDL (10 tables, 2 views)
│   └── sigb.db                # Generated SQLite database
├── scripts/
│   ├── etl_run.py             # Master ETL runner (rebuilds DB & runs loaders)
│   ├── etl_buf.py             # ETL loader for French catalog (buf.csv)
│   └── etl_bua.py             # ETL loader for Arabic catalog (bua.xls)
├── buf.csv                    # Raw French catalog source
├── bua.xls                    # Raw Arabic catalog source
├── MCD.png                    # Conceptual Data Model diagram
└── SIGB_Technical_Report.docx # Detailed technical report


## Getting Started

```bash
# 1. Install required packages
pip install flask xlrd

# 2. Build/rebuild the SQLite database and run the ETL pipeline
python scripts/etl_run.py

# 3. Start the Flask web application (or run start.bat on Windows)
python app/app.py
