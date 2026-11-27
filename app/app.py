"""
app.py -- SIGB Flask Application
Full CRUD + BI Dashboard for the Integrated Library Management System
"""

import sqlite3
import os
from datetime import date, timedelta
from flask import (
    Flask, render_template, request, redirect,
    url_for, flash, jsonify, abort
)

app = Flask(__name__)
app.secret_key = "sigb-secret-2024"

DB_PATH = os.path.join(os.path.dirname(__file__), "..", "db", "sigb.db")


# ── Database helper ────────────────────────────────────────────────────────────

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def query(sql, params=()):
    conn = get_db()
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def query_one(sql, params=()):
    conn = get_db()
    row = conn.execute(sql, params).fetchone()
    conn.close()
    return dict(row) if row else None


def execute(sql, params=()):
    conn = get_db()
    try:
        cur = conn.execute(sql, params)
        conn.commit()
        return cur.lastrowid
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ── Home ───────────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    stats = {
        "livres":     query_one("SELECT COUNT(*) AS n FROM livre")["n"],
        "auteurs":    query_one("SELECT COUNT(*) AS n FROM auteur")["n"],
        "matieres":   query_one("SELECT COUNT(*) AS n FROM matiere")["n"],
        "editeurs":   query_one("SELECT COUNT(*) AS n FROM editeur")["n"],
        "exemplaires":query_one("SELECT COUNT(*) AS n FROM exemplaire")["n"],
        "lecteurs":   query_one("SELECT COUNT(*) AS n FROM lecteur")["n"],
        "prets_actifs":query_one("SELECT COUNT(*) AS n FROM pret WHERE statut='En cours'")["n"],
    }
    recent = query(
        "SELECT cote, titre, source, annee FROM livre ORDER BY id_livre DESC LIMIT 8"
    )
    return render_template("index.html", stats=stats, recent=recent)


# ── LIVRES ─────────────────────────────────────────────────────────────────────

@app.route("/livres")
def livres():
    search = request.args.get("q", "").strip()
    page   = int(request.args.get("page", 1))
    per    = 20
    offset = (page - 1) * per

    if search:
        base = """FROM v_livres_complet WHERE titre LIKE ? OR auteurs LIKE ? OR cote LIKE ? OR matieres LIKE ?"""
        like = f"%{search}%"
        params_count = (like, like, like, like)
        params_data  = (like, like, like, like, per, offset)
        total = query_one(f"SELECT COUNT(*) AS n {base}", params_count)["n"]
        rows  = query(f"SELECT * {base} ORDER BY titre LIMIT ? OFFSET ?", params_data)
    else:
        total = query_one("SELECT COUNT(*) AS n FROM livre")["n"]
        rows  = query("SELECT * FROM v_livres_complet ORDER BY titre LIMIT ? OFFSET ?", (per, offset))

    pages = (total + per - 1) // per
    return render_template("livres.html", livres=rows, search=search,
                           page=page, pages=pages, total=total)


@app.route("/livres/add", methods=["GET", "POST"])
def livres_add():
    editeurs = query("SELECT * FROM editeur ORDER BY nom")
    langues  = query("SELECT * FROM langue ORDER BY libelle")
    auteurs  = query("SELECT * FROM auteur ORDER BY nom")
    matieres = query("SELECT * FROM matiere ORDER BY libelle")

    if request.method == "POST":
        cote     = request.form.get("cote", "").strip()
        titre    = request.form.get("titre", "").strip()
        annee    = request.form.get("annee", "").strip() or None
        nb_pages = request.form.get("nb_pages", "").strip() or None
        id_editeur = request.form.get("id_editeur") or None
        id_langue  = request.form.get("id_langue") or None
        auteur_ids = request.form.getlist("auteur_ids")
        matiere_ids= request.form.getlist("matiere_ids")

        if not cote or not titre:
            flash("Cote and title are required.", "error")
            return render_template("livres_form.html", action="Add", editeurs=editeurs,
                                   langues=langues, auteurs=auteurs, matieres=matieres)

        conn = get_db()
        try:
            cur = conn.execute(
                "INSERT INTO livre (cote, titre, annee, nb_pages, id_editeur, id_langue, source) VALUES (?,?,?,?,?,?,?)",
                (cote, titre, annee or None, nb_pages or None, id_editeur, id_langue, "MANUAL")
            )
            id_livre = cur.lastrowid
            for aid in auteur_ids:
                conn.execute("INSERT OR IGNORE INTO livre_auteur VALUES (?,?)", (id_livre, aid))
            for mid in matiere_ids:
                conn.execute("INSERT OR IGNORE INTO livre_matiere VALUES (?,?)", (id_livre, mid))
            conn.commit()
            flash("Book added successfully!", "success")
            return redirect(url_for("livres"))
        except sqlite3.IntegrityError:
            conn.rollback()
            flash("A book with this Cote already exists.", "error")
        finally:
            conn.close()

    return render_template("livres_form.html", action="Add", livre=None,
                           editeurs=editeurs, langues=langues,
                           auteurs=auteurs, matieres=matieres)


