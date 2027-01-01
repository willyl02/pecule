-- Pécule, version 39 du schéma.
-- Les récurrences à ne plus proposer ; et deux fiches de paie dans un mois : celle du mois, et celle d'un versement à part
-- (un intéressement, par exemple).

CREATE TABLE recurrences_ignorees (
    libelle   TEXT PRIMARY KEY,
    cree_par  INTEGER REFERENCES personnes(id) ON DELETE SET NULL,
    cree_le   TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime'))
) WITHOUT ROWID;

CREATE TABLE fiches_paie_neuve (
    id               INTEGER PRIMARY KEY,
    personne_id      INTEGER NOT NULL REFERENCES personnes(id) ON DELETE CASCADE,
    mois             TEXT NOT NULL CHECK (mois GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]'),
    a_part           INTEGER NOT NULL DEFAULT 0 CHECK (a_part IN (0, 1)),
    verse_le         TEXT,
    net_paye         INTEGER NOT NULL,
    brut             INTEGER,
    cotisations      INTEGER,
    employeur        INTEGER,
    net_avant_impot  INTEGER,
    impot            INTEGER,
    net_imposable    INTEGER,
    net_social       INTEGER,
    cout_total       INTEGER,
    base             INTEGER,
    taux_horaire     INTEGER,
    ecart            INTEGER NOT NULL DEFAULT 0,
    UNIQUE (personne_id, mois, a_part)
);
INSERT INTO fiches_paie_neuve (id, personne_id, mois, verse_le, net_paye, brut, cotisations, employeur, net_avant_impot, impot,
                               net_imposable, net_social, cout_total, base, taux_horaire, ecart)
    SELECT id, personne_id, mois, verse_le, net_paye, brut, cotisations, employeur, net_avant_impot, impot,
           net_imposable, net_social, cout_total, base, taux_horaire, ecart FROM fiches_paie;

CREATE TABLE fiches_paie_lignes_neuve (
    fiche_id  INTEGER NOT NULL REFERENCES fiches_paie_neuve(id) ON DELETE CASCADE,
    rang      INTEGER NOT NULL,
    partie    TEXT NOT NULL CHECK (partie IN ('brut', 'divers', 'saisie')),
    libelle   TEXT NOT NULL,
    quantite  INTEGER,
    montant   INTEGER NOT NULL,
    PRIMARY KEY (fiche_id, rang)
) WITHOUT ROWID;
INSERT INTO fiches_paie_lignes_neuve SELECT fiche_id, rang, partie, libelle, quantite, montant FROM fiches_paie_lignes;

DROP TABLE fiches_paie_lignes;
DROP TABLE fiches_paie;
ALTER TABLE fiches_paie_neuve RENAME TO fiches_paie;
ALTER TABLE fiches_paie_lignes_neuve RENAME TO fiches_paie_lignes;
