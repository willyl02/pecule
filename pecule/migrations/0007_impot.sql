-- Pécule, version 7 du schéma : les avis d'impôt sur le revenu (lot 5), une ligne par année de revenus.
-- Montants en centimes, signés comme sur l'avis (décote, réductions et crédits négatifs ; solde > 0 à payer, < 0
-- remboursé) ; NULL = non saisi. Les déclarants restent « 1 » et « 2 » : aucun nom.

CREATE TABLE impot_revenu (
    annee                 INTEGER PRIMARY KEY,
    avis_en               INTEGER,
    parts                 REAL,
    taux_marginal         REAL,
    salaires_1            INTEGER,
    salaires_2            INTEGER,
    revenu_imposable      INTEGER,
    revenu_fiscal         INTEGER,
    impot_net             INTEGER,
    solde                 INTEGER,
    heures_sup_1          INTEGER,
    heures_sup_2          INTEGER,
    prime_partage         INTEGER,
    bareme                INTEGER,
    decote                INTEGER,
    reduction             INTEGER,
    reprise_avance        INTEGER,
    credit_garde          INTEGER,
    credit_modernisation  INTEGER,
    retenue_source        INTEGER,
    avance_reprise        INTEGER,
    garde_depenses        INTEGER,
    garde_retenu          INTEGER,
    modifie_par           INTEGER REFERENCES personnes(id) ON DELETE SET NULL,
    modifie_le            TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime'))
);
