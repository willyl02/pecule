# Fiscalité (page « Impôts ») : taxe foncière, fiscalité locale du logement, impôt sur le revenu

Trois feuilles préparées une ligne par année jusqu'en 2046. Une année est **réelle** quand son avis est saisi,
sinon elle est **projetée** à partir de la précédente. Les hypothèses viennent de *Paramètres* R5:R8 :

| Cellule | Hypothèse |
|---|---|
| R5 | frais de gestion sur les taxes foncières et la GEMAPI |
| R6 | frais de gestion sur la TEOM |
| R7 | frais de gestion sur la taxe spéciale d'équipement (TSE) |
| R8 | revalorisation prévisionnelle des bases |

## 1. Taxe foncière (*Taxe foncière*, lignes 5 à 29)

| Col. | Champ | Règle |
|---|---|---|
| A | Année | |
| B | Base | saisie ; projection : `ARRONDI(base précédente × (1 + R8), 0)` |
| C | Évolution de la base | `B / B précédente − 1` |
| D, F, H, J, L | Taux commune, intercommunalité, TEOM, TSE, GEMAPI | saisis ; projection : taux de l'année précédente |
| E, G, I, K, M | Cotisations | `ARRONDI(base × taux, 0)` ; vide si le taux est vide (taxe non appliquée) |
| N | Total des cotisations | `E + G + I + K + M` |
| O | Frais de gestion | `ARRONDI(R5 × (E + G + M) + R6 × I + R7 × K, 0)` |
| P | Total calculé | `N + O` |
| Q | Montant de l'avis | saisi |
| R | Écart | `P − Q` — doit valoir 0 sur une année réelle |
| S | Évolution du total | `P / P précédent − 1` |
| T | Statut | base vide → `à compléter` ; avis vide → `projection` ; sinon `réel` |

Exemple inventé : base 2 000, taux commune 20 %, interco 5 % → 400 + 100 = 500 ; frais 3 % → 15 ; total 515.

**Cas limites** : un taux vide signifie que la taxe n'existe pas cette année-là (une taxe supprimée, une autre
apparue) ; la projection recopie les taux, y compris les vides.

## 2. Fiscalité locale du logement (*Fiscalité locale*)

### 2.1 Ce que coûte le logement chaque année (lignes 6 à 31)

