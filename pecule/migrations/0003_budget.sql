-- Pécule, version 3 du schéma : les blocs forcés du budget (lot 3).
-- Une ligne par catégorie (désignée par son nom) dont le bloc est choisi à la main ; sans ligne, le bloc est
-- automatique (épargne pour une catégorie de nature Épargne, sinon mixte).

CREATE TABLE budget_blocs (
    categorie    TEXT PRIMARY KEY,
    bloc         TEXT NOT NULL CHECK (bloc IN ('incompressible', 'pilotable', 'epargne', 'mixte')),
    modifie_par  INTEGER REFERENCES personnes(id) ON DELETE SET NULL,
    modifie_le   TEXT
);
