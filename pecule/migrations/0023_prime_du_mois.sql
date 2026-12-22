-- Pécule, version 23 du schéma : « dont prime ». Dans la grille d'un revenu irrégulier, la part du montant du mois qui est
-- une prime (centimes, comprise dans `montant`). NULL : pas dit, Pécule la devine ; 0 : pas de prime ce mois-là.

ALTER TABLE revenus_mois ADD COLUMN prime INTEGER CHECK (prime IS NULL OR prime >= 0);