@app.route("/livres/<int:id>/edit", methods=["GET", "POST"])
def livres_edit(id):
    livre    = query_one("SELECT * FROM livre WHERE id_livre=?", (id,))
    if not livre:
        abort(404)
    editeurs = query("SELECT * FROM editeur ORDER BY nom")
    langues  = query("SELECT * FROM langue ORDER BY libelle")
    auteurs  = query("SELECT * FROM auteur ORDER BY nom")
    matieres = query("SELECT * FROM matiere ORDER BY libelle")
    sel_aut  = [r["id_auteur"]  for r in query("SELECT id_auteur  FROM livre_auteur  WHERE id_livre=?", (id,))]
    sel_mat  = [r["id_matiere"] for r in query("SELECT id_matiere FROM livre_matiere WHERE id_livre=?", (id,))]

    if request.method == "POST":
        cote     = request.form.get("cote", "").strip()
        titre    = request.form.get("titre", "").strip()
        annee    = request.form.get("annee", "").strip() or None
        nb_pages = request.form.get("nb_pages", "").strip() or None
        id_editeur = request.form.get("id_editeur") or None
        id_langue  = request.form.get("id_langue") or None
        auteur_ids = request.form.getlist("auteur_ids")
        matiere_ids= request.form.getlist("matiere_ids")

        conn = get_db()
        try:
            conn.execute(
                "UPDATE livre SET cote=?, titre=?, annee=?, nb_pages=?, id_editeur=?, id_langue=? WHERE id_livre=?",
                (cote, titre, annee or None, nb_pages or None, id_editeur, id_langue, id)
            )
            conn.execute("DELETE FROM livre_auteur  WHERE id_livre=?", (id,))
            conn.execute("DELETE FROM livre_matiere WHERE id_livre=?", (id,))
            for aid in auteur_ids:
                conn.execute("INSERT OR IGNORE INTO livre_auteur  VALUES (?,?)", (id, aid))
            for mid in matiere_ids:
                conn.execute("INSERT OR IGNORE INTO livre_matiere VALUES (?,?)", (id, mid))
            conn.commit()
            flash("Book updated successfully!", "success")
            return redirect(url_for("livres"))
        except sqlite3.IntegrityError:
            conn.rollback()
            flash("A book with this Cote already exists.", "error")
        finally:
            conn.close()

    return render_template("livres_form.html", action="Edit", livre=livre,
                           editeurs=editeurs, langues=langues,
                           auteurs=auteurs, matieres=matieres,
                           sel_aut=sel_aut, sel_mat=sel_mat)


@app.route("/livres/<int:id>/delete", methods=["POST"])
def livres_delete(id):
    try:
        execute("DELETE FROM livre WHERE id_livre=?", (id,))
        flash("Book deleted.", "info")
    except sqlite3.IntegrityError:
        flash("Can't delete book because one of its copies is registered in the loans list.", "error")
    return redirect(url_for("livres"))


# ── AUTEURS ────────────────────────────────────────────────────────────────────

