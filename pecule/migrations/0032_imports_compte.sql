-- Le compte qui a reçu chaque relevé (le fichier d'une autre banque ne dit pas toujours lequel), et de quoi retrouver
-- ce choix, et le sens des montants, à l'import suivant.
ALTER TABLE imports ADD COLUMN compte_id INTEGER REFERENCES comptes(id) ON DELETE SET NULL;
ALTER TABLE imports ADD COLUMN empreinte TEXT;
ALTER TABLE imports ADD COLUMN inverse INTEGER NOT NULL DEFAULT 0 CHECK (inverse IN (0, 1));

UPDATE imports SET compte_id = (
    SELECT c.id FROM operations o JOIN comptes c ON c.nom = o.compte
    WHERE o.import_id = imports.id GROUP BY c.id ORDER BY count(*) DESC, c.id LIMIT 1)
WHERE lower(source) LIKE 'compte %' OR lower(source) LIKE 'carte %';
