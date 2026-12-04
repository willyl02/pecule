-- Pécule, version 1 du schéma : le socle.
-- Montants en centimes entiers. Dates en texte ISO AAAA-MM-JJ, instants en AAAA-MM-JJTHH:MM:SS.
-- Catégories, sous-catégories et comptes sont désignés PAR LEUR NOM dans les opérations, les règles et
-- les correspondances (comme dans le classeur) : une valeur « hors liste » se garde ; un renommage se
-- propage par mise à jour.

CREATE TABLE personnes (
    id     INTEGER PRIMARY KEY,
    nom    TEXT NOT NULL UNIQUE,
    ce_pc  INTEGER NOT NULL DEFAULT 0 CHECK (ce_pc IN (0, 1))
);

CREATE TABLE identites (
    login        TEXT PRIMARY KEY CHECK (login = lower(login)),
    personne_id  INTEGER NOT NULL REFERENCES personnes(id) ON DELETE CASCADE
);

CREATE TABLE preferences (
    personne_id  INTEGER NOT NULL REFERENCES personnes(id) ON DELETE CASCADE,
    cle          TEXT NOT NULL,
    valeur       TEXT,
    PRIMARY KEY (personne_id, cle)
);

CREATE TABLE meta (
    cle     TEXT PRIMARY KEY,
    valeur  TEXT
);

CREATE TABLE comptes (
    id             INTEGER PRIMARY KEY,
    nom            TEXT NOT NULL UNIQUE,
    nature         TEXT NOT NULL DEFAULT 'courant' CHECK (nature IN ('courant', 'carte', 'epargne', 'autre')),
    numero_compte  TEXT,
    numero_carte   TEXT CHECK (numero_carte IS NULL OR numero_carte GLOB '[0-9][0-9][0-9][0-9]'),
    decouvert      INTEGER NOT NULL DEFAULT 0 CHECK (decouvert >= 0),
    ordre          INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE categories (
    id               INTEGER PRIMARY KEY,
    nom              TEXT NOT NULL UNIQUE,
    type             TEXT NOT NULL CHECK (type IN ('Revenu', 'Dépense', 'Revenu / Dépense')),
    nature           TEXT CHECK (nature IS NULL OR nature IN ('Besoin', 'Envie', 'Épargne')),
    budget_variable  INTEGER NOT NULL DEFAULT 0 CHECK (budget_variable IN (0, 1)),
    ordre            INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE sous_categories (
    id            INTEGER PRIMARY KEY,
    categorie_id  INTEGER NOT NULL REFERENCES categories(id) ON DELETE CASCADE,
    nom           TEXT NOT NULL,
    ordre         INTEGER NOT NULL DEFAULT 0,
    UNIQUE (categorie_id, nom)
);

CREATE TABLE periodicites (
    id                INTEGER PRIMARY KEY,
    nom               TEXT NOT NULL UNIQUE,
    occurrences       INTEGER NOT NULL CHECK (occurrences > 0),
    premier_mois      INTEGER CHECK (premier_mois IS NULL OR premier_mois BETWEEN 1 AND 12),
    mois_consecutifs  INTEGER NOT NULL DEFAULT 0 CHECK (mois_consecutifs IN (0, 1)),
    ordre             INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE hypotheses (
    cle          TEXT PRIMARY KEY,
    libelle      TEXT NOT NULL DEFAULT '',
    valeur       REAL,
    commentaire  TEXT NOT NULL DEFAULT ''
);

CREATE TABLE regles (
    id              INTEGER PRIMARY KEY,
    mot_cle         TEXT NOT NULL UNIQUE CHECK (mot_cle <> '' AND mot_cle = upper(mot_cle)),
    categorie       TEXT NOT NULL,
    sous_categorie  TEXT NOT NULL DEFAULT '',
    ordre           INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE correspondances (
    id              INTEGER PRIMARY KEY,
    cat_banque      TEXT NOT NULL,
    sc_banque       TEXT NOT NULL DEFAULT '',   -- '' = toutes les sous-catégories de la banque
    categorie       TEXT NOT NULL,
    sous_categorie  TEXT NOT NULL DEFAULT '',
    UNIQUE (cat_banque, sc_banque)
);

CREATE TABLE imports (
    id           INTEGER PRIMARY KEY,
    date_import  TEXT NOT NULL,
    source       TEXT NOT NULL DEFAULT '',
    debut        TEXT,
    fin          TEXT,
    lignes       INTEGER NOT NULL DEFAULT 0,
    montant      INTEGER NOT NULL DEFAULT 0,
    fichier      TEXT NOT NULL DEFAULT '',
    remarque     TEXT NOT NULL DEFAULT '',
    personne_id  INTEGER REFERENCES personnes(id) ON DELETE SET NULL
);

CREATE TABLE operations (
    id              INTEGER PRIMARY KEY,
    date            TEXT NOT NULL,
    type            TEXT NOT NULL CHECK (type IN ('Revenu', 'Dépense')),
    categorie       TEXT NOT NULL DEFAULT 'À classer',
    sous_categorie  TEXT NOT NULL DEFAULT 'À classer',
    libelle         TEXT NOT NULL DEFAULT '',
    montant         INTEGER NOT NULL CHECK (montant >= 0),
    compte          TEXT NOT NULL DEFAULT '',
    pointee         INTEGER NOT NULL DEFAULT 0 CHECK (pointee IN (0, 1)),
    recurrente      INTEGER NOT NULL DEFAULT 0 CHECK (recurrente IN (0, 1)),
    commentaire     TEXT NOT NULL DEFAULT '',
    budget          INTEGER NOT NULL DEFAULT 1 CHECK (budget IN (0, 1)),
    date_reglement  TEXT,
    reference       TEXT NOT NULL DEFAULT '',
    import_id       INTEGER REFERENCES imports(id) ON DELETE SET NULL,
    classee_main    INTEGER NOT NULL DEFAULT 0 CHECK (classee_main IN (0, 1)),
    cree_par        INTEGER REFERENCES personnes(id) ON DELETE SET NULL,
    cree_le         TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')),
    modifie_par     INTEGER REFERENCES personnes(id) ON DELETE SET NULL,
    modifie_le      TEXT
);
CREATE INDEX operations_date ON operations (date);
CREATE INDEX operations_compte ON operations (compte);
CREATE INDEX operations_categorie ON operations (categorie, sous_categorie);

CREATE TABLE paypal (
    id                   INTEGER PRIMARY KEY,
    date                 TEXT NOT NULL,
    heure                TEXT NOT NULL DEFAULT '',
    marchand             TEXT NOT NULL DEFAULT '',
    nature               TEXT NOT NULL DEFAULT 'Autre',
    type_paypal          TEXT NOT NULL DEFAULT '',
    etat                 TEXT NOT NULL DEFAULT '',
    montant              INTEGER NOT NULL,          -- signé, comme dans l'export PayPal
    numero               TEXT NOT NULL,
    categorie            TEXT,
    sous_categorie       TEXT,
    correspondance_date  TEXT,
    ecart_jours          INTEGER,
    import_id            INTEGER REFERENCES imports(id) ON DELETE SET NULL,
    UNIQUE (numero, type_paypal, etat, heure)
);

CREATE TABLE actions (
    id           INTEGER PRIMARY KEY,
    quand        TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')),
    personne_id  INTEGER REFERENCES personnes(id) ON DELETE SET NULL,
    quoi         TEXT NOT NULL,
    detail       TEXT NOT NULL DEFAULT ''
);
CREATE INDEX actions_quand ON actions (quand);
