# Prévision annuelle

Feuille *Prévision annuelle*. Colonnes B à M = mois 1 à 12 de l'année analysée ; N = total de l'année ;
O = réglage de simulation ; P = moyenne des mois réels.

## 1. Statut et mode de chaque mois (lignes 11 à 14)

| Ligne | Règle |
|---|---|
| 11 Statut | mois < mois du jour → `Réalisé` ; = → `En cours` ; > → `À venir` |
| 12 Mode | choisi : `Auto`, `Réel` ou `Simulation` |
| 13 Mode appliqué | `Auto` → `Réel` si mois < mois du jour, sinon `Simulation` ; sinon le mode choisi |
| 14 Contrôle | en `Réel` seulement : vide si le total des revenus (19) et le total des sorties (37), arrondis au centime, égalent les revenus et les dépenses du mois en vision budget ; sinon « Écart avec le journal » |

**Réel** lit le journal ; **Simulation** prend le réglage de la colonne O, ou une valeur saisie **par-dessus**
la formule dans la case du mois. Changer le mode d'une colonne réécrit toutes ses formules (lignes 11 à 42) et
efface donc ces saisies (macro `RecalerColonnePrevision`, déclenchée à chaque modification de la ligne 12).

## 2. Les postes (lignes 16 à 34)

Notation : `budget(m, conditions) = Σ montant [année analysée, mois = m, budget = Oui, conditions]`.

| Ligne | Poste | Réel (mois m) | Simulation |
|---|---|---|---|
| 16 | Salaires | `budget(m, Revenu, catégorie = Salaires)` | O16 |
| 17 | Prestations & allocations | `budget(m, Revenu, catégorie = Prestations & allocations)` | O17 |
| 18 | Autres revenus | `budget(m, Revenu) − ligne 16 − ligne 17` | O18 |
| 19 | Total des revenus | `16 + 17 + 18` | idem |
| 22 | Charges cochées Prévision | `budget(m, Dépense) − ligne 34` (tout ce qui n'est pas un budget variable) | somme de l'échéancier du mois m (BJ:BU, charges `Prévision ≠ Non`, voir [echeancier.md](echeancier.md)) |
| 25 à 33 | Budgets variables : Alimentation (courses), Alimentation (extérieur), Transport, Équipement & travaux, Loisirs & vacances, Paiements non ventilés, Épargne & placements, Santé, Divers | `budget(m, Dépense, catégorie = poste)` | O25 à O33 |
| 34 | Total des budgets | `Σ lignes 25 à 33` | idem |

## 3. Le résultat (lignes 37 à 42)

| Ligne | Règle (mois m) |
|---|---|
| 37 Total des sorties | `22 + 34` |
| 38 Solde du mois | `19 − 37` |
| 39 Solde cumulé | mois passé : solde réel du compte en fin de mois (*Tableau de bord* G, voir [tableau-de-bord.md](tableau-de-bord.md)) ; mois en cours : solde au 1er du mois (*Tableau de bord* C49) + solde du mois ; mois futur : solde cumulé du mois précédent + solde du mois |
| 40 Débits différés en attente | Réel : `dépenses − revenus [date ≤ fin du mois m, règlement carte > fin du mois m, compte ≠ compte rapproché]` (achats carte faits, pas encore prélevés) ; Simulation : O40 |
| 41 Marge de manœuvre | `39 − 40 − charges de l'échéancier du mois m + 1` (décembre : celles de janvier) |
| 42 Découvert autorisé | `− découvert autorisé` |

En tête de feuille :

| Cellule | Règle |
|---|---|
| C4 | solde de départ = solde au 1er du mois en cours (*Tableau de bord* C49) |
| C5 | solde projeté au 31 décembre = M39 |
| C6, D6 | marge la plus faible = `MIN(B41:M41)` et le nom de son mois |
| C7 | découvert autorisé (*Paramètres* I5) |
| C8 | reste avant le découvert = `C6 + C7` ; négatif = découvert dépassé |

Colonne N : total de l'année de chaque ligne. Colonne P : moyenne des mois dont le mode appliqué est `Réel`.

Exemple inventé (mois futur, simulation) : revenus 2 600 + 100 + 50 = 2 750 ; charges de l'échéancier 1 300 ;
budgets variables 1 100 → sorties 2 400, solde du mois +350. Solde cumulé précédent 1 700 → 2 050. Débits
différés 400, charges du mois suivant 1 300 → marge 2 050 − 400 − 1 300 = 350.

## 4. Cas limites

- La marge retire les charges du **mois suivant** : celles du mois sont déjà dans le solde du mois. Les retirer
  deux fois serait faux.
- La ligne 22 en Réel est un reste (`dépenses − budgets variables`) : elle contient aussi les dépenses
  exceptionnelles hors des neuf postes.
- Le mois en cours en `Auto` est en `Simulation` : dans le classeur, son solde est un mois complet simulé, ajouté au
  solde réel du 1er. Pécule (0.21.0) le fait finir comme la **Projection du mois** : solde réel, plus ce qui est encore
  attendu ([a-venir.md](a-venir.md)), moins les débits différés et le reste des budgets. Une saisie par-dessus remplace ce
  qui est attendu (il en reste la saisie moins ce qui est déjà au journal). Seuls écarts possibles avec la Projection :
  les charges cochées pour l'une et pas pour l'autre, et un revenu réglé à la main sans revenu récurrent.
- Les neuf postes variables sont écrits en dur dans les formules. Pécule les tire d'un drapeau « budget
  variable » sur la catégorie.
- Les saisies par-dessus ne survivent pas à un changement de mode : Pécule les garde (poste × mois) et les
  ignore tant que le mois n'est pas en simulation.

## 5. D'une année à l'autre (Pécule 0.21.0)

- Une année pas encore réglée **reprend**, poste par poste, le réglage de la dernière année réglée avant elle
  (`repris_de` : l'année d'origine). De même pour les montants du mois des revenus irréguliers. Au 1er janvier, budgets et
  primes ne retombent donc pas à zéro.
- « **Préparer 2027** » (`POST /api/prevision/preparer`) copie pour de bon ce que l'année emprunte ; ce qu'elle a déjà
  ne change pas. Ensuite, changer 2026 ne change plus 2027.
- Vider un montant repris le met à 0 (ou au montant habituel pour un salaire) : il ne revient pas.
- Une année à venir part du solde prévu à la fin de l'année d'avant (cinq ans devant au plus).
