-- Pécule, version 20 du schéma : les remboursements anticipés d'un crédit. Une somme remboursée en plus des échéances,
-- à une date ; elle réduit la durée (la mensualité ne change pas) ou la mensualité (la fin ne change pas). Comptée
-- dans l'échéancier si elle est postérieure au « restant dû au » du crédit (avant, le chiffre de la banque la contient
-- déjà). Surveillée, Pécule cherche au journal l'opération qui la porte (`operation_id` une fois retrouvée).

CREATE TABLE credits_anticipes (
    id            INTEGER PRIMARY KEY,
    credit_id     INTEGER NOT NULL REFERENCES credits(id) ON DELETE CASCADE,
    date          TEXT NOT NULL,
    montant       INTEGER NOT NULL CHECK (montant > 0),
    effet         TEXT NOT NULL DEFAULT 'duree' CHECK (effet IN ('duree', 'mensualite')),
    surveiller    INTEGER NOT NULL DEFAULT 1 CHECK (surveiller IN (0, 1)),
    operation_id  INTEGER REFERENCES operations(id) ON DELETE SET NULL,
    cree_par      INTEGER REFERENCES personnes(id) ON DELETE SET NULL,
    cree_le       TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime'))
);
CREATE INDEX credits_anticipes_credit ON credits_anticipes (credit_id);
