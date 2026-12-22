-- Pécule, version 25 du schéma : la cagnotte ne sert plus qu'aux dépenses prévues à la main ; les charges, même annuelles,
-- partent du compte courant. Une dépense payée le dit (payee : le mois AAAA-MM qu'elle a couvert).

ALTER TABLE charges DROP COLUMN hors_cagnotte;
ALTER TABLE cagnotte_depenses ADD COLUMN payee TEXT;
