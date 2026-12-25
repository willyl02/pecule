# L'échéancier : quand tombe une charge ou un revenu récurrent

Bloc technique de la feuille *Données graph* : BA:BF (charges, mois en cours), BJ:BU (charges, mois par mois),
CA:CF (revenus, mois en cours). Il alimente la projection du mois (voir [tableau-de-bord.md](tableau-de-bord.md))
et la prévision annuelle (voir [prevision.md](prevision.md)).

## 1. Les périodicités (*Paramètres* J5:L30)

| Col. | Champ |
|---|---|
| J | libellé (`Mensuel`, `Bimestriel`, `Trimestriel`, `Semestriel`, `Annuel`, `Mensuel (10 mois)`…) |
| K | occurrences par an |
| L | 1er mois (nom du mois, `Janvier` à `Décembre`) |

## 2. Les trois nombres d'une échéance

Pour une charge (ligne de `tblCharges`) ou un revenu (ligne de `tblRevenus`) :

- **occ** = occurrences par an de sa périodicité (*Charges récurrentes* F = recherche de E dans *Paramètres* J → K).
- **premier mois** (BC, CC), de 1 à 12 :
  - charge : le mois de sa colonne O « 1er mois » s'il est renseigné et reconnu ; sinon le 1er mois de sa
    périodicité (*Paramètres* L) ; sinon 1 ;
  - revenu : le 1er mois de sa périodicité ; sinon 1 (pas de colonne « 1er mois »).
- **pas** (BD, CD) :
  - 0 si occ = 0 (l'échéance ne tombe jamais) ;
  - 1 si le libellé de la périodicité **commence par `Mensuel`** (mois consécutifs) ;
  - sinon `12 / occ` si c'est un entier ; sinon 1.

## 3. La règle « dû au mois m »

```
k   = (m − premier mois) modulo 12        (toujours entre 0 et 11)
dû  = pas > 0  et  k modulo pas = 0  et  k / pas < occ
```

| Périodicité (occ, 1er mois) | pas | Mois dus |
|---|---|---|
| Mensuel (12, janvier) | 1 | tous |
| Trimestriel (4, août) | 3 | août, novembre, février, mai |
| Semestriel (2, janvier) | 6 | janvier, juillet |
| Annuel (1, mars) | 12 | mars |
| Mensuel (10 mois) dès mars (10, mars) | 1 | mars à décembre |
| Mensuel (4 mois) (4, septembre) | 1 | septembre à décembre |
| 5 par an (5, janvier) — 12/5 n'est pas entier | 1 | janvier à mai |

## 4. Ce que produit le bloc

- **Charges, mois en cours** (BA:BF) : jour de prélèvement (BA = colonne I de la charge), occ (BB), premier mois
  (BC), pas (BD), dû ce mois (BE, pour `m = mois de la date du jour`), et **montant dû** (BF) = montant par
  échéance (colonne D) si dû **et** si la charge n'est pas `Projection = Non`.
- **Charges, mois par mois** (BJ:BU, colonnes = mois 1 à 12) : montant par échéance si dû au mois de la colonne
  **et** si la charge n'est pas `Prévision = Non`.
- **Revenus, mois en cours** (CA:CF) : même chose que BA:BF avec la colonne K « Projection » du revenu.
- BH : `− découvert autorisé` sur 31 lignes (ligne de seuil des graphiques).

Exemple inventé : une assurance trimestrielle de 90 € prélevée le 12, 1er mois août. En novembre : k = 3,
3 mod 3 = 0, 3/3 = 1 < 4 → due, 90 € le 12. En décembre : k = 4, 4 mod 3 ≠ 0 → rien.

## 5. Cas limites

- L'échéancier raisonne en **mois de l'année, modulo 12** : un plan limité dans le temps (paiement en 4 fois)
  revient l'année suivante tant qu'il reste dans les charges. Pécule donne une date de fin aux échéancements (voir
  [recurrent.md](recurrent.md)).
- La règle « commence par `Mensuel` » remplace la convention d'origine : sans elle, `Mensuel (4 mois)` (occ 4)
  aurait un pas de 3 et deviendrait trimestriel. Pécule la remplace par une case « mois consécutifs » sur la
  périodicité.
- La macro de surveillance (`DueCeMois`, voir [surveillance.md](surveillance.md)) n'applique **pas** cette
  exception et ne lit que le 1er mois de la périodicité, pas la colonne O de la charge : elle peut se tromper de
  mois pour `Mensuel (4 mois)`. Pécule n'a qu'une règle, celle de ce document.
- Le jour de prélèvement 29, 30 ou 31 d'un mois plus court est ramené au dernier jour du mois par la projection.
- Une périodicité inconnue (absente de *Paramètres* J5:J30) donne occ vide : la charge ne tombe jamais.

## 6. L'échéancier d'une facture (propre à Pécule)

Une facture d'eau mensualisée annonce le prélèvement de son solde et ses mensualités, à leurs dates. Posé sur une charge
(`charges_echeances`), cet échéancier remplace sa périodicité, mois par mois :

- avant la première échéance (à partir du mois courant) : l'ancien montant, là où l'ancien rythme le faisait tomber ;
- de la première échéance à décembre de l'année de la dernière : les montants de la facture ; un mois sans échéance vaut 0 ;
- ensuite : la périodicité de la charge, avec la mensualité la plus fréquente de l'échéancier.

Le **coût annuel** de la charge est alors la somme de l'année de la dernière échéance, solde compris. Un nouvel échéancier
remplace l'ancien à partir de son premier mois. Un montant, un jour, une périodicité ou un 1er mois changé à la main
l'abandonne.

Exemple inventé : solde de 200 € en janvier, puis 50 € de février à octobre → 650 € pour l'année ; rien en novembre et en
décembre.

Une facture d'électricité n'annonce pas ses mensualités : l'échéancier se saisit (mensualité, jour, premier mois, nombre,
solde éventuel) et suit les mêmes règles. La mensualité du compteur d'électricité prend alors la nouvelle valeur.
L'échéancier d'électricité reçu en PDF se lit aussi : chaque ligne du tableau (date, montant) devient un prélèvement.
