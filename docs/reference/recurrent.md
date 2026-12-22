# Le récurrent : charges, revenus, paiements échelonnés

## 1. Charges récurrentes (`tblCharges`, *Charges récurrentes* A4:O43)

**Ce que montre la feuille** : le socle des dépenses qui reviennent, avec leur coût annuel.

| Col. | Champ | Saisi / calculé |
|---|---|---|
| A | Libellé (notre nom de la charge) | saisi |
| B, C | Catégorie, sous-catégorie | saisi |
| D | Montant par échéance | saisi |
| E | Périodicité (*Paramètres* J) | saisi |
| F | Occurrences par an | `occ(E)` (*Paramètres* J → K) ; vide si E est vide ou inconnue |
| G | Coût annuel | `D × F` ; vide si D ou F est vide |
| H | Coût mensualisé | `G / 12` |
| I | Jour de prélèvement | saisi (1 à 31) |
| J | Commentaire | saisi |
| K | Contrôle doublon | écrit par la détection des doublons ; `VÉRIFIÉ` saisi à la main = alerte écartée |
| L | Projection | `Oui` / `Non` : compte dans la projection du mois |
| M | Prévision | `Oui` / `Non` : compte dans la prévision annuelle |
| N | Libellé bancaire | texte cherché dans les libellés du journal (surveillance, report des récurrences) |
| O | 1er mois | nom du mois ; prioritaire sur le 1er mois de la périodicité |

Totaux : G45 = `Σ G` (charges fixes annuelles, reprises par le tableau de bord), H45 = `Σ H`. Par catégorie
(P5:Q34) : `Q = Σ G [catégorie = P]`, Q35 = total.

Exemple inventé : abonnement 15 € mensuel → 180 €/an, 15 €/mois ; assurance 90 € trimestrielle → 360 €/an,
30 €/mois.

**Cas limites** : la table a 39 lignes ; une ligne vide de A n'est pas une charge même si d'autres colonnes sont
remplies. Une charge sans périodicité connue a un coût annuel vide (comptée 0).

**Charge en pause** (Pécule, sans équivalent dans le classeur) : `suspendue_le` porte la date de la pause. Une charge
en pause garde tous ses champs mais sort de la synthèse et des totaux, de l'échéancier (projection, prévision,
calendrier), des versements prévus d'un livret, de la surveillance (attendues, écarts) et du contrôle doublon ; la
détection des récurrences la connaît toujours, pour ne pas la reproposer. Un prélèvement trouvé au journal après la
date de la pause est signalé sur la ligne (« prélevée à nouveau le … »). Réactiver efface la date.

**Charge d'un crédit** : une charge reliée à un crédit (voir `credits.charges_liees`) affiche ses échéances restantes
et la date de la dernière. Cochée `fin_avec_credit`, elle ne tombe plus dans l'échéancier après le mois de la dernière
échéance (le mois courant si le crédit est soldé) ; le crédit soldé, elle passe en pause avec `suspendue_motif =
'credit'`. La réactiver à la main décoche `fin_avec_credit`, sans quoi elle repartirait aussitôt en pause.

## 2. Revenus récurrents (`tblRevenus`, *Revenus récurrents* A4:K24)

