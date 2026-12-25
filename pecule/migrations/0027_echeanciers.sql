-- Pécule, version 27 du schéma : l'échéancier d'une charge, lu sur sa facture (le solde, puis les mensualités, à leurs
-- dates). Un mois présent ici remplace la périodicité de la charge ; un montant de 0 dit que rien ne tombe ce mois-là.

CREATE TABLE charges_echeances (
    charge_id  INTEGER NOT NULL REFERENCES charges(id) ON DELETE CASCADE,
    jour       TEXT NOT NULL,
    montant    INTEGER NOT NULL CHECK (montant >= 0),
    solde      INTEGER NOT NULL DEFAULT 0 CHECK (solde IN (0, 1)),
    PRIMARY KEY (charge_id, jour, solde)
);
