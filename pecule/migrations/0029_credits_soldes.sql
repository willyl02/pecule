-- Pécule, version 29 du schéma : un remboursement anticipé peut solder le crédit, tout de suite (« solde ») ou après un
-- dernier prélèvement déjà prévu (« solde_apres »). SQLite ne change pas un CHECK : la table est refaite à l'identique.

CREATE TABLE credits_anticipes_neuve (
    id            INTEGER PRIMARY KEY,
    credit_id     INTEGER NOT NULL REFERENCES credits(id) ON DELETE CASCADE,
    date          TEXT NOT NULL,
    montant       INTEGER NOT NULL CHECK (montant > 0),
    effet         TEXT NOT NULL DEFAULT 'duree' CHECK (effet IN ('duree', 'mensualite', 'solde', 'solde_apres')),
    surveiller    INTEGER NOT NULL DEFAULT 1 CHECK (surveiller IN (0, 1)),
    operation_id  INTEGER REFERENCES operations(id) ON DELETE SET NULL,
    cree_par      INTEGER REFERENCES personnes(id) ON DELETE SET NULL,
    cree_le       TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime'))
);
INSERT INTO credits_anticipes_neuve (id, credit_id, date, montant, effet, surveiller, operation_id, cree_par, cree_le)
    SELECT id, credit_id, date, montant, effet, surveiller, operation_id, cree_par, cree_le FROM credits_anticipes;
DROP TABLE credits_anticipes;
ALTER TABLE credits_anticipes_neuve RENAME TO credits_anticipes;
CREATE INDEX credits_anticipes_credit ON credits_anticipes (credit_id);
