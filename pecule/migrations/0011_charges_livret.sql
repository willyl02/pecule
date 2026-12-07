-- Pécule, version 11 du schéma (correctif 0.5.5) : une charge peut alimenter un livret (l'argent de poche versé sur
-- le livret d'un enfant…). Ses prélèvements, reconnus au journal par son libellé bancaire, comptent alors comme des
-- versements du livret, quelle que soit leur catégorie. Un livret supprimé détache la charge, qui reste.

ALTER TABLE charges ADD COLUMN livret_id INTEGER REFERENCES livrets(id) ON DELETE SET NULL;
