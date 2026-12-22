# Budgets du mois, cagnotte et primes

Page propre à Pécule (0.22.0), sans équivalent dans le classeur.

## 1. Les budgets du mois en direct (`pecule/budgets_en_direct.py`)

Une ligne par catégorie qui a un budget dans la [prévision](prevision.md) (réglage de l'année ou saisie du mois) ou une
dépense ce mois-ci. **Dépensé** : vision budget, achats de carte à leur date. **Reste** : budget − dépensé.

| État | Quand |
|---|---|
| `sans` | pas de budget (la moyenne des six mois d'avant est proposée) |
| `attente` | aucun relevé ne couvre encore ce mois |
| `depasse` | dépensé > budget |
| `vite` | mois en cours : la part dépensée dépasse de plus de 10 points la part du mois déjà relevée |
| `ok` | le reste |

Le rythme se mesure au dernier relevé, pas à la date du jour. Changer un budget ici le change dans la prévision.

## 2. La cagnotte des charges annuelles (`pecule/cagnotte.py`)

Les échéances des douze prochains mois qui ne tombent pas tous les mois ([echeancier.md](echeancier.md)). Une charge qui
alimente un livret, ou rangée en Épargne, n'en fait pas partie.

- **Chaque mois** : coût annuel / 12, à l'euro au-dessus. `a_avoir` = ce que la cagnotte doit déjà contenir pour que ce
  rythme suffise dès la prochaine échéance ; `manque` = ce qui lui manque.
- **Sur les primes** : la prime saisie dans la grille d'un revenu irrégulier (`revenus_mois.prime`, comprise dans le montant
  du mois), tous revenus réunis. Un mois où rien n'est dit est estimé : 20 % de plus que le mois médian, et la prime est
  l'écart à ce mois médian ; 0 saisi : pas de prime. Chaque prime garde de quoi payer ce qui
  tombe après elle, jusqu'à la suivante comprise. Ce qui tombe avant la première doit déjà être de côté.

Ce qui est déjà de côté : un montant saisi, le solde d'un livret, ou une part de ce solde (table `meta`).

- **Le plan** : le plus petit versement mensuel, à l'euro au-dessus, qui ne laisse aucun mois à découvert en partant de ce
  qui est de côté, jusqu'au mois qui serre le plus ; on recommence ensuite, jusqu'à ce que le coût annuel / 12 suffise.
- **Versement choisi** : il remplace le plan ; `trou` donne le premier mois à découvert et le plus gros manque.
- **Ce qu'elle paie** : une charge peut en sortir (`charges.hors_cagnotte`, sans effet ailleurs) et on ajoute des dépenses
  prévues (`cagnotte_depenses`), chaque année ou une fois. Une dépense prévue compte jusqu'à la fin de son mois : elle n'est
  pas rapprochée du journal.

Exemple inventé : 1 200 € de charges par an, dont 300 € avant la prime de mai → 300 € à avoir déjà, puis de quoi payer les
900 € suivants pris sur les primes.

## 3. « Que faire de cette prime ? » (`pecule/prime.py`)

La même somme, trois usages, rien d'enregistré :

1. **Cagnotte** : ce qui lui manque. Pour une prime prévue, ce qu'il faut garder sur elle.
2. **Crédits** : le simulateur de remboursement anticipé, durée raccourcie, à la date de la prime. L'indemnité retirée est
   le **maximum légal** : immobilier, six mois d'intérêts sur la somme, 3 % du restant dû au plus ; autre prêt, 1 %
   (0,5 % la dernière année) au-delà de 10 000 € ; rien pour un crédit renouvelable. Le contrat peut prévoir moins.
3. **Livret** : le meilleur taux parmi ceux qui ne sont pas au plafond, sur la même durée que le crédit.

Un crédit vaut le coup s'il économise, indemnité déduite, plus que le livret ne rapporterait. La répartition proposée suit
cet ordre : cagnotte, crédits qui valent le coup (du plus cher au moins cher), livret.