@app.route("/auteurs")
def auteurs():
    search = request.args.get("q", "").strip()
    page   = int(request.args.get("page", 1))
    per    = 30
    offset = (page - 1) * per
    if search:
        total = query_one("SELECT COUNT(*) AS n FROM auteur WHERE nom LIKE ?", (f"%{search}%",))["n"]
        rows  = query("SELECT a.*, COUNT(la.id_livre) AS nb_livres FROM auteur a LEFT JOIN livre_auteur la ON a.id_auteur=la.id_auteur WHERE a.nom LIKE ? GROUP BY a.id_auteur ORDER BY a.nom LIMIT ? OFFSET ?",
                      (f"%{search}%", per, offset))
    else:
        total = query_one("SELECT COUNT(*) AS n FROM auteur")["n"]
        rows  = query("SELECT a.*, COUNT(la.id_livre) AS nb_livres FROM auteur a LEFT JOIN livre_auteur la ON a.id_auteur=la.id_auteur GROUP BY a.id_auteur ORDER BY a.nom LIMIT ? OFFSET ?",
                      (per, offset))
    pages = (total + per - 1) // per
    return render_template("auteurs.html", auteurs=rows, search=search, page=page, pages=pages, total=total)


@app.route("/auteurs/add", methods=["POST"])
def auteurs_add():
    nom = request.form.get("nom", "").strip()
    if nom:
        try:
            execute("INSERT INTO auteur (nom) VALUES (?)", (nom,))
            flash("Author added!", "success")
        except sqlite3.IntegrityError:
            flash("Author already exists.", "error")
    return redirect(url_for("auteurs"))


@app.route("/auteurs/<int:id>/edit", methods=["POST"])
def auteurs_edit(id):
    nom = request.form.get("nom", "").strip()
    if nom:
        execute("UPDATE auteur SET nom=? WHERE id_auteur=?", (nom, id))
        flash("Author updated!", "success")
    return redirect(url_for("auteurs"))


@app.route("/auteurs/<int:id>/delete", methods=["POST"])
def auteurs_delete(id):
    execute("DELETE FROM auteur WHERE id_auteur=?", (id,))
    flash("Author deleted.", "info")
    return redirect(url_for("auteurs"))


# ── MATIERES ───────────────────────────────────────────────────────────────────

@app.route("/matieres")
def matieres():
    search = request.args.get("q", "").strip()
    page   = int(request.args.get("page", 1))
    per    = 30
    offset = (page - 1) * per
    if search:
        total = query_one("SELECT COUNT(*) AS n FROM matiere WHERE libelle LIKE ?", (f"%{search}%",))["n"]
        rows  = query("SELECT m.*, COUNT(lm.id_livre) AS nb_livres FROM matiere m LEFT JOIN livre_matiere lm ON m.id_matiere=lm.id_matiere WHERE m.libelle LIKE ? GROUP BY m.id_matiere ORDER BY nb_livres DESC LIMIT ? OFFSET ?",
                      (f"%{search}%", per, offset))
    else:
        total = query_one("SELECT COUNT(*) AS n FROM matiere")["n"]
        rows  = query("SELECT m.*, COUNT(lm.id_livre) AS nb_livres FROM matiere m LEFT JOIN livre_matiere lm ON m.id_matiere=lm.id_matiere GROUP BY m.id_matiere ORDER BY nb_livres DESC LIMIT ? OFFSET ?",
                      (per, offset))
    pages = (total + per - 1) // per
    return render_template("matieres.html", matieres=rows, search=search, page=page, pages=pages, total=total)


@app.route("/matieres/add", methods=["POST"])
def matieres_add():
    libelle = request.form.get("libelle", "").strip()
    if libelle:
        try:
            execute("INSERT INTO matiere (libelle) VALUES (?)", (libelle,))
            flash("Subject added!", "success")
        except sqlite3.IntegrityError:
            flash("Subject already exists.", "error")
    return redirect(url_for("matieres"))


@app.route("/matieres/<int:id>/edit", methods=["POST"])
def matieres_edit(id):
    libelle = request.form.get("libelle", "").strip()
    if libelle:
        execute("UPDATE matiere SET libelle=? WHERE id_matiere=?", (libelle, id))
        flash("Subject updated!", "success")
    return redirect(url_for("matieres"))


