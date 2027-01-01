-- Pécule, version 30 du schéma : les relevés de la banque pour les livrets. Sur les jours qu'ils couvrent, les mouvements
-- de la banque remplacent ceux devinés d'après le journal du compte courant (qui ne voit pas les virements d'un livret à
-- l'autre). Le numéro du livret, gardé sur ce PC, le fait reconnaître au relevé suivant.

ALTER TABLE livrets ADD COLUMN numero TEXT;

CREATE TABLE livrets_mouvements (
    id            INTEGER PRIMARY KEY,
    livret_id     INTEGER NOT NULL REFERENCES livrets(id) ON DELETE CASCADE,
    date          TEXT NOT NULL,
    libelle       TEXT NOT NULL,
    montant       INTEGER NOT NULL,      -- centimes, signé : positif quand l'argent arrive sur le livret
    interets      INTEGER NOT NULL DEFAULT 0 CHECK (interets IN (0, 1))
);
CREATE INDEX livrets_mouvements_livret ON livrets_mouvements (livret_id, date);

CREATE TABLE livrets_releves (
    id            INTEGER PRIMARY KEY,
    livret_id     INTEGER NOT NULL REFERENCES livrets(id) ON DELETE CASCADE,
    debut         TEXT NOT NULL,
    fin           TEXT NOT NULL,
    importe_par   INTEGER REFERENCES personnes(id) ON DELETE SET NULL,
    importe_le    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime'))
);
CREATE INDEX livrets_releves_livret ON livrets_releves (livret_id);
