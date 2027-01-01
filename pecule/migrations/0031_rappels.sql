-- Pécule, version 31 du schéma : les rappels du foyer (une fois, ou tous les tant de mois) et les garanties des achats.
-- Un rappel garde sa première date (`depart`) : les suivantes s'en déduisent, sans glisser d'un mois court à l'autre.
-- `fait` est la dernière de ces dates cochée « fait ». Une garantie peut se relier à l'opération de l'achat ; aucune
-- facture n'est gardée.

CREATE TABLE rappels (
    id           INTEGER PRIMARY KEY,
    titre        TEXT NOT NULL,
    depart       TEXT NOT NULL,
    rythme       INTEGER NOT NULL DEFAULT 0 CHECK (rythme >= 0),
    avant        INTEGER NOT NULL DEFAULT 7 CHECK (avant >= 0),
    montant      INTEGER CHECK (montant > 0),
    note         TEXT NOT NULL DEFAULT '',
    pour_id      INTEGER REFERENCES personnes(id) ON DELETE SET NULL,
    fait         TEXT,
    cree_par     INTEGER REFERENCES personnes(id) ON DELETE SET NULL,
    cree_le      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime'))
);

CREATE TABLE garanties (
    id            INTEGER PRIMARY KEY,
    objet         TEXT NOT NULL,
    achat         TEXT NOT NULL,
    mois          INTEGER NOT NULL CHECK (mois BETWEEN 1 AND 360),
    montant       INTEGER CHECK (montant > 0),
    vendeur       TEXT NOT NULL DEFAULT '',
    note          TEXT NOT NULL DEFAULT '',
    operation_id  INTEGER REFERENCES operations(id) ON DELETE SET NULL,
    cree_par      INTEGER REFERENCES personnes(id) ON DELETE SET NULL,
    cree_le       TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime'))
);