@app.route("/matieres/<int:id>/delete", methods=["POST"])
def matieres_delete(id):
    execute("DELETE FROM matiere WHERE id_matiere=?", (id,))
    flash("Subject deleted.", "info")
    return redirect(url_for("matieres"))


# ── EDITEURS ───────────────────────────────────────────────────────────────────

@app.route("/editeurs")
def editeurs():
    search = request.args.get("q", "").strip()
    page   = int(request.args.get("page", 1))
    per    = 30
    offset = (page - 1) * per
    if search:
        like  = f"%{search}%"
        total = query_one("SELECT COUNT(*) AS n FROM editeur WHERE nom LIKE ? OR ville LIKE ?", (like, like))["n"]
        rows  = query("SELECT e.*, COUNT(l.id_livre) AS nb_livres FROM editeur e LEFT JOIN livre l ON e.id_editeur=l.id_editeur WHERE e.nom LIKE ? OR e.ville LIKE ? GROUP BY e.id_editeur ORDER BY nb_livres DESC LIMIT ? OFFSET ?",
                      (like, like, per, offset))
    else:
        total = query_one("SELECT COUNT(*) AS n FROM editeur")["n"]
        rows  = query("SELECT e.*, COUNT(l.id_livre) AS nb_livres FROM editeur e LEFT JOIN livre l ON e.id_editeur=l.id_editeur GROUP BY e.id_editeur ORDER BY nb_livres DESC LIMIT ? OFFSET ?",
                      (per, offset))
    pages = (total + per - 1) // per
    return render_template("editeurs.html", editeurs=rows, search=search, page=page, pages=pages, total=total)


@app.route("/editeurs/add", methods=["POST"])
def editeurs_add():
    nom  = request.form.get("nom", "").strip()
    ville= request.form.get("ville", "").strip() or None
    if nom:
        try:
            execute("INSERT INTO editeur (nom, ville) VALUES (?,?)", (nom, ville))
            flash("Publisher added!", "success")
        except sqlite3.IntegrityError:
            flash("Publisher already exists.", "error")
    return redirect(url_for("editeurs"))


@app.route("/editeurs/<int:id>/edit", methods=["POST"])
def editeurs_edit(id):
    nom  = request.form.get("nom", "").strip()
    ville= request.form.get("ville", "").strip() or None
    execute("UPDATE editeur SET nom=?, ville=? WHERE id_editeur=?", (nom, ville, id))
    flash("Publisher updated!", "success")
    return redirect(url_for("editeurs"))


@app.route("/editeurs/<int:id>/delete", methods=["POST"])
def editeurs_delete(id):
    execute("DELETE FROM editeur WHERE id_editeur=?", (id,))
    flash("Publisher deleted.", "info")
    return redirect(url_for("editeurs"))


# ── EXEMPLAIRES ────────────────────────────────────────────────────────────────

@app.route("/exemplaires")
def exemplaires():
    search = request.args.get("q", "").strip()
    page   = int(request.args.get("page", 1))
    per    = 25
    offset = (page - 1) * per

    base_sql = """
        SELECT ex.*, l.titre, l.cote
        FROM exemplaire ex JOIN livre l ON ex.id_livre=l.id_livre
    """
    if search:
        like  = f"%{search}%"
        total = query_one(f"SELECT COUNT(*) AS n FROM ({base_sql} WHERE ex.code_inventaire LIKE ? OR l.titre LIKE ?)", (like, like))["n"]
        rows  = query(f"{base_sql} WHERE ex.code_inventaire LIKE ? OR l.titre LIKE ? ORDER BY ex.id_exemplaire LIMIT ? OFFSET ?",
                      (like, like, per, offset))
    else:
        total = query_one("SELECT COUNT(*) AS n FROM exemplaire")["n"]
        rows  = query(f"{base_sql} ORDER BY ex.id_exemplaire LIMIT ? OFFSET ?", (per, offset))

    pages = (total + per - 1) // per
    livres = query("SELECT id_livre, cote, titre FROM livre ORDER BY titre")
    return render_template("exemplaires.html", exemplaires=rows, livres=livres,
                           search=search, page=page, pages=pages, total=total)