Même forme que les charges sur A:J (libellé, catégorie, sous-catégorie, montant par échéance, périodicité, occ,
total annuel `D × F`, mensualisé `G / 12`, jour d'encaissement, commentaire), plus K = Projection. Pas de colonne
« 1er mois », pas de libellé bancaire, pas de contrôle de doublon. Totaux G26, H26.

**Revenus irréguliers (Pécule 0.10.2, sans équivalent dans le classeur).** Un revenu coché `variable` a un montant
prévu par mois et par année (table `revenus_mois`) : un mois prévu remplace le montant habituel (0 : rien ce mois-là),
un mois sans montant prévu reprend le montant habituel s'il tombe ce mois-là. Le total annuel devient la somme des
douze mois de l'année ; l'échéancier (projection du mois) prend le montant du mois. Dans la Prévision, le poste d'une
catégorie qui contient un revenu irrégulier suit, sur ses mois simulés, la somme des revenus de la catégorie
(réglage remplacé, saisie par-dessus permise) ; un revenu irrégulier dont la catégorie n'est pas un poste s'ajoute au
réglage des « Autres revenus ». « Reprendre le réel » remplit les mois finis avec les opérations de type Revenu dont
le libellé contient le libellé bancaire du revenu ; sans libellé bancaire, celles de sa catégorie et sous-catégorie ;
si un autre revenu partage cette catégorie, le mot propre à ce revenu est deviné (chaque virement va au revenu de
montant habituel le plus proche ; un mot retenu revient au moins deux fois et va aux trois quarts à ce revenu).

## 3. Paiements en plusieurs fois (*Échelonnés*)

**Saisie** (B5:B11) : marchand, montant total, nombre d'échéances (2 à 24), date de la 1re échéance, catégorie,
sous-catégorie, payé via. Aperçu : E5 = `ARRONDI(total / n, 2)` (si total > 0 et n ≥ 2), E6 = 1re échéance + (n − 1)
mois. A12 affiche le premier contrôle qui échoue : marchand, total > 0, n entre 2 et 24, date, catégorie.

**Ajout** (`AjouterPaiementEchelonne`) :
- périodicité : `Mensuel` si n ≥ 12, sinon `Mensuel (n mois)` (créée dans *Paramètres* J:L si elle n'existe pas,
  avec occ = n) ;
- une **charge récurrente** : libellé `Échelonné : <marchand> (n fois)`, catégorie, sous-catégorie, montant =
  `ARRONDI(total / n, 2)`, périodicité ci-dessus, jour = jour de la 1re échéance, 1er mois = son mois,
  Projection et Prévision `Oui`, contrôle doublon `VÉRIFIÉ`, commentaire décrivant le plan ;
- une ligne de **plan** (lignes 16 à 35) : A marchand, B payé via, C total, D n, F 1re échéance, M numéro de la
  ligne de charge.

**Calculs d'un plan** (ligne r, vides si C est vide) :

| Col. | Règle |
|---|---|
| E Montant par échéance | `ARRONDI(C / D, 2)` |
| G Dernière échéance | `F + (D − 1) mois` |
| H Déjà payées | `MIN(D, MAX(0, mois écoulés entre F et aujourd'hui + 1 si le jour d'aujourd'hui ≥ jour de F))` |
| I Reste à payer | `0` si `H ≥ D`, sinon `ARRONDI(C − H × E, 2)` |
| J Avancement | `H / D` |
| K Statut | `Soldé` si `H ≥ D` ; `À venir` si `H ≤ 0` ; sinon `En cours` |
| L Prochaine | `F + H mois` tant que le plan n'est pas soldé |

Totaux (ligne 37) : C37 = `Σ C`, I37 = `Σ I` ; E37 = `Σ E [statut = En cours]` (mensualités en cours) ; J37 = `1 − I37 / C37` ;
K37 = nombre de plans en cours ; L37 = prochaine échéance la plus proche.

Exemple inventé : 240 € en 4 fois dès le 10/02/2026. Le 15/03/2026 : H = (1 mois écoulé) + 1 = 2, reste
240 − 2 × 60 = 120, statut En cours, prochaine 10/04/2026.

**Nettoyage** (`NettoyerPaiementsEchelonnes`) : un plan soldé doit quitter les charges, sinon l'échéancier
(modulo 12) le fait revenir l'année suivante. La macro vide la ligne de charge (seulement si son libellé commence
encore par `Échelonné :`) puis le plan, et remonte les plans restants.

**Cas limites**
- Les échéances sont des **anniversaires mensuels** ; un paiement « tous les 30 jours » glisse d'un ou deux jours.
- `ARRONDI(total / n, 2) × n` peut différer du total de quelques centimes. Pécule (0.21.0) met l'écart sur la première
  échéance (100 € en 3 : 33,34 puis 33,33 et 33,33) et le reste à payer est la somme des échéances à venir.
- Les plans prennent des lignes de la table des charges : quand elle est pleine, l'ajout est refusé. Pécule
  stocke les échéancements à part et les donne directement à l'échéancier, avec une date de fin : plus de
  nettoyage.

## 4. Détecter les récurrences (`DetecterRecurrences`, `MajChargesRecurrentes`)

**Ce que fait la détection** : repérer dans le journal les dépenses qui reviennent, et les reporter dans les
charges.