| Col. | Règle |
|---|---|
| B Taxe foncière | total calculé de la taxe foncière de l'année (*Taxe foncière* P) |
| C Service déchets | saisi pour les années réelles ; à partir de la 1re année projetée : coût déchets projeté (B99), recopié ensuite |
| D Total | `B + C` |
| E Évolution | `D / D précédent − 1` |
| F Coût / mois | `D / 12` |
| G Part déchets | `C / D` ; pour la **première année**, une constante écrite dans la formule (le coût de la taxe d'ordures ménagères, alors incluse dans la taxe foncière) divisée par D |
| H Statut | statut de la taxe foncière de l'année |

Ligne 31 : évolution depuis la première année (dernier total non vide − premier, en euros, en %, et par mois).

### 2.2 La facture déchets (lignes 36 à 59)

B tarif annuel, C abonnement facturé, D régularisation de l'année précédente (saisis) ; E total facturé =
`C + D` ; F contrôle = `OK` si `|E − service déchets de la même année au § 2.1| < 0,01`, sinon `ÉCART` ;
G références des factures (texte).

### 2.3 Le nombre de levées de bac (lignes 64 à 87)

B levées réalisées (saisi) ; C forfait inclus = B92 ; D levées supplémentaires = `MAX(0, B − C)` ; E coût des
levées supplémentaires = `D × B93` ; F abonnement (saisi) ; G coût réel = `F + E` ; H coût moyen par levée = `G / B` ;
I intervalle moyen = `365 / B` jours.

### 2.4 Simulation : une sortie de bac en moins (B92:B101)

Saisis : B92 forfait de levées inclus par an, B93 prix d'une levée supplémentaire, B94 objectif de levées par an,
B95 tarif d'abonnement retenu pour l'avenir. Calculés : B96 levées moyennes = moyenne des **trois premières
années** (B64:B66) ; B97 écart à l'objectif = `B96 − B94` ; B98 économie annuelle = `MAX(0, B97) × B93` ; B99 coût
déchets projeté = `B95 + MAX(0, dernières levées saisies − B92) × B93` ; B100 coût marginal d'une levée = B93 ;
B101 fréquence visée = `365 / B94` jours.

### 2.5 Et si la TEOM n'avait pas été supprimée ? (B104:B110)

B104 base de la dernière année réelle de taxe foncière ; B105 taux de TEOM d'avant (saisi) ; B106 cotisation =
`ARRONDI(B104 × B105, 0)` ; B107 frais = `ARRONDI(B106 × R6, 0)` ; B108 coût théorique = `B106 + B107` ; B109 coût
réel de la redevance = dernier service déchets non vide ; B110 écart = `B109 − B108`.

**Cas limites**
- B96 prend toujours les **trois premières** années, pas les trois dernières. Pécule prend les trois dernières
  années saisies.
- La constante de la part déchets de la première année n'est pas une donnée de saisie : Pécule la recalcule à partir
  de la cotisation TEOM de la taxe foncière de cette année-là (cotisation + frais).

## 3. Impôt sur le revenu (*Impôt sur le revenu*, une ligne par année de revenus)

### 3.1 Historique (lignes 6 à 34)

| Col. | Champ | Règle |
|---|---|---|
| A | Année des revenus | |
| B | Avis établi en | saisi (année + 1) |
| C | Parts | saisi |
| D, E | Salaires bruts déclarant 1, déclarant 2 | saisis |
| F | Total brut | `D + E` |
| G | Revenu imposable | saisi |
| H | Revenu fiscal de référence | saisi |
| I | Impôt net | saisi |
| J | Taux moyen | `I / G` |
| K | Taux marginal | saisi |
| L | Solde de l'avis | saisi : > 0 à payer, < 0 remboursé |
| M | Statut | G vide → `à compléter` ; L > 0 → `à payer` ; L < 0 → `remboursé` ; sinon `soldé` |

Ligne 35 : évolution de la première à la dernière année saisie, pour D à I.

### 3.2 Revenu fiscal de référence : d'où vient l'écart (lignes 40 à 68)

B revenu imposable, C revenu fiscal (repris du § 3.1) ; D écart = `C − B` ; E, F heures supplémentaires exonérées des
deux déclarants, G prime de partage de la valeur (saisis) ; H total exonéré = `E + F + G` ; I contrôle = `OK` si
`|D − H| ≤ 1`, sinon `écart N`.

### 3.3 Du barème à l'impôt net (lignes 73 à 102)

B impôt au barème, C décote, D réduction sous condition de revenu, E reprise d'avance, F crédit frais de garde,
G crédit modernisation du recouvrement (saisis, **signés** comme sur l'avis) ; H impôt net (§ 3.1) ; I contrôle =
`OK` si `|B + C + D + E + F + G − H| ≤ 1`. Ligne 102 : totaux.

### 3.4 Prélèvement à la source et solde (lignes 107 à 135)

B impôt net dû (§ 3.1), C retenue à la source, D avance de crédits reprise (saisis) ; E solde recalculé =
`B − C + D` ; F solde de l'avis (§ 3.1) ; G contrôle = `OK` si `|E − F| ≤ 1`, sinon `écart` ; H couverture = `C / B`
(au-dessus de 100 % : trop payé, remboursement).

### 3.5 Crédit d'impôt pour frais de garde (lignes 140 à 169)

B dépenses déclarées, C montant retenu (saisis) ; D plafond atteint = `OUI` si `C < B` ; E crédit obtenu =
`− crédit frais de garde` du § 3.3 (le crédit y est négatif) ; F dépenses au-delà = `MAX(0, B − C)`. Ligne 169 : totaux.

### 3.6 Ce que rapporte l'exonération des heures supplémentaires (lignes 173 à 202)

B total exonéré (§ 3.2) ; C taux marginal (§ 3.1) ; D économie estimée = `B × C` ; E part du revenu exonérée =
`B / revenu fiscal`. Ligne 202 : totaux.

### 3.7 Ce que disent ces années (C206:C218)

Évolution du revenu imposable et de l'impôt net depuis la première année ; rapport des deux progressions ; taux
moyen de la première et de la dernière année ; impôt net cumulé ; retenue à la source cumulée ; crédits frais de
garde cumulés ; revenus exonérés cumulés ; économie estimée cumulée ; nombre d'années saisies ; nombre d'années
remboursées ; solde moyen de fin d'année.

Exemple inventé : revenu imposable 40 000, impôt net 2 400 → taux moyen 6 % ; retenue à la source 2 700 → solde
recalculé −300 (remboursé), couverture 112,5 %.

**Cas limites**
- Les contrôles tolèrent 1 € d'écart (arrondis de l'administration).
- L'année de transition vers le prélèvement à la source a un crédit de modernisation qui annule l'impôt : elle reste
  dans l'historique, son taux moyen est faussé.
