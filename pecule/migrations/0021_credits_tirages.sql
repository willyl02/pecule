-- Pécule, version 21 du schéma : les utilisations d'une réserve (crédit renouvelable ou carte avec sa propre
-- mensualité). Utiliser la réserve ajoute le montant au restant dû estimé ce jour-là et fixe la nouvelle mensualité :
-- le crédit repart de là (restant dû, date, mensualité, prochaine échéance). `avant` garde ce qu'il était, pour
-- annuler la dernière utilisation ; `total` est le restant dû juste après (le départ de la barre « remboursé »).
-- Une réserve sans mensualité propre reçoit plutôt un achat en plusieurs fois (un crédit rattaché).

CREATE TABLE credits_tirages (
    id          INTEGER PRIMARY KEY,
    credit_id   INTEGER NOT NULL REFERENCES credits(id) ON DELETE CASCADE,
    date        TEXT NOT NULL,
    montant     INTEGER NOT NULL CHECK (montant > 0),
    mensualite  INTEGER NOT NULL CHECK (mensualite > 0),
    duree_mois  INTEGER,
    total       INTEGER NOT NULL,
    avant       TEXT NOT NULL,
    cree_par    INTEGER REFERENCES personnes(id) ON DELETE SET NULL,
    cree_le     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime'))
);
CREATE INDEX credits_tirages_credit ON credits_tirages (credit_id);
