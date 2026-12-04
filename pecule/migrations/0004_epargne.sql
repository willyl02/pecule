-- Pécule, version 4 du schéma : les livrets d'épargne (lot 4).
-- Un livret est rattaché à un couple (catégorie, sous-catégorie) désigné par son nom : un renommage suit, la
-- suppression d'une sous-catégorie rattachée est refusée. Le couple est unique à l'enregistrement (epargne.py),
-- pas en base : une fusion de sous-catégories ne doit pas échouer sur une contrainte.
-- Le solde au 1er janvier et le solde relevé se saisissent par année.

CREATE TABLE livrets (
    id              INTEGER PRIMARY KEY,
    titulaire       TEXT NOT NULL CHECK (titulaire <> ''),
    categorie       TEXT NOT NULL,
    sous_categorie  TEXT NOT NULL,
    ordre           INTEGER NOT NULL DEFAULT 0,
    cree_par        INTEGER REFERENCES personnes(id) ON DELETE SET NULL,
    cree_le         TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')),
    modifie_par     INTEGER REFERENCES personnes(id) ON DELETE SET NULL,
    modifie_le      TEXT
);

CREATE TABLE livrets_soldes (
    livret_id     INTEGER NOT NULL REFERENCES livrets(id) ON DELETE CASCADE,
    annee         INTEGER NOT NULL,
    solde_debut   INTEGER CHECK (solde_debut IS NULL OR solde_debut >= 0),
    solde_releve  INTEGER CHECK (solde_releve IS NULL OR solde_releve >= 0),
    modifie_par   INTEGER REFERENCES personnes(id) ON DELETE SET NULL,
    modifie_le    TEXT,
    PRIMARY KEY (livret_id, annee)
);
