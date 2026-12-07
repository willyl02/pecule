-- Pécule, version 9 du schéma (correctif 0.5.2) : le type d'un livret (Livret A, LEP, livret enfant…) et son taux
-- propre, facultatif. Sans taux propre, le livret suit le taux du Livret A des Hypothèses. La liste des types est
-- tenue dans epargne.py (TYPES), pas en base : elle peut s'allonger sans migration.

ALTER TABLE livrets ADD COLUMN type TEXT;
ALTER TABLE livrets ADD COLUMN taux REAL CHECK (taux IS NULL OR (taux >= 0 AND taux < 1));
