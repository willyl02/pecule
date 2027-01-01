-- 0033_patrimoine_credits.sql : le restant dû des crédits entre tout seul dans le patrimoine.
-- Une dette saisie à la main peut être l'un d'eux : 1 = oui (elle n'est plus comptée ici), 0 = non, c'est une autre
-- dette, NULL = pas encore dit (tant qu'il en reste une, les crédits ne sont pas ajoutés).
ALTER TABLE patrimoine_elements ADD COLUMN dans_credits INTEGER CHECK (dans_credits IS NULL OR dans_credits IN (0, 1));
