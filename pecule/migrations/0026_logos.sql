-- Pécule, version 26 du schéma : les logos de banque importés, avec leur nom. L'image (PNG) est dans la base : elle suit
-- les sauvegardes. Chaque personne choisit celui qu'elle voit (préférence logo_banque).

CREATE TABLE logos (
    id     INTEGER PRIMARY KEY,
    nom    TEXT NOT NULL CHECK (nom <> ''),
    image  BLOB NOT NULL
);
