-- Pécule, version 34 du schéma : le patrimoine et sa projection ont leur page, ils quittent Épargne.
-- Une vue d'Épargne enregistrée avec les deux tuiles les emmène, telles que réglées, dans la vue de la nouvelle page ;
-- sinon celle-ci part de sa vue d'origine. Ensuite, les vues d'Épargne enregistrées perdent ces deux tuiles.

CREATE TEMP TABLE vues_epargne AS
SELECT p.personne_id, t.key AS rang, t.value AS tuile,
       json_extract(t.value, '$.type') IN ('patrimoine', 'projection-patrimoine') AS part
FROM (SELECT personne_id, valeur FROM preferences WHERE cle = 'vue_epargne'
      AND CASE WHEN json_valid(valeur) THEN json_type(valeur, '$.tuiles') = 'array' ELSE 0 END) AS p,
     json_each(p.valeur, '$.tuiles') AS t
WHERE t.type = 'object';

INSERT OR IGNORE INTO preferences (personne_id, cle, valeur)
SELECT personne_id, 'vue_patrimoine', json_object('version', 2, 'tuiles', json_group_array(json(tuile)))
FROM (SELECT personne_id, tuile FROM vues_epargne WHERE part ORDER BY personne_id, rang)
GROUP BY personne_id HAVING count(DISTINCT json_extract(tuile, '$.type')) = 2;

UPDATE preferences SET valeur = json_object('version', 2, 'tuiles', json((
        SELECT json_group_array(json(tuile)) FROM (
            SELECT tuile FROM vues_epargne WHERE personne_id = preferences.personne_id AND NOT part ORDER BY rang))))
WHERE cle = 'vue_epargne' AND personne_id IN (SELECT personne_id FROM vues_epargne WHERE part);

DROP TABLE vues_epargne;
