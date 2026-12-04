# Reprise du classeur : où lire chaque donnée

Pour chaque entité de Pécule (spec § 7), la feuille, la plage et la colonne de chaque champ. La reprise
(spec § 10) ouvre une **copie** du classeur en lecture seule et lit les **valeurs enregistrées** : les
cellules calculées ne sont jamais reprises comme données (Pécule les recalcule) ; elles servent seulement à la
comparaison avec le classeur.

## Règles communes

- **Ligne vide** : une ligne dont la cellule clé (indiquée « clé » ci-dessous) est vide est ignorée, même si
  d'autres cellules sont remplies.
- **Texte** : espaces autour retirés. Les listes (`Oui` / `Non`, types, périodicités, natures) sont comparées
  sans tenir compte de la casse.
- **Montants** : convertis en centimes entiers, arrondis au centime. Une cellule texte qui contient un nombre
  (`12,50`) est convertie ; sinon la ligne est reprise sans ce montant et signalée.
- **Dates** : date Excel ou texte `JJ/MM/AAAA`. Une date illisible rend la ligne irrecevable (signalée, pas
  reprise) quand la date est la clé.
- **Erreurs** (`#N/A`, `#VALEUR!`, `#REF!`…) : traitées comme une cellule vide, et signalées.
- **Valeur hors liste** (une catégorie, une sous-catégorie, un compte ou une périodicité qui n'existe pas dans
  *Paramètres*) : reprise telle quelle, la valeur est ajoutée au référentiel et signalée. Rien n'est perdu.
- Chaque ligne reprise porte l'auteur `reprise` et la date de la reprise. Le rapport de reprise compte, par
  entité, les lignes lues, reprises, ignorées et signalées.

## Référentiels (*Paramètres*)

| Entité | Plage | Champs |
|---|---|---|
| **Catégories** | A5:B200 (clé A) | A nom, B type : `Revenu`, `Dépense`, ou `Revenu / Dépense` pour une catégorie mixte (virements internes, à classer…) ; ordre d'affichage = ordre des lignes. C (nombre de sous-catégories) est calculé : ignoré. |
| **Sous-catégories** | D5:E400 (clé E) | D catégorie parente, E nom ; ordre = ordre des lignes. |
| **Nature 50/30/20** | AH5:AI29 (clé AH) | AH catégorie, AI nature (`Besoin` / `Envie` / `Épargne`). Une catégorie absente n'a pas de nature. |
| **Budget variable** | *Prévision annuelle* A25:A33 | les catégories de ces neuf lignes reçoivent le drapeau « budget variable ». |
| **Comptes** | H5:H60 (clé H) | H nom. Nature : un nom qui commence par `Carte` → carte à débit différé, son identifiant = ses **4 derniers caractères** (ceux que l'on retrouve dans les noms de fichiers d'export) ; sinon compte courant. Découvert autorisé : I5 (nom défini `Decouvert_Autorise`), donné au compte courant par défaut (`Compte courant`). |
| **Périodicités** | J5:L40 (clé J) | J nom, K nombre d'échéances par an, L 1er mois (nom de mois ou vide) ; **mois consécutifs** = `oui` si le nom commence par `Mensuel`, sinon `non` (voir [echeancier.md](echeancier.md)). |
| **Règles de classement** | M5:O200 (clé M) | M mot-clé, N catégorie, O sous-catégorie. L'ordre des lignes n'est pas repris : les règles s'appliquent du mot-clé le plus long au plus court. Deux règles au même mot-clé : la première l'emporte, la seconde est signalée. |
| **Correspondances bancaires** | U5:X200 (clé U) | U catégorie banque, V sous-catégorie banque, W notre catégorie, X notre sous-catégorie. |
| **Hypothèses** | R5:R11, F5 | R5 frais de gestion taxes foncières et GEMAPI, R6 frais TEOM, R7 frais TSE, R8 revalorisation des bases, R9 année analysée, R10 dossier de sauvegarde (non repris : Pécule a le sien), R11 nombre de sauvegardes conservées ; F5 taux du Livret A. Le libellé (Q) et le commentaire de source (S) sont repris avec chaque valeur. |

Non repris : G5:G6 (liste des types, fixe), Q13:R19 (saisie du reclassement en masse, éphémère), Z:AD (listes
des filtres, calculées).

## Opérations (`tblTransactions`, *Transactions* A4:P2003)

Clé : A (date). Une ligne par opération, dans l'ordre de la table.

