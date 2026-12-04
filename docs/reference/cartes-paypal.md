# Cartes à débit différé et PayPal

## 1. Cartes (*Cartes*)

Une carte à débit différé est un **compte** du journal (`Carte NNNN (titulaire)`). Ses achats y sont importés un
par un (voir [import.md](import.md)) ; le compte courant porte une ligne groupée `DEBIT DIFFERE … NNNN` par
règlement. Année analysée en C3. Notation : `NNNN` = quatre derniers chiffres de la carte.

### 1.1 Synthèse par carte (A6:J10)

| Col. | Règle (carte de la ligne) |
|---|---|
| B Titulaire | saisi |
| C Nb d'achats | `nb [compte = carte, année]` |
| D Total des achats | `Σ montant [compte = carte, année]` |
| E Panier moyen | `D / C` |
| F, G 1er et dernier achat | plus petite et plus grande date `[compte = carte, année]` |
| H Règlements prélevés | `Σ montant [libellé commence par « DEBIT DIFFERE » et finit par NNNN, année]` |
| I Écart | `D − H` |
| J Détail disponible | `AUCUN` si C = 0 ; `COMPLET` si `|I| < 0,02` ; sinon `PARTIEL` |

Ligne 10 : totaux. Un écart non nul signifie une période d'achats pas encore prélevée, ou un détail de carte non
importé.

### 1.2 Rapprochement des règlements, mois par mois (A15:J28)

Pour chaque mois `m` de l'année et chaque carte :
- **prélevé** = `Σ montant [libellé DEBIT DIFFERE…NNNN, règlement carte dans le mois m]` ;
- **détaillé** = `Σ montant [compte = carte, règlement carte dans le mois m]`.

H = total prélevé, I = total détaillé, J = `I − H` (écart nul : le détail reconstitue exactement le règlement).
Ligne 28 : totaux.

### 1.3 Répartitions (lignes 33 à 205)

- Par catégorie (A33:F63) : `Σ montant [compte = carte, catégorie, année]` par carte, total, part du total,
  moyenne `total / 12`.
- Mois par mois (A68:D79) : `Σ montant [compte = carte, année, mois]` par carte et total.
- Par sous-catégorie (A85:F205) : `Σ montant [compte = carte, sous-catégorie, année]`, total, part.

Exemple inventé : carte 1111, 42 achats pour 1 260 € → panier 30 € ; règlements DEBIT DIFFERE de l'année :
1 180 € → écart 80 € (les achats du dernier mois ne sont pas encore prélevés) → `PARTIEL`.

**Cas limites**
- Les sommes ne regardent **pas le type** : un remboursement sur la carte s'**ajoute** aux achats au lieu de s'en
  retrancher (la neutralisation de l'import, elle, le retranche). Pécule retranche partout les revenus d'une
  carte.
- Les noms des cartes sont écrits en dur dans les formules, et les répartitions ne connaissent que deux cartes.
  Pécule prend tous les comptes de nature « carte à débit différé ».
- La synthèse filtre l'année sur la **date de la ligne**, le rapprochement sur la **date de règlement** : les deux
  ne se comparent pas en début d'année.

## 2. PayPal (*PayPal*, `tblPayPal`)

| Col. | Champ |
|---|---|
| A | Date |
| B | Heure |
| C | Marchand |
| D | Nature (voir [import.md](import.md) § 7) |
| E | Type PayPal (brut) |
| F | État |
| G | Montant (signé, tel que PayPal l'exporte) |
| H | N° de transaction |
| I, J | Catégorie, sous-catégorie (natures Achat et Prélèvement bancaire) |
| K | Correspondance bancaire : date de la ligne du journal appariée |
| L | Écart (j) : jours entre la ligne PayPal et la ligne du journal |

### Rapprochement avec le journal (`RapprocherPayPal`)

**Ce que fait l'étape** : retrouver, pour chaque ligne « PAYPAL » du relevé bancaire, l'achat PayPal qu'elle
alimente, pour écrire le marchand dans le commentaire et, si besoin, la catégorie.

**Règle** :
1. Effacer les colonnes K et L.
2. Pour chaque ligne du journal datée dont le libellé (majuscules, espaces retirés) **commence par** `PAYPAL`,
   avec montant signé `s` (négatif pour une dépense) : chercher, parmi les lignes PayPal de nature
   `Prélèvement bancaire` **pas encore prises**, celles dont `|montant PayPal + s| < 0,005` (montants opposés) et
   dont la date PayPal est **0 à 6 jours avant** (ou le même jour que) la date bancaire ; garder la plus proche (à
   égalité, la première du relevé).
3. Si trouvée : la marquer prise ; K = date bancaire, L = écart en jours. Si la ligne PayPal a un marchand :
   - commentaire de la ligne du journal = `PayPal : <marchand>` s'il était vide ou commençait déjà par `PayPal : ` ;
   - si la catégorie de la ligne du journal est `Paiements non ventilés` ou `À classer`, et que la ligne PayPal a
     une catégorie autre que `À classer`, recopier catégorie et sous-catégorie.

Exemple inventé : journal `PAYPAL EUROPE` −25,00 le 12/03 ; relevé PayPal « Prélèvement bancaire » +25,00 le 10/03,
marchand « Boutique Exemple », catégorie Loisirs & vacances / Livres → appariés (2 jours), commentaire
`PayPal : Boutique Exemple`, catégorie recopiée.

**Cas limites**
- La feuille annonce « un à cinq jours plus tôt » ; la macro accepte de 0 à 6 jours. C'est la macro qui fait foi.
- Le marchand d'une ligne « Prélèvement bancaire » vient de l'achat passé à la même seconde (voir
  [import.md](import.md) § 7) : sans cet achat dans le relevé, il n'y a pas de marchand à recopier.
- Un commentaire écrit à la main (qui ne commence pas par `PayPal : `) n'est jamais écrasé.
