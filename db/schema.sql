-- ============================================================
-- SIGB – Système Intégré de Gestion de Bibliothèque
-- Database Schema (SQLite)
-- ============================================================

PRAGMA foreign_keys = ON;

-- ------------------------------------------------------------
-- LANGUE
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS langue (
    id_langue   INTEGER PRIMARY KEY AUTOINCREMENT,
    libelle     TEXT NOT NULL UNIQUE
);

-- ------------------------------------------------------------
-- EDITEUR (publisher)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS editeur (
    id_editeur  INTEGER PRIMARY KEY AUTOINCREMENT,
    nom         TEXT NOT NULL,
    ville       TEXT,
    UNIQUE(nom, ville)
);

-- ------------------------------------------------------------
-- MATIERE (subject / Dewey class)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS matiere (
    id_matiere  INTEGER PRIMARY KEY AUTOINCREMENT,
    libelle     TEXT NOT NULL UNIQUE
);

-- ------------------------------------------------------------
-- AUTEUR (author)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS auteur (
    id_auteur   INTEGER PRIMARY KEY AUTOINCREMENT,
    nom         TEXT NOT NULL UNIQUE
);

-- ------------------------------------------------------------
-- LIVRE (book)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS livre (
    id_livre    INTEGER PRIMARY KEY AUTOINCREMENT,
    cote        TEXT NOT NULL UNIQUE,
    titre       TEXT NOT NULL,
    annee       INTEGER,
    nb_pages    INTEGER,
    id_editeur  INTEGER REFERENCES editeur(id_editeur) ON DELETE SET NULL,
    id_langue   INTEGER REFERENCES langue(id_langue)   ON DELETE SET NULL,
    source      TEXT CHECK(source IN ('BUF','BUA','MANUAL')) DEFAULT 'MANUAL'
);

-- ------------------------------------------------------------
-- LIVRE_AUTEUR  (M:N junction)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS livre_auteur (
    id_livre    INTEGER NOT NULL REFERENCES livre(id_livre)   ON DELETE CASCADE,
    id_auteur   INTEGER NOT NULL REFERENCES auteur(id_auteur) ON DELETE CASCADE,
    PRIMARY KEY (id_livre, id_auteur)
);

-- ------------------------------------------------------------
-- LIVRE_MATIERE (M:N junction)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS livre_matiere (
    id_livre    INTEGER NOT NULL REFERENCES livre(id_livre)   ON DELETE CASCADE,
    id_matiere  INTEGER NOT NULL REFERENCES matiere(id_matiere) ON DELETE CASCADE,
    PRIMARY KEY (id_livre, id_matiere)
);

-- ------------------------------------------------------------
-- EXEMPLAIRE (physical copy of a book)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS exemplaire (
    id_exemplaire   INTEGER PRIMARY KEY AUTOINCREMENT,
    id_livre        INTEGER NOT NULL REFERENCES livre(id_livre) ON DELETE CASCADE,
    code_inventaire TEXT NOT NULL UNIQUE,
    etat            TEXT CHECK(etat IN ('Disponible','Emprunte','En réparation','Perdu')) DEFAULT 'Disponible'
);

-- ------------------------------------------------------------
-- LECTEUR (library member / reader)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS lecteur (
    id_lecteur      INTEGER PRIMARY KEY AUTOINCREMENT,
    nom             TEXT NOT NULL,
    prenom          TEXT NOT NULL,
    email           TEXT UNIQUE,
    telephone       TEXT,
    type_lecteur    TEXT CHECK(type_lecteur IN ('Etudiant','Enseignant','Personnel','Externe')) DEFAULT 'Etudiant',
    date_inscription TEXT DEFAULT (date('now'))
);

-- ------------------------------------------------------------
-- PRET (loan)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS pret (
    id_pret                 INTEGER PRIMARY KEY AUTOINCREMENT,
    id_exemplaire           INTEGER NOT NULL REFERENCES exemplaire(id_exemplaire) ON DELETE RESTRICT,
    id_lecteur              INTEGER NOT NULL REFERENCES lecteur(id_lecteur)       ON DELETE RESTRICT,
    date_pret               TEXT NOT NULL DEFAULT (date('now')),
    date_retour_prevue      TEXT NOT NULL,
    date_retour_effective   TEXT,
    statut                  TEXT CHECK(statut IN ('En cours','Retourne','En retard')) DEFAULT 'En cours'
);

-- ------------------------------------------------------------
-- Useful views for reporting
-- ------------------------------------------------------------
CREATE VIEW IF NOT EXISTS v_livres_complet AS
SELECT
    l.id_livre,
    l.cote,
    l.titre,
    l.annee,
    l.nb_pages,
    l.source,
    e.nom   AS editeur,
    e.ville AS ville_edition,
    la.libelle AS langue,
    GROUP_CONCAT(DISTINCT a.nom)  AS auteurs,
    GROUP_CONCAT(DISTINCT m.libelle) AS matieres
FROM livre l
LEFT JOIN editeur  e  ON l.id_editeur = e.id_editeur
LEFT JOIN langue   la ON l.id_langue  = la.id_langue
LEFT JOIN livre_auteur  lau ON l.id_livre = lau.id_livre
LEFT JOIN auteur   a  ON lau.id_auteur = a.id_auteur
LEFT JOIN livre_matiere lma ON l.id_livre = lma.id_livre
LEFT JOIN matiere  m  ON lma.id_matiere = m.id_matiere
GROUP BY l.id_livre;

CREATE VIEW IF NOT EXISTS v_prets_actifs AS
SELECT
    p.id_pret,
    l.nom || ' ' || l.prenom AS lecteur,
    liv.titre,
    liv.cote,
    ex.code_inventaire,
    p.date_pret,
    p.date_retour_prevue,
    p.statut
FROM pret p
JOIN exemplaire ex ON p.id_exemplaire = ex.id_exemplaire
JOIN livre      liv ON ex.id_livre    = liv.id_livre
JOIN lecteur    l   ON p.id_lecteur   = l.id_lecteur
WHERE p.statut IN ('En cours','En retard');