| Col. | En-tête | Champ Pécule |
|---|---|---|
| A | Date | date |
| B | Type | type (`Revenu` / `Dépense`) |
| C, D | Catégorie, Sous-catégorie | catégorie, sous-catégorie |
| E | Libellé | libellé |
| F | Montant | montant, **toujours positif** (une valeur négative est rendue positive et signalée) |
| G | Compte | compte |
| H | Pointé | pointée (`Oui` → oui) |
| I | Récurrent | récurrente (`Oui` → oui) |
| J | Commentaire | commentaire |
| M | Budget | budget (`Non` → non ; vide ou `Oui` → oui) |
| N | Règlement carte | date de règlement carte |
| O | Référence | référence bancaire |
| K, L, P | Année, Mois, À pointer | calculés : ignorés |

- **Import d'origine** : le journal ne le garde pas ; vide pour les lignes reprises.
- **Classée à la main** : après la reprise des règles et des correspondances, chaque ligne est passée aux
  règles ([classement.md](classement.md)) ; si la catégorie ou la sous-catégorie qu'elles donneraient diffère
  de celle du classeur, la ligne est marquée « classée à la main » (spec § 10). Une ligne que les règles
  laisseraient `À classer` mais qui a une catégorie est aussi classée à la main.

## Imports (`tblImports`, *Journal imports* A4:H203)

Clé : A. A date d'import, B source, C période début, D période fin, E lignes, F montant total, G fichier,
H remarque. Auteur : `reprise`.

## Récurrent

### Charges récurrentes (`tblCharges`, *Charges récurrentes* A4:O43)

Clé : A. A libellé, B catégorie, C sous-catégorie, D montant par échéance, E périodicité, I jour de prélèvement,
J commentaire, L projection, M prévision (`Non` → non, sinon oui), N libellé bancaire, O 1er mois ;
K contrôle doublon : `VÉRIFIÉ` → doublon vérifié = oui, tout autre texte est un verdict recalculé, ignoré.
F, G, H calculés : ignorés.

Une ligne dont le libellé commence par `Échelonné :` n'est **pas** une charge : elle appartient à un plan des
*Échelonnés* et n'est reprise qu'à travers lui.

### Revenus récurrents (`tblRevenus`, *Revenus récurrents* A4:K24)

Clé : A. A libellé, B catégorie, C sous-catégorie, D montant par échéance, E périodicité, I jour d'encaissement,
J commentaire, K projection. F, G, H calculés : ignorés.

### Paiements échelonnés (*Échelonnés* A16:M35)

Clé : A. A marchand, B payé via, C montant total, D nombre d'échéances, F date de la 1re échéance ; M = numéro de
**ligne de la feuille** *Charges récurrentes* créée pour le plan : la catégorie et la sous-catégorie du plan sont
celles de cette ligne (B, C). Si M est vide ou ne désigne plus une ligne `Échelonné :`, le plan est repris sans
catégorie et signalé. E, G à L calculés : ignorés. La zone de saisie B5:B11 (un ajout en cours) n'est pas reprise.

## PayPal (`tblPayPal`, *PayPal* A4:L1004)

Clé : H (numéro de transaction PayPal). A date, B heure, C marchand, D nature, E type PayPal, F état, G montant,
I catégorie, J sous-catégorie, K correspondance bancaire (date et libellé de la ligne du journal rapprochée, ou
vide), L écart en jours. Voir [cartes-paypal.md](cartes-paypal.md).

## Prévision annuelle (*Prévision annuelle*)

Pour l'année analysée (*Paramètres* R9) :

| Plage | Champ |
|---|---|
| B12:M12 | mode de chaque mois (`Auto` / `Réel` / `Simulation`) |
| O16:O18, O22, O25:O33, O40 | réglage de simulation de chaque poste |
| B16:M18, B22:M22, B25:M33, B40:M40 | **saisies par-dessus** : une cellule qui contient une **constante** là où le classeur pose une formule est une saisie (poste × mois) ; une formule n'est pas reprise |

Voir [prevision.md](prevision.md) pour les postes de chaque ligne.

## Épargne (*Épargne* lignes 11 à 14)

Clé : B. A titulaire, B sous-catégorie rattachée, C solde au 1er janvier **de l'année analysée** (R9), I solde
relevé. Le taux est l'hypothèse F5 de *Paramètres*. D à H calculés : ignorés.

## Rapprochement (*Tableau de bord*)

C32 compte à rapprocher, C33 solde de départ du compte, C37 solde réel du relevé : un rapprochement pour ce
compte. C34:C36, C38:C39 calculés : ignorés.

