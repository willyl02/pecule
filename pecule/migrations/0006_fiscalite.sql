-- Pécule, version 6 du schéma : la taxe foncière et les années du service déchets (lot 5).
-- Une ligne par année d'avis : base (centimes, NULL = à compléter), taux par collectivité (fractions, NULL = taxe non
-- appliquée cette année-là), montant de l'avis (NULL = avis pas encore reçu). Les années non saisies se projettent à
-- la lecture (fiscalite.py). Une ligne par année de déchets : la facture (tarif, abonnement, régularisation de
-- l'année précédente) et le nombre de levées de bac ; les hypothèses de la simulation sont dans `hypotheses`.

CREATE TABLE taxe_fonciere (
    annee         INTEGER PRIMARY KEY,
    base          INTEGER CHECK (base IS NULL OR base >= 0),
    taux_commune  REAL,
    taux_interco  REAL,
    taux_teom     REAL,
    taux_tse      REAL,
    taux_gemapi   REAL,
    avis          INTEGER,
    modifie_par   INTEGER REFERENCES personnes(id) ON DELETE SET NULL,
    modifie_le    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime'))
);

CREATE TABLE dechets (
    annee           INTEGER PRIMARY KEY,
    tarif           INTEGER,
    abonnement      INTEGER,
    regularisation  INTEGER,
    levees          INTEGER CHECK (levees IS NULL OR levees >= 0),
    modifie_par     INTEGER REFERENCES personnes(id) ON DELETE SET NULL,
    modifie_le      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime'))
);
