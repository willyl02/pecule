-- Pécule, version 18 du schéma : une charge peut être mise en pause (un abonnement arrêté qu'on reprendra peut-être)
-- au lieu d'être supprimée. `suspendue_le` porte la date de la pause ; vide, la charge est active. En pause, elle sort
-- de la synthèse, de l'échéancier (projection, prévision, calendrier), de la surveillance et du contrôle doublon,
-- et garde tout le reste pour le jour où on la réactive.

ALTER TABLE charges ADD COLUMN suspendue_le TEXT;
