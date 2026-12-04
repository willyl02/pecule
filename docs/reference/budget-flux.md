# Flux budget : d'où vient l'argent, où il va

Feuille *Flux budget*, année analysée en D4. Tout est en formules ; la macro `DessinerFluxBudget` ne fait que
dessiner le schéma (colonnes de blocs reliées par des rubans) à partir de ces chiffres.

## 1. Par catégorie (lignes 18 à 42)

**Entrées** : les catégories du référentiel (A = nom, B = type) ; le journal ; le coût annuel des charges
récurrentes ; un **bloc forcé** facultatif par catégorie (F).

| Col. | Règle |
|---|---|
| C Dépense réalisée | `Σ montant [année, Dépense, budget = Oui, catégorie = A]` |
| D Revenu réalisé | `Σ montant [année, Revenu, budget = Oui, catégorie = A]` |
| E Récurrent annuel | `Σ coût annuel des charges récurrentes [catégorie = A]` |
| F Bloc forcé | saisi : `Depenses incompressibles`, `Depenses compressibles`, `Epargne` ou `Mixte` (écrits sans accents) |
| G Bloc retenu | F s'il est renseigné ; sinon `Epargne` pour « Épargne & placements » ; sinon `Mixte` |
| H Incompressible | `C` si G = incompressibles ; `MIN(C, E)` si Mixte ; sinon 0 |
| I Compressible | `C` si G = compressibles ; `C − MIN(C, E)` si Mixte ; sinon 0 |
| J Épargne | `C` si G = Epargne ; sinon 0 |
| K Total dépense | `H + I + J` |

Autrement dit, en automatique, la part d'une catégorie couverte par ses charges récurrentes est incompressible,
le reste est compressible.

## 2. La synthèse (D5:E15)

| Cellule | Règle |
|---|---|
| D5 Revenus | `Σ montant [année, Revenu, budget = Oui]` |
| D6 Dépenses | `Σ montant [année, Dépense, budget = Oui]` |
| D7 Solde | `D5 − D6` |
| D8 Trésorerie mobilisée | `MAX(0, −D7)` : ce qui a été dépensé au-delà des revenus |
| D9 Non affecté | `MAX(0, D7)` : ce qui reste, ni dépensé ni placé |
| D10 Total des entrées | `D5 + D8` |
| D11 Dépenses incompressibles | `Σ H` |
| D12 Dépenses compressibles | `Σ I + D14` |
| D13 Épargne | `Σ J` |
| D14 Dépense hors liste | `D6 − Σ K` : dépenses dont la catégorie n'est pas au référentiel |
| D15 Revenu hors liste | `D5 − Σ D` |
| E11:E13 | parts de D6 |

Exemple inventé : revenus 30 000, dépenses 31 000 → trésorerie mobilisée 1 000, entrées 31 000. Logement
dépense 9 000 pour 8 400 de charges récurrentes → 8 400 incompressible, 600 compressible.

**Le schéma** : à gauche les entrées (revenus par catégorie, trésorerie mobilisée), au centre les trois blocs
(incompressible, compressible, épargne) plus « non affecté », à droite les catégories de dépense.

**Cas limites**
- Les dépenses hors liste sont rangées dans le compressible.
- Les formules lisent 25 catégories (lignes 18 à 42) ; une 26e passerait en hors liste. Pécule prend toutes les
  catégories.
