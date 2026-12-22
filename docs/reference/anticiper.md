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

## 2. La cagnotte des dépenses prévues (`pecule/cagnotte.py`)

Ce que le foyer prévoit lui-même (table `cagnotte_depenses`) : un nom, un montant, un mois, chaque année ou une seule fois.
Depuis la 0.25.0, les charges n'en font plus partie, même annuelles : elles partent du compte courant.

- **Le plan** (chaque mois) : le plus petit versement, à l'euro au-dessus, qui ne laisse aucun mois à découvert en partant de
  ce qui est de côté, jusqu'au dernier mois qui le demande ; on recommence ensuite. Calculé sur cinq ans, affiché sur douze
  mois, ou jusqu'à la dernière dépense unique. Un **versement choisi** le remplace ; `trou` donne le premier mois à découvert
  et le plus gros manque.
- **Sur les primes** : la prime saisie dans la grille d'un revenu irrégulier (`revenus_mois.prime`, comprise dans le montant
  du mois), tous revenus réunis. Un mois où rien n'est dit est estimé : 20 % de plus que le mois médian, et la prime est
  l'écart à ce mois médian ; 0 saisi : pas de prime. Chaque prime garde de quoi payer ce qui
  tombe après elle, jusqu'à la suivante comprise. Ce qui tombe avant la première doit déjà être de côté.
- **Déjà de côté** : un montant saisi, le solde d'un livret, ou une part de ce solde (table `meta`). Il couvre les dépenses
  dans l'ordre où elles arrivent (`couvert`). `manque` : ce qu'il reste à mettre pour celles des douze prochains mois.
- **Payée** (`payee`, le mois couvert) : une dépense annuelle passe à l'année suivante, une dépense unique sort de la liste ;
  un montant saisi baisse d'autant. Rien n'est rapproché du journal. Une dépense unique dont le mois est passé sans être
  payée reste listée (`en_retard`), sans être comptée.

Exemple inventé : 1 200 € de vacances dans six mois et 100 € déjà de côté → 184 € par mois pendant six mois, puis plus rien.

## 3. « Que faire de cette prime ? » (`pecule/prime.py`)

La même somme, trois usages, rien d'enregistré :

1. **Cagnotte** : ce qui lui manque pour les dépenses d'ici un an. Pour une prime prévue, ce qu'il faut garder sur elle.
2. **Crédits** : le simulateur de remboursement anticipé, durée raccourcie, à la date de la prime. L'indemnité retirée est
   le **maximum légal** : immobilier, six mois d'intérêts sur la somme, 3 % du restant dû au plus ; autre prêt, 1 %
   (0,5 % la dernière année) au-delà de 10 000 € ; rien pour un crédit renouvelable. Le contrat peut prévoir moins.
3. **Livret** : le meilleur taux parmi ceux qui ne sont pas au plafond, sur la même durée que le crédit.

Un crédit vaut le coup s'il économise, indemnité déduite, plus que le livret ne rapporterait. La répartition proposée suit
cet ordre : cagnotte, crédits qui valent le coup (du plus cher au moins cher), livret.
