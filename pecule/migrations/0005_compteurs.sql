-- Pécule, version 5 du schéma : les compteurs d'eau et d'électricité et leurs factures (lot 5).
-- Deux compteurs fixes, avec leurs réglages (dérives par an, mensualité en cours, sous-catégorie rattachée, désignée
-- par son nom). Une facture reçue par ligne : les projections se recalculent à la lecture (compteurs.py). Les index
-- de départ ne se saisissent que pour la première facture ou un compteur remplacé : les autres partent de l'index
-- de fin de la facture précédente. Montants en centimes (NULL = non saisi), index en unités entières.

CREATE TABLE compteurs (
    id              TEXT PRIMARY KEY CHECK (id IN ('eau', 'electricite')),
    categorie       TEXT,
    sous_categorie  TEXT,
    derive_prix     REAL NOT NULL DEFAULT 0,
    derive_volume   REAL NOT NULL DEFAULT 0,
    mensualite      INTEGER,
    modifie_par     INTEGER REFERENCES personnes(id) ON DELETE SET NULL,
    modifie_le      TEXT
);

INSERT INTO compteurs (id) VALUES ('eau'), ('electricite');

CREATE TABLE factures (
    id              INTEGER PRIMARY KEY,
    compteur        TEXT NOT NULL REFERENCES compteurs(id),
    date_facture    TEXT NOT NULL,
    debut           TEXT,
    fin             TEXT NOT NULL,
    index_depart    INTEGER,
    index_fin       INTEGER NOT NULL,
    index_depart_2  INTEGER,
    index_fin_2     INTEGER,
    eau             INTEGER,
    assainissement  INTEGER,
    organismes      INTEGER,
    regularisation  INTEGER,
    abonnement      INTEGER,
    consommation    INTEGER,
    services        INTEGER,
    taxes           INTEGER,
    tva             INTEGER,
    total_facture   INTEGER,
    mensualite      INTEGER,
    reglees         INTEGER,
    exceptionnelle  INTEGER NOT NULL DEFAULT 0 CHECK (exceptionnelle IN (0, 1)),
    commentaire     TEXT NOT NULL DEFAULT '',
    cree_par        INTEGER REFERENCES personnes(id) ON DELETE SET NULL,
    cree_le         TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')),
    modifie_par     INTEGER REFERENCES personnes(id) ON DELETE SET NULL,
    modifie_le      TEXT,
    UNIQUE (compteur, fin)
);
