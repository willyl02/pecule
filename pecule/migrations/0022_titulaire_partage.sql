-- À qui est chaque compte ou carte (vide : commun), pour voir ce que chacun dépense.
ALTER TABLE comptes ADD COLUMN titulaire_id INTEGER REFERENCES personnes(id) ON DELETE SET NULL;

-- Une opération partagée entre plusieurs catégories : `partage` est l'id de l'opération du relevé (sur elle comme sur ses
-- autres parts), `montant_releve` son montant d'origine, gardé sur elle seule.
ALTER TABLE operations ADD COLUMN partage INTEGER REFERENCES operations(id) ON DELETE CASCADE;
ALTER TABLE operations ADD COLUMN montant_releve INTEGER;
CREATE INDEX operations_partage ON operations (partage) WHERE partage IS NOT NULL;

-- Le journal tel que la banque l'écrit : une ligne par opération, à son montant d'origine. Tout ce qui compare le journal
-- à un relevé ou à une échéance (doublons, PayPal, charges, crédits) lit cette vue.
CREATE VIEW releve AS
    SELECT id, date, type, categorie, sous_categorie, libelle, coalesce(montant_releve, montant) AS montant, compte,
           pointee, recurrente, commentaire, budget, date_reglement, reference, import_id, classee_main
    FROM operations WHERE partage IS NULL OR partage = id;
