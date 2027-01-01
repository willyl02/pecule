-- Pécule, version 36 du schéma : les fiches de paie. Seuls les chiffres sont gardés, jamais le PDF, ni l'employeur, ni un numéro.
-- Une fiche par personne et par mois : la déposer de nouveau la remplace.

CREATE TABLE fiches_paie (
    id               INTEGER PRIMARY KEY,
    personne_id      INTEGER NOT NULL REFERENCES personnes(id) ON DELETE CASCADE,
    mois             TEXT NOT NULL CHECK (mois GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]'),
    verse_le         TEXT,
    net_paye         INTEGER NOT NULL,
    brut             INTEGER,
    cotisations      INTEGER,
    employeur        INTEGER,                    -- les cotisations payées par l'employeur
    net_avant_impot  INTEGER,
    impot            INTEGER,
    net_imposable    INTEGER,
    net_social       INTEGER,
    cout_total       INTEGER,                    -- tout ce que l'employeur a versé
    base             INTEGER,                    -- le salaire mensuel à temps plein, sans les primes
    taux_horaire     INTEGER,
    ecart            INTEGER NOT NULL DEFAULT 0, -- ce qui manque quand on refait l'addition de la fiche
    UNIQUE (personne_id, mois)
);

CREATE TABLE fiches_paie_lignes (
    fiche_id  INTEGER NOT NULL REFERENCES fiches_paie(id) ON DELETE CASCADE,
    rang      INTEGER NOT NULL,
    partie    TEXT NOT NULL CHECK (partie IN ('brut', 'divers', 'saisie')),
    libelle   TEXT NOT NULL,
    quantite  INTEGER,                           -- en centièmes
    montant   INTEGER NOT NULL,
    PRIMARY KEY (fiche_id, rang)
) WITHOUT ROWID;
