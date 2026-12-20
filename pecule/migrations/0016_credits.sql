-- Pécule, version 16 du schéma : les crédits (0.11.0). Un crédit immobilier, un prêt personnel, un crédit
-- renouvelable ou une carte de crédit : ce qui reste dû à une date, la mensualité, le taux, les dates du contrat. Une
-- « utilisation » (un achat payé en plusieurs fois sur un crédit renouvelable) est un crédit rattaché à son crédit
-- renouvelable (`parent_id`) : elle a son propre échéancier et ne compte pas deux fois dans les totaux. Le libellé
-- bancaire (un mot du prélèvement, comme pour les charges) retrouve les échéances payées dans le journal. Les autres
-- informations du contrat (type, reports restants…) sont des paires libellé / valeur, en JSON.

CREATE TABLE credits (
    id                INTEGER PRIMARY KEY,
    nom               TEXT NOT NULL UNIQUE CHECK (nom <> ''),
    famille           TEXT NOT NULL CHECK (famille IN ('immobilier', 'consommation', 'renouvelable', 'carte')),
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
CREATE INDEX credits_parent ON credits (parent_id);
