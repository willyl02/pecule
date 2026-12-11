-- Pécule, version 12 du schéma : le lot 6 « Voir clair ». Ce que Pécule garde, parce que cela se saisit : les biens
-- et les dettes du patrimoine et leurs valeurs datées (le reste du patrimoine se recalcule à partir du journal et des
-- livrets), et l'analyse du mois écrite par Claude (une par mois). La reprise du classeur n'y touche pas.

CREATE TABLE patrimoine_elements (
    id           INTEGER PRIMARY KEY,
    nom          TEXT NOT NULL UNIQUE CHECK (nom <> ''),
    genre        TEXT NOT NULL CHECK (genre IN ('bien', 'dette')),
    ordre        INTEGER NOT NULL DEFAULT 0,
    cree_par     INTEGER REFERENCES personnes(id) ON DELETE SET NULL,
    cree_le      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')),
    modifie_par  INTEGER REFERENCES personnes(id) ON DELETE SET NULL,
    modifie_le   TEXT
);

CREATE TABLE patrimoine_valeurs (
    element_id  INTEGER NOT NULL REFERENCES patrimoine_elements(id) ON DELETE CASCADE,
    date        TEXT NOT NULL CHECK (date GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]'),
    valeur      INTEGER NOT NULL CHECK (valeur >= 0),
    PRIMARY KEY (element_id, date)
);

CREATE TABLE analyses (
    mois     TEXT PRIMARY KEY CHECK (mois GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]'),
    texte    TEXT NOT NULL,
    ecrit_le TEXT NOT NULL
);
