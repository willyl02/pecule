-- Pécule, version 14 du schéma : le lot 10. Les projets d'épargne (un but, un montant, une date facultative) et les
-- hypothèses « Et si… » de la Prévision, par année. Un projet rattaché à un livret prend sa part du solde du livret
-- (les projets d'un même livret se servent dans leur ordre) ; sans livret, ce qui est mis de côté se saisit. Un livret
-- supprimé détache ses projets, qui restent.

CREATE TABLE projets (
    id           INTEGER PRIMARY KEY,
    nom          TEXT NOT NULL UNIQUE CHECK (nom <> ''),
    cible        INTEGER NOT NULL CHECK (cible > 0),
    echeance     TEXT CHECK (echeance IS NULL OR echeance GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]'),
    livret_id    INTEGER REFERENCES livrets(id) ON DELETE SET NULL,
    mis_de_cote  INTEGER NOT NULL DEFAULT 0 CHECK (mis_de_cote >= 0),
    ordre        INTEGER NOT NULL DEFAULT 0,
    cree_par     INTEGER REFERENCES personnes(id) ON DELETE SET NULL,
    cree_le      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')),
    modifie_par  INTEGER REFERENCES personnes(id) ON DELETE SET NULL,
    modifie_le   TEXT
);

-- Une hypothèse : un montant par mois (positif, une rentrée ; négatif, une sortie) du mois `du` au mois `au`
-- (le même mois : une seule fois). Décochée, elle reste mais ne compte plus.
CREATE TABLE prevision_et_si (
    id           INTEGER PRIMARY KEY,
    annee        INTEGER NOT NULL,
    libelle      TEXT NOT NULL CHECK (libelle <> ''),
    montant      INTEGER NOT NULL CHECK (montant <> 0),
    du           INTEGER NOT NULL CHECK (du BETWEEN 1 AND 12),
    au           INTEGER NOT NULL CHECK (au BETWEEN du AND 12),
    actif        INTEGER NOT NULL DEFAULT 1 CHECK (actif IN (0, 1)),
    ordre        INTEGER NOT NULL DEFAULT 0,
    cree_par     INTEGER REFERENCES personnes(id) ON DELETE SET NULL,
    cree_le      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')),
    modifie_par  INTEGER REFERENCES personnes(id) ON DELETE SET NULL,
    modifie_le   TEXT
);
CREATE INDEX prevision_et_si_annee ON prevision_et_si (annee, ordre, id);
