-- Pécule, version 10 du schéma (correctif 0.5.3) : le nom usuel d'un livret (« Livret de vacances »…), facultatif ;
-- sans nom, la page Épargne montre le titulaire. Et son plafond de versements (centimes), facultatif : la page dit ce
-- qu'il reste avant le plafond, ou de combien il est dépassé.

ALTER TABLE livrets ADD COLUMN nom TEXT;
ALTER TABLE livrets ADD COLUMN plafond INTEGER CHECK (plafond IS NULL OR plafond > 0);
