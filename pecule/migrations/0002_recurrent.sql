-- Pécule, version 2 du schéma : le récurrent, la prévision, le rapprochement (lot 2).
-- Montants en centimes. Catégories, sous-catégories, périodicités et comptes désignés par leur nom (voir 0001).

CREATE TABLE charges (
    id                INTEGER PRIMARY KEY,
    libelle           TEXT NOT NULL CHECK (libelle <> ''),
    categorie         TEXT NOT NULL DEFAULT '',
    sous_categorie    TEXT NOT NULL DEFAULT '',
    montant           INTEGER CHECK (montant IS NULL OR montant >= 0),   -- par échéance
    periodicite       TEXT NOT NULL DEFAULT '',
    jour              INTEGER CHECK (jour IS NULL OR jour BETWEEN 1 AND 31),
    commentaire       TEXT NOT NULL DEFAULT '',
    projection        INTEGER NOT NULL DEFAULT 1 CHECK (projection IN (0, 1)),
    prevision         INTEGER NOT NULL DEFAULT 1 CHECK (prevision IN (0, 1)),
    libelle_bancaire  TEXT NOT NULL DEFAULT '',
    premier_mois      INTEGER CHECK (premier_mois IS NULL OR premier_mois BETWEEN 1 AND 12),
    doublon_verifie   INTEGER NOT NULL DEFAULT 0 CHECK (doublon_verifie IN (0, 1)),
    ordre             INTEGER NOT NULL DEFAULT 0,
    cree_par          INTEGER REFERENCES personnes(id) ON DELETE SET NULL,
    cree_le           TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')),
    modifie_par       INTEGER REFERENCES personnes(id) ON DELETE SET NULL,
    modifie_le        TEXT
);

CREATE TABLE revenus (
    id                INTEGER PRIMARY KEY,
    libelle           TEXT NOT NULL CHECK (libelle <> ''),
    categorie         TEXT NOT NULL DEFAULT '',
    sous_categorie    TEXT NOT NULL DEFAULT '',
    montant           INTEGER CHECK (montant IS NULL OR montant >= 0),
    periodicite       TEXT NOT NULL DEFAULT '',
    jour              INTEGER CHECK (jour IS NULL OR jour BETWEEN 1 AND 31),
    commentaire       TEXT NOT NULL DEFAULT '',
    projection        INTEGER NOT NULL DEFAULT 1 CHECK (projection IN (0, 1)),
    ordre             INTEGER NOT NULL DEFAULT 0,
    cree_par          INTEGER REFERENCES personnes(id) ON DELETE SET NULL,
    cree_le           TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')),
    modifie_par       INTEGER REFERENCES personnes(id) ON DELETE SET NULL,
    modifie_le        TEXT
);

-- Paiements en plusieurs fois : ils alimentent l'échéancier directement, jusqu'à leur dernière échéance.
CREATE TABLE echelonnes (
    id                 INTEGER PRIMARY KEY,
    marchand           TEXT NOT NULL CHECK (marchand <> ''),
    montant_total      INTEGER NOT NULL CHECK (montant_total > 0),
    echeances          INTEGER NOT NULL CHECK (echeances BETWEEN 2 AND 24),
    premiere_echeance  TEXT NOT NULL,
    categorie          TEXT NOT NULL DEFAULT '',
    sous_categorie     TEXT NOT NULL DEFAULT '',
    paye_via           TEXT NOT NULL DEFAULT '',
    cree_par           INTEGER REFERENCES personnes(id) ON DELETE SET NULL,
    cree_le            TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')),
    modifie_par        INTEGER REFERENCES personnes(id) ON DELETE SET NULL,
    modifie_le         TEXT
);

-- Prévision annuelle. Postes : revenu (une catégorie), autres_revenus, charges, budget (une catégorie),
-- debits_differes ; la catégorie n'est renseignée que pour revenu et budget.
CREATE TABLE prevision_modes (
    annee  INTEGER NOT NULL,
    mois   INTEGER NOT NULL CHECK (mois BETWEEN 1 AND 12),
    mode   TEXT NOT NULL CHECK (mode IN ('Auto', 'Réel', 'Simulation')),
    PRIMARY KEY (annee, mois)
);

CREATE TABLE prevision_reglages (
    annee      INTEGER NOT NULL,
    poste      TEXT NOT NULL CHECK (poste IN ('revenu', 'autres_revenus', 'charges', 'budget', 'debits_differes')),
    categorie  TEXT NOT NULL DEFAULT '',
    valeur     INTEGER NOT NULL,
    PRIMARY KEY (annee, poste, categorie)
);

CREATE TABLE prevision_saisies (
    annee      INTEGER NOT NULL,
    poste      TEXT NOT NULL CHECK (poste IN ('revenu', 'autres_revenus', 'charges', 'budget', 'debits_differes')),
    categorie  TEXT NOT NULL DEFAULT '',
    mois       INTEGER NOT NULL CHECK (mois BETWEEN 1 AND 12),
    valeur     INTEGER NOT NULL,
    PRIMARY KEY (annee, poste, categorie, mois)
);

-- Rapprochement bancaire, par compte (le compte suivi est meta.compte_rapproche). Soldes signés.
CREATE TABLE rapprochements (
    compte        TEXT PRIMARY KEY,
    solde_depart  INTEGER NOT NULL DEFAULT 0,
    solde_releve  INTEGER,
    modifie_par   INTEGER REFERENCES personnes(id) ON DELETE SET NULL,
    modifie_le    TEXT
);
