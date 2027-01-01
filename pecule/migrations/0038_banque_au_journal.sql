-- Pécule, version 38 du schéma : la banque d'abord. Ses opérations entrent au journal en attendant leur relevé.
-- `banque` : le compte de la banque d'où vient cette ligne provisoire ; vide pour toutes les autres, et vidé quand la ligne
-- du relevé la complète. `banque_carte` : un achat par carte, que le relevé d'une carte peut aussi apporter.
ALTER TABLE operations ADD COLUMN banque INTEGER;
ALTER TABLE operations ADD COLUMN banque_carte INTEGER NOT NULL DEFAULT 0;
CREATE INDEX operations_banque ON operations (banque) WHERE banque IS NOT NULL;

DROP VIEW releve;
CREATE VIEW releve AS
    SELECT id, date, type, categorie, sous_categorie, libelle, coalesce(montant_releve, montant) AS montant, compte,
           pointee, recurrente, commentaire, budget, date_reglement, reference, import_id, classee_main, banque
    FROM operations WHERE partage IS NULL OR partage = id;

-- Quand ce compte a été lu, et depuis quel jour ses opérations ont été demandées.
ALTER TABLE banque_comptes ADD COLUMN lu_le TEXT;
ALTER TABLE banque_comptes ADD COLUMN lues_depuis TEXT;
UPDATE banque_comptes SET lu_le = (SELECT lue_le FROM banque_connexions x WHERE x.id = connexion_id) WHERE solde IS NOT NULL;

-- Le libellé de la banque et celui du relevé pour la même opération : la fois d'après, Pécule sait le traduire.
CREATE TABLE banque_libelles (
    cle      TEXT NOT NULL,
    libelle  TEXT NOT NULL,
    vu_le    TEXT NOT NULL,
    PRIMARY KEY (cle, libelle)
) WITHOUT ROWID;

-- Les opérations de la banque supprimées du journal à la main : elles n'y reviennent pas.
CREATE TABLE banque_ecartees (
    id       INTEGER PRIMARY KEY,
    source   INTEGER NOT NULL REFERENCES banque_comptes(id) ON DELETE CASCADE,
    date     TEXT NOT NULL,
    montant  INTEGER NOT NULL
);

-- Un solde de livret lu à la banque, pas tapé à la main.
ALTER TABLE livrets_soldes_dates ADD COLUMN banque INTEGER NOT NULL DEFAULT 0;