@app.route("/exemplaires/add", methods=["POST"])
def exemplaires_add():
    id_livre = request.form.get("id_livre")
    code     = request.form.get("code_inventaire", "").strip()
    etat     = request.form.get("etat", "Disponible")
    if id_livre and code:
        try:
            execute("INSERT INTO exemplaire (id_livre, code_inventaire, etat) VALUES (?,?,?)",
                    (id_livre, code, etat))
            flash("Copy added!", "success")
        except sqlite3.IntegrityError:
            flash("Inventory code already exists.", "error")
    return redirect(url_for("exemplaires"))


@app.route("/exemplaires/<int:id>/edit", methods=["POST"])
def exemplaires_edit(id):
    etat = request.form.get("etat", "Disponible")
    execute("UPDATE exemplaire SET etat=? WHERE id_exemplaire=?", (etat, id))
    flash("Copy updated!", "success")
    return redirect(url_for("exemplaires"))


@app.route("/exemplaires/<int:id>/delete", methods=["POST"])
def exemplaires_delete(id):
    try:
        execute("DELETE FROM exemplaire WHERE id_exemplaire=?", (id,))
        flash("Copy deleted.", "info")
    except sqlite3.IntegrityError:
        flash("Can't delete book because it is registered in the loans list.", "error")
    return redirect(url_for("exemplaires"))


# ── LECTEURS ───────────────────────────────────────────────────────────────────

@app.route("/lecteurs")
def lecteurs():
    search = request.args.get("q", "").strip()
    page   = int(request.args.get("page", 1))
    per    = 25
    offset = (page - 1) * per
    if search:
        like  = f"%{search}%"
        total = query_one("SELECT COUNT(*) AS n FROM lecteur WHERE nom LIKE ? OR prenom LIKE ? OR email LIKE ?", (like, like, like))["n"]
        rows  = query("SELECT * FROM lecteur WHERE nom LIKE ? OR prenom LIKE ? OR email LIKE ? ORDER BY nom LIMIT ? OFFSET ?",
                      (like, like, like, per, offset))
    else:
        total = query_one("SELECT COUNT(*) AS n FROM lecteur")["n"]
        rows  = query("SELECT * FROM lecteur ORDER BY nom LIMIT ? OFFSET ?", (per, offset))
    pages = (total + per - 1) // per
    return render_template("lecteurs.html", lecteurs=rows, search=search, page=page, pages=pages, total=total)


@app.route("/lecteurs/add", methods=["POST"])
def lecteurs_add():
    nom    = request.form.get("nom", "").strip()
    prenom = request.form.get("prenom", "").strip()
    email  = request.form.get("email", "").strip() or None
    tel    = request.form.get("telephone", "").strip() or None
    typ    = request.form.get("type_lecteur", "Etudiant")
    if nom and prenom:
        try:
            execute("INSERT INTO lecteur (nom, prenom, email, telephone, type_lecteur) VALUES (?,?,?,?,?)",
                    (nom, prenom, email, tel, typ))
            flash("Reader added!", "success")
        except sqlite3.IntegrityError as e:
            err = str(e).lower()
            if "unique" in err or "email" in err:
                flash("A reader with this email already exists.", "error")
            elif "check" in err:
                flash(f"Invalid reader type value: '{typ}'.", "error")
            else:
                flash(f"Could not add reader: {e}", "error")
    return redirect(url_for("lecteurs"))


@app.route("/lecteurs/<int:id>/edit", methods=["POST"])
def lecteurs_edit(id):
    nom    = request.form.get("nom", "").strip()
    prenom = request.form.get("prenom", "").strip()
    email  = request.form.get("email", "").strip() or None
    tel    = request.form.get("telephone", "").strip() or None
    typ    = request.form.get("type_lecteur", "Etudiant")
    try:
        execute("UPDATE lecteur SET nom=?, prenom=?, email=?, telephone=?, type_lecteur=? WHERE id_lecteur=?",
                (nom, prenom, email, tel, typ, id))
        flash("Reader updated!", "success")
    except sqlite3.IntegrityError as e:
        err = str(e).lower()
        if "unique" in err or "email" in err:
            flash("This email is already used by another reader.", "error")
        else:
            flash(f"Could not update reader: {e}", "error")
    return redirect(url_for("lecteurs"))


