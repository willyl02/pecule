-- Pécule, version 19 du schéma : une charge qui paie un crédit peut être retirée d'elle-même à la fin du crédit.
-- `fin_avec_credit` coché, elle sort de l'échéancier après la dernière échéance et passe en pause quand le crédit
-- est soldé ; `suspendue_motif` dit pourquoi une charge est en pause ('' : à la main, 'credit' : crédit terminé).

ALTER TABLE charges ADD COLUMN fin_avec_credit INTEGER NOT NULL DEFAULT 0 CHECK (fin_avec_credit IN (0, 1));
ALTER TABLE charges ADD COLUMN suspendue_motif TEXT NOT NULL DEFAULT '';
