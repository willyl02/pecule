# Comprendre : analyse, tendances, explorateur, graphiques

Toutes ces feuilles suivent l'année analysée (*Paramètres* R9) et la vision budget (`budget = Oui`). Notation :
`B(conditions) = Σ montant [année analysée, budget = Oui, conditions]`.

## 1. Analyse croisée (*Analyse*)

Sélecteur de type en E3 : `Dépense`, `Revenu` ou `(Tous)` (F3 traduit `(Tous)` en « non vide »).

### 1.1 Catégories × mois (A5:P36)

| Zone | Règle |
|---|---|
| A6:A35 | les catégories, dans l'ordre du référentiel (30 au plus) |
| B:M (mois m) | `B(catégorie = A, mois = m, type = E3)` |
| N Total | `Σ B:M` |
| O Moyenne/mois | `N / 12` |
| P % du total | `N / N36` |
| ligne 36 | totaux par mois ; O36 = `N36 / 12` |

### 1.2 Classement des sous-catégories (A39:E159)

A40:A159 = les sous-catégories du référentiel (120 places), B = leur catégorie parente. C = `B(sous-catégorie =
A, type = E3)` ; D = `C / 12` ; E = `C / N36`.

### 1.3 Détail mensuel d'une catégorie (A163:P182)

Catégorie choisie en B164 ; A167:A181 = ses sous-catégories (15 au plus, dans l'ordre du référentiel) ; mois par
mois `B(sous-catégorie = A, mois = m, type = E3)`, total N, moyenne `N / 12`, part `N / N182` ; ligne 182 = totaux.

**Cas limites**
- Les sommes par sous-catégorie **ne filtrent pas la catégorie** : deux sous-catégories de même nom dans deux
  catégories sont additionnées ensemble. Pécule filtre sur le couple (catégorie, sous-catégorie).
- `(Tous)` additionne revenus et dépenses dans la même case.
- Les lignes « hors liste » (catégorie absente du référentiel) n'apparaissent dans aucune ligne, mais comptent
  dans les totaux du tableau de bord.

**Cellules** : B6:N36 et C40:E159.

## 2. Tendances (*Tendances*)

### 2.1 Pareto des sous-catégories (A6:F40)

**Ce que montre le bloc** : les 30 sous-catégories les plus lourdes et la part cumulée qu'elles représentent.

**Règle** : classer les sous-catégories par montant `C` du § 1.2, décroissant (à montant égal, celle placée le plus
bas dans le référentiel d'abord : la clé de tri est `montant + rang de ligne / 100 000`) ; ne garder que les montants
> 0.

| Col. | Règle (rang r) |
|---|---|
| B, C | sous-catégorie et montant du rang r |
| D Part | `C / total des catégories` (*Analyse* N36) |
| E Part cumulée | `Σ D` jusqu'au rang r |
| F Zone | `A — l'essentiel` si E ≤ 80 % ; `B — secondaire` si ≤ 95 % ; sinon `C — marginal` |

C37 = somme des 30 ; C39 = nombre de rangs en zone A ; C40 = nombre de sous-catégories de montant > 0.

### 2.2 Moyenne mobile sur 3 mois (A46:F59)

| Col. | Règle (mois m) |
|---|---|
| B Dépenses | dépenses du mois (*Tableau de bord* D) |
| C Moyenne mobile | à partir de mars : moyenne de B sur m − 2, m − 1, m |
| D Écart à la moyenne | `B / B59 − 1` ; vide si B = 0 |
| E Revenus | revenus du mois (*Tableau de bord* C) |
| F Solde | `E − B` |
| ligne 59 | moyenne des mois **actifs** : moyenne des valeurs > 0 de chaque colonne |

**Cas limite** : les mois futurs valent 0 et entrent dans la moyenne mobile (le classeur compte trois nombres, pas
trois mois actifs) : la courbe plonge en fin d'année. Pécule n'affiche pas la moyenne mobile d'un mois futur.

### 2.3 Règle 50/30/20 (A64:F69, calcul en AA65:AC94)

**Ce que montre le bloc** : la répartition des dépenses entre besoins, envies et épargne.

**Règle** : pour chaque catégorie, `B(type = Dépense, catégorie)` ; additionner selon la nature 50/30/20 de la
catégorie (*Paramètres* AI) :

| Nature | Cible | Contenu par défaut |
|---|---|---|
| Besoin | 50 % | logement, énergie, courses, transport, assurances, santé, crédits, impôts, enfants |
| Envie | 30 % | alimentation extérieure, loisirs, abonnements, équipement, divers |
| Épargne | 20 % | épargne et placements |
| Non classé | — | débit différé sans détail, paiements non ventilés |

B = montant de la nature ; B69 = total ; C = `B / B69` ; E = `C − cible`.

**Cas limites**
- Les parts sont calculées sur les **dépenses**, pas sur le revenu (le classeur le dit lui-même en F67).
- Le total par nature ne lit que les 25 premières catégories (lignes 65 à 89) alors que 30 sont calculées : une
  26e catégorie serait ignorée. Pécule prend toutes les catégories.

## 3. Explorateur (*Explorateur*)

**Filtres** (C5:C11) : année ; période (*Paramètres* AD:AF : `Année entière` = mois 1 à 12, `1er trimestre` = 1 à 3
… `4e trimestre` = 10 à 12, puis chaque mois seul) ; type (`(Tous)`, `Dépense`, `Revenu`) ; catégorie
(`(Toutes)` ou une) ; sous-catégorie (`(Toutes)` ou une de la catégorie choisie) ; compte (`(Tous)` ou un) ;
inclure les lignes hors budget (`Oui` / `Non`).

Notation : `S(conditions) = Σ montant [année = C5, mois de début ≤ mois ≤ mois de fin, filtres, conditions]` où un
filtre « tous / toutes » devient « non vide » et `Non` (hors budget) devient `budget = Oui`.

| Cellule | Règle |
|---|---|
| C16 Montant total | `S()` |
| C17 Nombre d'opérations | `nb` avec les mêmes conditions |
| C18 Montant moyen | `C16 / C17` |
| C19 Opération la plus élevée | montant du rang 1 du classement ci-dessous |
| C20 Mois couverts | `fin − début + 1` |
| C21 Moyenne par mois | `C16 / C20` |
| C22 Part dans l'année | `C16 / Σ montant [année = C5, même type, même filtre budget]` |
| C23 Même période, année précédente | `S()` avec année = C5 − 1 |
| C24 Évolution | `C16 / C23 − 1` ; vide si C23 = 0 |
| C28:F39 | par mois de la période : montant, nombre, moyenne, part de C16 ; vides hors période |
| B45:G59 | les 15 plus grosses opérations de la sélection : date, libellé, catégorie, sous-catégorie, compte, montant |

**Cas limites**
- Avec « tous / toutes », le critère « non vide » **exclut** les lignes dont le champ est vide (une sous-catégorie
  vide sort du total), alors que le classement des 15 plus grosses les garde. Pécule traite « toutes » comme
  « aucun filtre » partout.
- À montant égal, la ligne la plus basse du journal sort la première au classement.

## 4. Graphiques (*Graphiques*, calculs dans *Données graph*)

| N° | Graphique | Données |
|---|---|---|
| ① | Le rythme du foyer | par mois : revenus et dépenses en barres (*Tableau de bord* C, D), solde du compte en fin de mois en courbe (G, axe de droite) |
| ② | Où est passé l'argent (cascade) | départ = revenus de l'année (vision budget) ; retirer les **8** plus grosses catégories (*Analyse* N, type choisi) une à une ; puis « Autres dépenses » = dépenses de l'année − Σ des 8 ; arrivée « Solde de l'année » = revenus − tout ce qui précède. Chaque marche part de la base `revenus − marches précédentes` |
| ③ | Les postes les plus lourds | les **12** sous-catégories les plus lourdes (même classement qu'au § 2.1) |
| ④ | Ce qui part avant tout choix | coût annuel des charges récurrentes **par catégorie**, les **8** plus lourdes (*Charges récurrentes* Q) |
| ⑤ | Fixe contre variable | par mois : dépenses (barres) et socle fixe = charges fixes annuelles / 12 (ligne) |
| ⑥ | La part identifiée | par mois : dépenses identifiées = dépenses − débit différé − paiements non ventilés ; débit différé = `B(Dépense, catégorie = Débit différé, mois)` ; paiements non ventilés = `B(Dépense, catégorie = Paiements non ventilés, mois)` |

Graphiques « santé du compte » du tableau de bord (*Données graph* AQ:AU), par mois **renseigné** (revenus ≠ 0) :
excédent = `MAX(0, solde du mois)`, déficit = `MIN(0, solde du mois)`, charges fixes = charges fixes annuelles / 12,
taux d'épargne du mois. Et les 12 charges récurrentes individuelles les plus coûteuses (AN:AO).

Classements : toujours décroissants, à égalité la ligne la plus basse d'abord (clé `montant + ligne / 100 000`) ;
un rang sans montant positif est vide.

**Cas limite** : la cascade prend les catégories du **type choisi** dans *Analyse* mais retire les **dépenses** du
tableau de bord : si l'on choisit `Revenu`, elle n'a plus de sens. Pécule construit la cascade sur les dépenses
seulement.

## 5. Comparer deux périodes (Pécule, 0.35.0)

`pecule/comparer.py`, vision budget.

- L'autre période : la même durée juste avant (des mois entiers restent des mois entiers), un an plus tôt, la moyenne des 3, 6 ou 12
  mois d'avant (pour un mois ; un mois d'avant le journal ne compte pas pour zéro), ou des dates.
- Une période pas encore toute relevée arrête l'autre au même jour, sauf demande contraire.
- Les catégories de nature Épargne sont comptées à part : ce ne sont pas des dépenses.
- Un commerce se reconnaît aux mots de son libellé, sans dates ni références ; les quarante qui ont le plus bougé sont rendus.

**Les dépenses, jour après jour** : les dépenses du mois additionnées (sans l'épargne), face au mois d'avant et à la moyenne des
trois mois d'avant. Fin estimée = total du jour + ce que la moyenne dépense entre ce jour et la fin du mois.

**La frise du mois** (`pecule/frise.py`) : les mouvements du compte suivi, jour par jour, sur quatre lignes (revenus, charges,
achats, épargne) ; après le dernier relevé, ce que la projection du mois attend.
