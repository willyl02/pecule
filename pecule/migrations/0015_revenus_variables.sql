-- Pécule, version 15 du schéma : les revenus irréguliers. Un revenu coché « variable » (un salaire qui change d'un
-- mois à l'autre : primes, treizième mois…) a un montant prévu par mois et par année ; un mois sans montant prévu
-- reprend le montant habituel du revenu. Supprimer le revenu supprime ses montants du mois. Le libellé bancaire
-- (un mot du virement, comme pour les charges) sert à reprendre du journal ce qui a été réellement reçu.

ALTER TABLE revenus ADD COLUMN variable INTEGER NOT NULL DEFAULT 0 CHECK (variable IN (0, 1));
ALTER TABLE revenus ADD COLUMN libelle_bancaire TEXT NOT NULL DEFAULT '';

CREATE TABLE revenus_mois (
    revenu_id  INTEGER NOT NULL REFERENCES revenus(id) ON DELETE CASCADE,
    annee      INTEGER NOT NULL,
    mois       INTEGER NOT NULL CHECK (mois BETWEEN 1 AND 12),
    montant    INTEGER NOT NULL CHECK (montant >= 0),
    PRIMARY KEY (revenu_id, annee, mois)
);