## Budget — blocs forcés (*Flux budget* A18:F42)

Clé : A. A catégorie, F bloc forcé (`Depenses incompressibles`, `Depenses compressibles`, `Epargne`, `Mixte`,
écrits sans accents dans le classeur ; vide = pas de bloc forcé). Voir [budget-flux.md](budget-flux.md).

## Compteurs

### Eau (*Eau* lignes 14 à 42)

Seules les factures **réelles** (au moins un montant de détail saisi en I:L) sont reprises ; les projections sont
recalculées. Par facture : A date, C fin de période, F index fin, I eau, J assainissement, K organismes publics,
L régularisation, N total sur la facture, Q mensualité. Pour la **première** facture seulement, B début de
période et E index début (les suivantes enchaînent sur la précédente) ; si B est vide, le début de période est
signalé à compléter. Hypothèses : A10 dérive du prix, B10 dérive du volume.

### Électricité (*Électricité* lignes 14 à 31)

Factures réelles (au moins un montant en K:O) : A date, C fin de période, F index fin du cadran principal, H index
fin du second cadran (vide avant son apparition), K abonnement, L consommation, M services, N taxes, O TVA, Q total
sur la facture, T mensualités réglées. Première facture : B début de période, E et G index début. Hypothèses :
A10 dérive du prix, B10 dérive du volume, C10 mensualité en cours.

## Fiscalité

### Taxe foncière (*Taxe foncière* lignes 5 à 29)

Clé : A (année). Seules les années dont la base B est une **valeur** (pas une formule de projection) : A année,
B base, D, F, H, J, L taux (commune, intercommunalité, TEOM, TSE, GEMAPI ; vide = taxe non appliquée), Q montant
de l'avis (vide = avis pas encore reçu). Les autres colonnes sont calculées.

### Fiscalité locale (*Fiscalité locale*)

| Plage | Champ |
|---|---|
| A6:A30, C6:C30 | coût du service déchets par année : seulement les cellules C qui contiennent une **valeur** |
| A36:D59 | facture déchets par année : B tarif annuel, C abonnement facturé, D régularisation de l'année précédente ; G références des factures **non reprises** (numéros de facture personnels) |
| A64:B87, F64:F87 | levées de bac par année : B levées réalisées, F abonnement |
| B92:B95 | forfait de levées inclus, prix d'une levée supplémentaire, objectif de levées par an, tarif d'abonnement retenu |
| B105 | taux de TEOM d'avant sa suppression |

La constante de la part déchets de la première année (G6) n'est pas reprise : elle est recalculée (voir
[fiscalite.md](fiscalite.md)).

### Impôt sur le revenu (*Impôt sur le revenu*)

Clé : A (année des revenus), lignes où G (revenu imposable) est une valeur.

| Bloc | Lignes | Champs saisis |
|---|---|---|
| Historique | 6 à 34 | B avis établi en, C parts, D salaires bruts déclarant 1, E déclarant 2, G revenu imposable, H revenu fiscal de référence, I impôt net, K taux marginal, L solde de l'avis |
| Revenu fiscal | 40 à 68 | E, F heures supplémentaires exonérées déclarant 1, 2 ; G prime de partage de la valeur |
| Barème → impôt net | 73 à 101 | B impôt au barème, C décote, D réduction sous condition de revenu, E reprise d'avance, F crédit frais de garde, G crédit modernisation du recouvrement |
| Prélèvement à la source | 107 à 135 | C retenue à la source, D avance de crédits reprise |
| Frais de garde | 140 à 168 | B dépenses déclarées, C montant retenu |

Les déclarants restent « déclarant 1 » et « déclarant 2 » : aucun nom n'est repris dans ces champs.

## Non repris

- Les feuilles de calcul et d'affichage (*Analyse*, *Tendances*, *Explorateur*, *Graphiques*, *Données graph*,
  *Cartes*, *Surveillance*, *Lisez-moi*, *Code VBA*) : Pécule les recalcule. Leurs valeurs enregistrées servent
  à la comparaison avec le classeur.
- *Import CSV* : feuille de transit de l'ancien import, vide entre deux imports.
- Les macros : leur logique est décrite dans les autres pages de cette référence ; les données qu'elles
  contiennent en dur (anciennes factures des compteurs) ne sont pas reprises, les factures étant déjà dans les
  feuilles.
- Les personnes et le journal des actions n'existent pas dans le classeur : la reprise écrit une seule action
  (« reprise du classeur », avec le nom du fichier et le rapport).
