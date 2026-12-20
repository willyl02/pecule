-- Pécule, version 17 du schéma (0.12.0) : les crédits rangés par rubrique et des types plus fins.
-- La rubrique dit où le crédit se range : « immobilier », « banque » (les crédits à la consommation de la banque) ou
-- « organisme » (organismes de crédit et cartes de magasin). Elle est déduite ici : la banque du foyer est le
-- prêteur de ses crédits immobiliers ; un crédit renouvelable d'un autre prêteur et une carte vont aux organismes.
-- On la change dans la fiche du crédit. Le type (famille) n'est plus contrôlé par la base : Pécule
-- connaît immobilier, consommation, auto, travaux, etudes, renouvelable, carte et autre.
-- La table est recréée (SQLite ne retire pas une contrainte) : renommée, recopiée, l'ancienne supprimée.

ALTER TABLE credits RENAME TO credits_ancien;

CREATE TABLE credits (
    id                INTEGER PRIMARY KEY,
    nom               TEXT NOT NULL UNIQUE CHECK (nom <> ''),
    famille           TEXT NOT NULL CHECK (famille <> ''),
    rubrique          TEXT NOT NULL DEFAULT 'banque' CHECK (rubrique IN ('immobilier', 'banque', 'organisme')),
    parent_id         INTEGER REFERENCES credits(id) ON DELETE CASCADE,
    preteur           TEXT NOT NULL DEFAULT '',
    reference         TEXT NOT NULL DEFAULT '',
    titulaires        TEXT NOT NULL DEFAULT '',
    capital_emprunte  INTEGER CHECK (capital_emprunte IS NULL OR capital_emprunte >= 0),
    restant_du        INTEGER NOT NULL DEFAULT 0 CHECK (restant_du >= 0),
    restant_au        TEXT,
    plafond           INTEGER CHECK (plafond IS NULL OR plafond >= 0),
    taux              REAL CHECK (taux IS NULL OR (taux >= 0 AND taux < 1)),
    taeg              REAL CHECK (taeg IS NULL OR (taeg >= 0 AND taeg < 1)),
    mensualite        INTEGER NOT NULL DEFAULT 0 CHECK (mensualite >= 0),
    jour              INTEGER CHECK (jour IS NULL OR jour BETWEEN 1 AND 31),
    prochaine_date    TEXT,
    prochain_montant  INTEGER CHECK (prochain_montant IS NULL OR prochain_montant >= 0),
    debut             TEXT,
    fin               TEXT,
    duree_mois        INTEGER CHECK (duree_mois IS NULL OR duree_mois > 0),
    assurance         INTEGER CHECK (assurance IS NULL OR assurance IN (0, 1)),
    compte            TEXT NOT NULL DEFAULT '',
    libelle_bancaire  TEXT NOT NULL DEFAULT '',
    details           TEXT NOT NULL DEFAULT '[]',
    ordre             INTEGER NOT NULL DEFAULT 0,
    cree_par          INTEGER REFERENCES personnes(id) ON DELETE SET NULL,
    cree_le           TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')),
    modifie_par       INTEGER REFERENCES personnes(id) ON DELETE SET NULL,
    modifie_le        TEXT
);

INSERT INTO credits (id, nom, famille, rubrique, parent_id, preteur, reference, titulaires, capital_emprunte,
                     restant_du, restant_au, plafond, taux, taeg, mensualite, jour, prochaine_date, prochain_montant,
                     debut, fin, duree_mois, assurance, compte, libelle_bancaire, details, ordre, cree_par, cree_le,
                     modifie_par, modifie_le)
SELECT id, nom, famille,
       CASE
         WHEN famille = 'immobilier' THEN 'immobilier'
         WHEN famille = 'carte' THEN 'organisme'
         WHEN preteur <> '' AND lower(preteur) IN (SELECT lower(i.preteur) FROM credits_ancien i
                                                   WHERE i.famille = 'immobilier' AND i.preteur <> '') THEN 'banque'
         WHEN famille = 'renouvelable' THEN 'organisme'
         ELSE 'banque'
       END,
       parent_id, preteur, reference, titulaires, capital_emprunte, restant_du, restant_au, plafond, taux, taeg,
       mensualite, jour, prochaine_date, prochain_montant, debut, fin, duree_mois, assurance, compte, libelle_bancaire,
       details, ordre, cree_par, cree_le, modifie_par, modifie_le
FROM credits_ancien ORDER BY parent_id IS NOT NULL, id;

-- une utilisation suit la rubrique de son crédit renouvelable
UPDATE credits SET rubrique = (SELECT p.rubrique FROM credits p WHERE p.id = credits.parent_id) WHERE parent_id IS NOT NULL;

DROP TABLE credits_ancien;
CREATE INDEX credits_parent ON credits (parent_id);
