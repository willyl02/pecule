-- Pécule, version 37 du schéma : les lectures de la banque des dernières vingt-quatre heures, pour dire combien il en reste.
-- `refusee` : la banque a répondu que la limite était atteinte.

CREATE TABLE banque_lectures (
    id            INTEGER PRIMARY KEY,
    connexion_id  INTEGER NOT NULL REFERENCES banque_connexions(id) ON DELETE CASCADE,
    le            TEXT NOT NULL,
    refusee       INTEGER NOT NULL DEFAULT 0 CHECK (refusee IN (0, 1))
);
CREATE INDEX banque_lectures_le ON banque_lectures (connexion_id, le);
INSERT INTO banque_lectures (connexion_id, le) SELECT id, lue_le FROM banque_connexions WHERE lue_le IS NOT NULL;
