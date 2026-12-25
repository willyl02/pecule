-- Pécule, version 24 du schéma : la cagnotte retravaillée. Une charge peut en sortir (hors_cagnotte), et on y ajoute des
-- dépenses prévues (cadeaux, vacances…), chaque année (annee NULL) ou une seule fois.
-- « Répartition par catégorie » (Charges) devient une tuile : elle passe en tête des vues déjà enregistrées de sa zone.

ALTER TABLE charges ADD COLUMN hors_cagnotte INTEGER NOT NULL DEFAULT 0 CHECK (hors_cagnotte IN (0, 1));

CREATE TABLE cagnotte_depenses (
    id       INTEGER PRIMARY KEY,
    libelle  TEXT NOT NULL CHECK (libelle <> ''),
    montant  INTEGER NOT NULL CHECK (montant > 0),
    mois     INTEGER NOT NULL CHECK (mois BETWEEN 1 AND 12),
    annee    INTEGER
);

UPDATE preferences SET valeur = json_object('version', 2, 'tuiles', json((
        SELECT json_group_array(json(t)) FROM (
            SELECT '{"id":"c4a9e01b","type":"charges-repartition","w":12,"h":0,"titre":"","reglages":{}}' AS t
            UNION ALL SELECT value FROM json_each(preferences.valeur, '$.tuiles')))))
WHERE cle = 'vue_charges-lourdes' AND CASE WHEN json_valid(valeur) THEN json_type(valeur, '$.tuiles') = 'array'
    AND json_array_length(valeur, '$.tuiles') < 30 ELSE 0 END;
