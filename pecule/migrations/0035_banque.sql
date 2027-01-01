-- Pécule, version 35 du schéma : la connexion à la banque, en complément des relevés. Ce qu'elle lit reste ici, à part du
-- journal : chaque lecture remplace la précédente, et une opération cesse d'attendre quand un relevé importé l'apporte.
-- `empreinte` reconnaît un compte d'une autorisation à la suivante (`uid`, lui, change) ; de l'IBAN, seule la fin est gardée.

CREATE TABLE banque_connexions (
    id               INTEGER PRIMARY KEY,
    banque           TEXT NOT NULL,
    session          TEXT NOT NULL,
    valide_jusqu_au  TEXT NOT NULL,
    finie            INTEGER NOT NULL DEFAULT 0 CHECK (finie IN (0, 1)),
    lue_le           TEXT,
    essai_le         TEXT,
    erreur           TEXT,
    personne_id      INTEGER REFERENCES personnes(id) ON DELETE SET NULL,
    cree_le          TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime'))
);

CREATE TABLE banque_comptes (
    id            INTEGER PRIMARY KEY,
    connexion_id  INTEGER NOT NULL REFERENCES banque_connexions(id) ON DELETE CASCADE,
    uid           TEXT NOT NULL,
    empreinte     TEXT NOT NULL,
    nom           TEXT NOT NULL DEFAULT '',
    fin_iban      TEXT NOT NULL DEFAULT '',
    compte_id     INTEGER REFERENCES comptes(id) ON DELETE SET NULL,
    livret_id     INTEGER REFERENCES livrets(id) ON DELETE SET NULL,
    solde         INTEGER,
    solde_au      TEXT,
    solde_sur     INTEGER NOT NULL DEFAULT 0 CHECK (solde_sur IN (0, 1)),   -- solde comptable : comparable à celui de Pécule
    UNIQUE (connexion_id, empreinte),
    CHECK (compte_id IS NULL OR livret_id IS NULL)
);

CREATE TABLE banque_operations (
    id                INTEGER PRIMARY KEY,
    banque_compte_id  INTEGER NOT NULL REFERENCES banque_comptes(id) ON DELETE CASCADE,
    date              TEXT NOT NULL,             -- pour une carte : le jour de l'achat, pas celui du débit
    libelle           TEXT NOT NULL,
    montant           INTEGER NOT NULL,          -- signé
    carte             INTEGER NOT NULL CHECK (carte IN (0, 1)),
    passee            INTEGER NOT NULL CHECK (passee IN (0, 1))              -- 0 : annoncée, pas encore débitée
);
CREATE INDEX banque_operations_compte ON banque_operations (banque_compte_id, date);
