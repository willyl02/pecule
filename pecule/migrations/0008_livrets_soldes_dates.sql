-- Pécule, version 8 du schéma : le solde d'un livret à une date (correctif 0.5.1).
-- Il permet de reprendre un livret en cours d'année : le solde au 1er janvier de l'année en est déduit
-- (solde à la date − versements nets du 1er janvier à la date). Il suit le livret : une reprise, qui remplace les
-- livrets, l'efface aussi.

CREATE TABLE livrets_soldes_dates (
    livret_id     INTEGER NOT NULL REFERENCES livrets(id) ON DELETE CASCADE,
    date          TEXT NOT NULL CHECK (date GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]'),
    solde         INTEGER NOT NULL CHECK (solde >= 0),
    modifie_par   INTEGER REFERENCES personnes(id) ON DELETE SET NULL,
    modifie_le    TEXT,
    PRIMARY KEY (livret_id, date)
);
