-- Claude dans Pécule (0.9.3).
-- La conversation de chaque personne avec Claude, message par message, telle que l'API l'a rendue (contenu : les
-- blocs JSON, rejoués à l'identique à la question suivante) ; texte : ce qui s'affiche dans la messagerie (NULL pour
-- les allers-retours avec les outils).
CREATE TABLE assistant_messages (
    id           INTEGER PRIMARY KEY,
    personne_id  INTEGER NOT NULL REFERENCES personnes(id) ON DELETE CASCADE,
    role         TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    contenu      TEXT NOT NULL,
    texte        TEXT,
    modele       TEXT,
    cree_le      TEXT NOT NULL
);
CREATE INDEX assistant_messages_personne ON assistant_messages (personne_id, id);

-- La tuile « Demander à Claude » en tête des Tableaux de bord déjà composés (forme 2, pas pleins, sans elle).
-- Une valeur illisible n'est jamais lue comme du JSON (CASE) : elle reste telle quelle.
UPDATE preferences
SET valeur = json_set(valeur, '$.tuiles', json(
    '[{"id":"00000000","type":"assistant","w":12,"h":0,"titre":"","reglages":{}}'
    || CASE WHEN json_array_length(valeur, '$.tuiles') > 0
            THEN ',' || substr(json_extract(valeur, '$.tuiles'), 2) ELSE ']' END))
WHERE cle = 'tableau_de_bord'
  AND CASE WHEN json_valid(valeur) AND json_type(valeur) = 'object' AND json_extract(valeur, '$.version') = 2
                AND json_type(valeur, '$.tuiles') = 'array'
           THEN json_array_length(valeur, '$.tuiles') < 30
                AND NOT EXISTS (SELECT 1 FROM json_each(valeur, '$.tuiles') AS t
                                WHERE json_type(t.value) = 'object'
                                  AND (json_extract(t.value, '$.type') = 'assistant'
                                       OR json_extract(t.value, '$.id') = '00000000'))
           ELSE 0 END;