@app.route("/lecteurs/<int:id>/delete", methods=["POST"])
def lecteurs_delete(id):
    try:
        execute("DELETE FROM lecteur WHERE id_lecteur=?", (id,))
        flash("Reader deleted.", "info")
    except sqlite3.IntegrityError:
        flash("Can't delete reader because they have associated loans.", "error")
    return redirect(url_for("lecteurs"))


# ── PRETS ──────────────────────────────────────────────────────────────────────

@app.route("/prets")
def prets():
    page   = int(request.args.get("page", 1))
    filtre = request.args.get("filtre", "all")
    per    = 20
    offset = (page - 1) * per

    base = """
        SELECT p.*, l.nom || ' ' || l.prenom AS lecteur_nom,
               liv.titre, liv.cote, ex.code_inventaire
        FROM pret p
        JOIN exemplaire ex  ON p.id_exemplaire=ex.id_exemplaire
        JOIN livre      liv ON ex.id_livre=liv.id_livre
        JOIN lecteur    l   ON p.id_lecteur=l.id_lecteur
    """
    where = ""
    if filtre == "actifs":
        where = "WHERE p.statut='En cours'"
    elif filtre == "retard":
        where = f"WHERE p.statut='En cours' AND p.date_retour_prevue < date('now')"
    elif filtre == "retournes":
        where = "WHERE p.statut='Retourne'"

    total = query_one(f"SELECT COUNT(*) AS n FROM pret p {'WHERE' + where[5:] if where else ''}")["n"]
    rows  = query(f"{base} {where} ORDER BY p.date_pret DESC LIMIT ? OFFSET ?", (per, offset))
    pages = (total + per - 1) // per

    lecteurs   = query("SELECT id_lecteur, nom, prenom FROM lecteur ORDER BY nom")
    disponibles= query("""
        SELECT ex.id_exemplaire, ex.code_inventaire, l.titre, l.cote
        FROM exemplaire ex JOIN livre l ON ex.id_livre=l.id_livre
        WHERE ex.etat='Disponible' ORDER BY l.titre
    """)

    return render_template("prets.html", prets=rows, lecteurs=lecteurs,
                           disponibles=disponibles, page=page, pages=pages,
                           total=total, filtre=filtre,
                           today=date.today().isoformat(),
                           default_retour=(date.today() + timedelta(days=15)).isoformat())


@app.route("/prets/add", methods=["POST"])
def prets_add():
    id_exemplaire     = request.form.get("id_exemplaire")
    id_lecteur        = request.form.get("id_lecteur")
    date_pret         = request.form.get("date_pret") or date.today().isoformat()
    date_retour_prevue= request.form.get("date_retour_prevue")

    if id_exemplaire and id_lecteur and date_retour_prevue:
        conn = get_db()
        try:
            existing = conn.execute(
                "SELECT 1 FROM pret WHERE id_exemplaire=? AND statut='En cours'",
                (id_exemplaire,)
            ).fetchone()
            if existing:
                flash("This copy is already on loan!", "error")
            else:
                conn.execute(
                    "INSERT INTO pret (id_exemplaire, id_lecteur, date_pret, date_retour_prevue, statut) VALUES (?,?,?,?,?)",
                    (id_exemplaire, id_lecteur, date_pret, date_retour_prevue, "En cours")
                )
                conn.execute("UPDATE exemplaire SET etat='Emprunte' WHERE id_exemplaire=?", (id_exemplaire,))
                conn.commit()
                flash("Loan created!", "success")
        except Exception as e:
            conn.rollback()
            flash(f"Error creating loan: {e}", "error")
        finally:
            conn.close()
    return redirect(url_for("prets"))


@app.route("/prets/<int:id>/return", methods=["POST"])
def prets_return(id):
    pret = query_one("SELECT * FROM pret WHERE id_pret=?", (id,))
    if pret:
        conn = get_db()
        try:
            conn.execute(
                "UPDATE pret SET statut='Retourne', date_retour_effective=date('now') WHERE id_pret=?",
                (id,)
            )
            conn.execute(
                "UPDATE exemplaire SET etat='Disponible' WHERE id_exemplaire=?",
                (pret["id_exemplaire"],)
            )
            conn.commit()
            flash("Book returned successfully!", "success")
        except Exception as e:
            conn.rollback()
            flash(f"Error returning book: {e}", "error")
        finally:
            conn.close()
    return redirect(url_for("prets"))