**Règle de détection** : regrouper les **dépenses** par libellé (majuscules, espaces autour retirés). Pour un
groupe d'au moins **3** lignes :
- montant = **médiane** des montants, arrondie au centime ;
- jour = jour du mois le plus fréquent (à égalité, le plus petit) ;
- catégorie, sous-catégorie = celles de la ligne la plus récente ;
- périodicité = d'après la **médiane des écarts** (en jours) entre dates triées :

  | Écart médian | Périodicité |
  |---|---|
  | 25 à 35 | Mensuel |
  | 50 à 70 | Bimestriel |
  | 80 à 100 | Trimestriel |
  | 160 à 200 | Semestriel |
  | 340 à 380 | Annuel |
  | autre | aucune : le groupe n'est pas retenu |

**Charges annuelles et semestrielles (Pécule 0.21.0)** : la fenêtre de douze mois n'en voit jamais trois. Pécule les cherche
sur 37 mois : au moins **deux** lignes, tous les écarts dans la même tranche (160 à 200 ou 340 à 380 jours), un montant qui
ne bouge pas de plus de 15 % d'une fois à l'autre, et la dernière pas plus vieille qu'une période (sinon, la charge est
arrêtée). Le montant est le dernier, pas la médiane. Par libellé exact d'abord ; puis, pour ce qui reste, sans les mots de
trois chiffres ou plus (références, dates) : le libellé du groupe est la plus longue suite de mots commune, sans les mots
génériques (PRLV, SEPA, CB…). Une charge mensuelle, bimestrielle ou trimestrielle dont la référence change à chaque fois se
reconnaît de la même façon (trois lignes sur douze mois, écarts et montants réguliers).

Exemple inventé : `PRLV SEPA REF 884512 EAU EXEMPLE` en juin 2025, `… REF 991207 …` en décembre, `… REF 103355 …` en
juin 2026, 90 € → « EAU EXEMPLE », Semestriel.

Sur accord, toutes les lignes des groupes retenus passent à `Récurrent = Oui`.

**Report** (`MajChargesRecurrentes`) : pour chaque libellé dont des dépenses sont marquées `Récurrent = Oui`,
mêmes calculs (périodicité `Mensuel` à défaut). La charge correspondante est celle dont le **libellé bancaire**
(N) est contenu dans le libellé ; si **plusieurs** charges déclarent un libellé bancaire contenu, le libellé est
laissé de côté (ne pas mêler deux contrats) ; à défaut, la charge dont le nom (A) égale le libellé ou dont le
commentaire (J) le contient. Charge trouvée : montant, périodicité, jour mis à jour (Pécule garde la périodicité de
la charge quand elle a déjà le même écart : « Mensuel (10 mois) » ne devient pas « Mensuel »). Sinon, sur accord, une charge
créée : nom = libellé en casse de titre, catégorie, montant, périodicité, jour, Projection et Prévision `Oui`,
libellé bancaire = le libellé, commentaire « Créée depuis le journal le … ».

Exemple inventé : `ABONNEMENT EXEMPLE` prélevé les 5/01, 4/02, 5/03, 6/04 à 9,99 → écarts 30, 29, 32 (médiane 30)
→ Mensuel, 9,99 €, jour 5.

## 5. Détecter les doublons de charges (`DetecterDoublonsCharges`)

Compare chaque paire de charges dont la colonne K ne contient pas `VÉRIFIÉ`. Libellés **normalisés** :
majuscules, accents retirés, tout caractère hors A-Z et 0-9 remplacé par un espace (espaces multiples réduits).
Verdict, le premier qui s'applique :

| Verdict | Condition |
|---|---|
| `DOUBLON` | libellés normalisés identiques |
| `TRES PROBABLE` | les deux font au moins 6 caractères et l'un contient l'autre |
| `A VERIFIER` | au moins 2 mots de 4 lettres ou plus en commun |
| `MEME MONTANT ET CATEGORIE` | montant > 0, montants à moins d'un demi-centime, même périodicité, même catégorie |

Le verdict s'écrit en K des deux lignes (`<verdict> avec ligne <n>`, cumulés par ` | `). Les anciens verdicts sont
effacés avant chaque passage, sauf `VÉRIFIÉ`.

Exemple inventé : « Assurance auto exemple » et « Assurance auto » → `TRES PROBABLE`.

## 6. Macros ponctuelles

`CorrigerPasEcheancier`, l'ajout d'un abonnement particulier et `RenseignerMoisDepartPayPal` ont corrigé une
fois des données ; leur effet est déjà dans le classeur repris. Pécule ne les refait pas.
