# Épargne

Feuille *Épargne* : quatre livrets (un par membre du foyer), chacun rattaché à une **sous-catégorie** de la
catégorie `Épargne & placements`. Année = année analysée (*Tableau de bord* C3).

## 1. Par livret (lignes 11 à 14)

**Entrées** : A titulaire, B sous-catégorie rattachée, C solde au 1er janvier (saisi), I solde relevé (saisi,
facultatif) ; C4 = taux du livret (*Paramètres* F5) ; le journal.

| Col. | Règle |
|---|---|
| D Versements | `Σ montant [année, Dépense, sous-catégorie = B]` — un versement est une dépense du compte courant |
| E Retraits | `Σ montant [année, Revenu, sous-catégorie = B]` |
| F Solde estimé | `C + D − E` |
| G Intérêts projetés | `ARRONDI(taux × C + taux × (D − E) / 2, 2)` |
| H Solde au 31/12 | `F + G` |
| J Écart | `I − H` ; vide si I = 0 |

Ligne 15 : totaux de C à I.

Exemple inventé : solde au 1er janvier 1 000, versements 600, retraits 100, taux 3 % → solde estimé 1 500 ;
intérêts 0,03 × 1 000 + 0,03 × 500 / 2 = 37,50 ; fin d'année 1 537,50.

## 2. En tête (C4:C7) et contrôle d'attribution (C18:C20)

| Cellule | Règle |
|---|---|
| C5 Total au 1er janvier | `Σ C` |
| C18 Mouvements épargne du journal | `Σ montant [année, Dépense, catégorie = Épargne & placements] − Σ montant [année, Revenu, catégorie = Épargne & placements]` |
| C19 Dont attribué aux livrets | `Σ D − Σ E` |
| C20 Reste à reclasser | `C18 − C19` — doit tendre vers 0 |
| C6 Total estimé aujourd'hui | `Σ F + C20` |
| C7 Total projeté au 31 décembre | `Σ H + C20` |

**Cas limites**
- Les intérêts supposent les versements nets placés **en moyenne à mi-année** ; les quinzaines du livret ne sont
  pas modélisées.
- Les mouvements ne filtrent pas sur `budget = Oui` ni sur la catégorie : seule la sous-catégorie compte.
- Le « reste à reclasser » est ajouté aux totaux sans intérêts.
- Le classeur n'a qu'une année de soldes au 1er janvier (saisie écrasée chaque année). Pécule garde un solde au
  1er janvier par livret et par année.

**Cellules** : D11:H15, C5:C7, C18:C20. Le tableau de bord reprend C6 (épargne estimée) et C18 (versé cette
année).

## Les relevés de la banque (0.34.0)

Un livret peut recevoir les CSV de la banque (`pecule/releves_livrets.py`, tables `livrets_mouvements` et `livrets_releves`). Le
numéro du nom de fichier désigne le livret ; il est demandé la première fois, puis retenu sur ce PC (`livrets.numero`).

- Un fichier remplace les mouvements du livret sur sa période : le relire ne double rien. Un fichier sans ligne compte aussi.
- Sur les jours couverts, les versements et retraits viennent de la banque ; ailleurs, du journal et des charges liées. Rien n'est
  écrit au journal, et le contrôle d'attribution ne regarde que lui.
- Le premier solde à une date de janvier, moins les mouvements du mois jusque-là, est le solde relevé au 31 décembre (sauf s'il est
  saisi). Il ouvre l'année suivante.
- Les intérêts sont réels si la banque les a crédités (libellé « INTERETS », de décembre à la mi-janvier), ou si elle couvre toute l'année
  et que le solde relevé est connu : relevé − 1er janvier − versements + retraits. Sinon ils restent projetés.

## Le patrimoine : les crédits et la projection (0.35.0)

`pecule/patrimoine.py`, et sa propre page depuis la 0.36.0. Dettes = dettes saisies à la main + restant dû des crédits (`dont_credits`).

- Restant dû à une date passée : les échéances remontées depuis le dernier chiffre de la banque, jusqu'au début du crédit, à son
  capital ou au premier mois ; à venir : son échéancier. Une réserve payée par ses achats vaut la somme de ses achats.
- Une dette saisie avant que les crédits comptent est peut-être l'un d'eux : tant que personne ne l'a dit
  (`patrimoine_elements.dans_credits`), les crédits ne sont pas ajoutés. « C'est un crédit » : elle ne compte plus ici.

**Projection**, mois par mois : comptes + livrets × (1 + taux) + biens × (1 + évolution) − dettes restantes + ce qui est mis de côté.

- Mis de côté : la hausse moyenne des comptes et des livrets sur les douze derniers mois entiers (trois au moins), sans les intérêts ni
  les remboursements anticipés ; ou le montant saisi. Scénarios prudent et haut : l'écart choisi, en moins et en plus.
- Une dette saisie à la main garde sa dernière valeur. « Garder les mensualités » ajoute celles des crédits finis, dès le mois suivant.
