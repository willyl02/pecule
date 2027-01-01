-- Pécule, version 28 du schéma : les virements d'un compte à l'autre (ou avec un livret), notés d'avance et guettés au
-- relevé. Un virement n'écrit rien au journal : chaque côté qui passe par un compte se relie à sa ligne quand elle arrive.
-- `avant` garde le classement de la ligne avant le virement, pour le rendre si ce n'était pas la bonne.

CREATE TABLE virements (
    id              INTEGER PRIMARY KEY,
    date            TEXT NOT NULL,
    montant         INTEGER NOT NULL CHECK (montant > 0),
    de_compte_id    INTEGER REFERENCES comptes(id) ON DELETE CASCADE,
    de_livret_id    INTEGER REFERENCES livrets(id) ON DELETE CASCADE,
    vers_compte_id  INTEGER REFERENCES comptes(id) ON DELETE CASCADE,
    vers_livret_id  INTEGER REFERENCES livrets(id) ON DELETE CASCADE,
    note            TEXT NOT NULL DEFAULT '',
    cree_par        INTEGER REFERENCES personnes(id) ON DELETE SET NULL,
    cree_le         TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')),
    CHECK ((de_compte_id IS NULL) <> (de_livret_id IS NULL)),
    CHECK ((vers_compte_id IS NULL) <> (vers_livret_id IS NULL))
);

CREATE TABLE virements_operations (
    virement_id   INTEGER NOT NULL REFERENCES virements(id) ON DELETE CASCADE,
    cote          TEXT NOT NULL CHECK (cote IN ('depart', 'arrivee')),
    operation_id  INTEGER NOT NULL UNIQUE REFERENCES operations(id) ON DELETE CASCADE,
    avant         TEXT,
    PRIMARY KEY (virement_id, cote)
);

CREATE TABLE virements_ecartes (
    virement_id   INTEGER NOT NULL REFERENCES virements(id) ON DELETE CASCADE,
    operation_id  INTEGER NOT NULL REFERENCES operations(id) ON DELETE CASCADE,
    PRIMARY KEY (virement_id, operation_id)
);