@app.route("/prets/<int:id>/delete", methods=["POST"])
def prets_delete(id):
    execute("DELETE FROM pret WHERE id_pret=?", (id,))
    flash("Loan record deleted.", "info")
    return redirect(url_for("prets"))


# ── DASHBOARD ──────────────────────────────────────────────────────────────────

@app.route("/dashboard")
def dashboard():
    return render_template("dashboard.html")


# ── API: Stats for Dashboard ───────────────────────────────────────────────────

@app.route("/api/stats/summary")
def api_summary():
    return jsonify({
        "livres":      query_one("SELECT COUNT(*) AS n FROM livre")["n"],
        "auteurs":     query_one("SELECT COUNT(*) AS n FROM auteur")["n"],
        "matieres":    query_one("SELECT COUNT(*) AS n FROM matiere")["n"],
        "editeurs":    query_one("SELECT COUNT(*) AS n FROM editeur")["n"],
        "exemplaires": query_one("SELECT COUNT(*) AS n FROM exemplaire")["n"],
        "lecteurs":    query_one("SELECT COUNT(*) AS n FROM lecteur")["n"],
        "prets_actifs":query_one("SELECT COUNT(*) AS n FROM pret WHERE statut='En cours'")["n"],
    })


@app.route("/api/stats/matieres")
def api_matieres():
    rows = query("""
        SELECT m.libelle AS label, COUNT(lm.id_livre) AS value
        FROM matiere m JOIN livre_matiere lm ON m.id_matiere=lm.id_matiere
        GROUP BY m.id_matiere ORDER BY value DESC LIMIT 15
    """)
    return jsonify(rows)


@app.route("/api/stats/annees")
def api_annees():
    rows = query("""
        SELECT annee AS label, COUNT(*) AS value
        FROM livre
        WHERE annee IS NOT NULL AND annee >= 1900 AND annee <= 2030
        GROUP BY annee ORDER BY annee
    """)
    return jsonify(rows)


@app.route("/api/stats/langues")
def api_langues():
    rows = query("""
        SELECT la.libelle AS label, COUNT(l.id_livre) AS value
        FROM langue la JOIN livre l ON la.id_langue=l.id_langue
        GROUP BY la.id_langue ORDER BY value DESC
    """)
    return jsonify(rows)


@app.route("/api/stats/editeurs")
def api_editeurs():
    rows = query("""
        SELECT e.nom AS label, COUNT(l.id_livre) AS value
        FROM editeur e JOIN livre l ON e.id_editeur=l.id_editeur
        GROUP BY e.id_editeur ORDER BY value DESC LIMIT 12
    """)
    return jsonify(rows)


@app.route("/api/stats/decennies")
def api_decennies():
    rows = query("""
        SELECT (annee/10)*10 AS decade,
               SUM(CASE WHEN source='BUF' THEN 1 ELSE 0 END) AS french,
               SUM(CASE WHEN source='BUA' THEN 1 ELSE 0 END) AS arabic
        FROM livre
        WHERE annee IS NOT NULL AND annee >= 1900 AND annee <= 2030
        GROUP BY decade ORDER BY decade
    """)
    return jsonify(rows)


@app.route("/api/stats/villes")
def api_villes():
    rows = query("""
        SELECT e.ville AS label, COUNT(l.id_livre) AS value
        FROM editeur e JOIN livre l ON e.id_editeur=l.id_editeur
        WHERE e.ville IS NOT NULL AND e.ville != ''
        GROUP BY e.ville ORDER BY value DESC LIMIT 15
    """)
    return jsonify(rows)


@app.route("/api/stats/prets_statut")
def api_prets_statut():
    rows = query("""
        SELECT statut AS label, COUNT(*) AS value FROM pret GROUP BY statut
    """)
    return jsonify(rows)


# ── Run ────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    app.run(debug=True, port=5000)
