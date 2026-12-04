# Compteurs : eau et électricité

Deux feuilles construites par macro (`PreparerFeuilleEau`, `PreparerFeuilleElec`) qui relisent les saisies, les
réécrivent et posent les formules. Une ligne par **facture**, réelle ou projetée ; les factures projetées
prolongent les réelles. (Les macros contiennent aussi l'historique des factures : ce sont des données, elles ne
sont pas reprises ici.)

Statut d'une facture : `réel` si au moins un montant de détail est saisi, sinon `projection` (si un total existe).
Les synthèses supposent les factures réelles **en premier**, sans trou : « la n-ième réelle » = la n-ième ligne.

## 1. Eau (*Eau*) — deux factures par an

### 1.1 Chaque facture (lignes 14 à 42)

| Col. | Champ | Règle |
|---|---|---|
| A | Date de facture | saisie ; à partir de la ligne 24 : facture **deux lignes plus haut** + 12 mois |
| B, C | Période du, au | B = C de la ligne précédente ; C saisie (projection : C deux lignes plus haut + 12 mois) |
| D | Jours | `C − B` |
| E, F | Index début, fin | E = F de la ligne précédente (la chaîne du compteur n'a pas de trou) ; F saisi |
| G | m³ | réel : `F − E` ; projection : `ARRONDI(G deux lignes plus haut × (1 + dérive volume), 0)` |
| H | m³ / jour | `G / D` |
| I, J, K, L | Eau, Assainissement, Organismes publics, Régularisation | saisis |
| M | Total calculé | réel : `ARRONDI(I + J + K + L, 2)` ; projection : `ARRONDI((M − L) deux lignes plus haut × (1 + dérive prix), 2)` |
| N | Total sur la facture | saisi |
| O | Écart | `ARRONDI(M − N, 2)` — doit valoir 0 sur une facture réelle |
| P | € / m³ | `M / G` |
| Q | Mensualité | saisie |
| R | Statut | `réel` / `projection` |

Ligne 43 (factures réelles) : `Σ G`, `Σ M`, `Σ O`, `€/m³ = Σ M / Σ G`.

Une facture projetée reprend **le même semestre de l'année précédente** (deux lignes plus haut) : l'été et
l'hiver ne se ressemblent pas.

### 1.2 En ce moment (A6:I6) et hypothèses (A10:D10)

| Cellule | Règle (n = nombre de factures réelles) |
|---|---|
| A6 | n |
| B6 Volume 12 mois | `G(n − 1) + G(n)` ; vide si n < 2 |
| C6 Coût 12 mois | `M(n − 1) + M(n)` |
| D6 Prix moyen | `C6 / B6` |
| E6 Coût / mois | `C6 / 12` |
| F6 Mensualité en cours | `Q(n)` |
| G6 Payé cette année | `Σ montant [sous-catégorie = Eau, année = année de la date du jour]` |
| H6, I6 Dernier relevé, index | `C(n)`, `F(n)` |
| A10, B10 | dérive du prix / an, dérive du volume / an (saisies) |
| C10 Consommation de référence | `ARRONDI((G(n − 3) + … + G(n)) / 2, 0)` (deux ans ramenés à un) ; vide si n < 4 |
| D10 Prix moyen de référence | `ARRONDI(Σ M / Σ G sur les mêmes 4 factures, 2)` |

### 1.3 Par année (lignes 49 à 65)

Pour chaque année A : volume `Σ G` et facturé `Σ M` des factures datées dans l'année ; `€/m³ = C / B` ; coût / mois
`C / 12` ; évolution `C / C de l'année précédente − 1` ; prélevé = `Σ montant [sous-catégorie = Eau, année = A]`
(vide si 0) ; écart = facturé − prélevé, seulement pour une année réelle ; statut = `projection` si au moins une
facture de l'année est projetée, sinon `réel`. Lignes 64 et 65 : totaux des années réelles et des années projetées.

Exemple inventé : index 1 200 → 1 260 du 01/03 au 31/08 → 60 m³ sur 183 jours ; eau 120 + assainissement 90 +
organismes 25 = 235 € → 3,92 €/m³.

**Cas limites**
- La projection du coût n'applique que la dérive du prix (pas celle du volume) et retire la régularisation de la
  facture de référence.
- Une facture exceptionnelle (fuite) reste telle quelle dans le tableau ; elle entre dans la projection de l'année
  suivante. Pécule permet de l'exclure des références.
- Le « prélevé » ne vaut que pour les années couvertes par le journal.

## 2. Électricité (*Électricité*) — une facture de solde par an

### 2.1 Chaque facture (lignes 14 à 31)

| Col. | Champ | Règle |
|---|---|---|
| A | Date de facture | saisie ; projection : ligne précédente + 12 mois |
| B, C | Période du, au | B = C de la ligne précédente + 1 jour ; C saisie (projection : + 12 mois) |
| D | Jours | `C − B + 1` |
| E, F | Index début, fin (cadran principal) | E = F précédent |
| G, H | Index début, fin du second cadran (heures pleines) | G = H précédent ; vides avant son apparition |
| I | kWh | réel : `(F − E) + (H − G)` (un cadran vide compte 0) ; projection : `ARRONDI(I précédent × (1 + dérive volume), 0)` |
| J | kWh / jour | `I / D` |
| K à O | Abonnement, Consommation, Services, Taxes, TVA | saisis |
| P | Total calculé | réel : `ARRONDI(K + … + O, 2)` ; projection : `ARRONDI(P précédent × (1 + dérive prix) × (1 + dérive volume), 2)` |
| Q | Total sur la facture | saisi |
| R | Écart | `ARRONDI(P − Q, 2)` |
| S | € / kWh | `P / I` |
| T | Mensualités réglées | saisi |
| U | Solde | `ARRONDI(Q − T, 2)` : positif = à payer, négatif = remboursé |
| V | Statut | `réel` / `projection` |

Ligne 32 (réelles) : `Σ I`, `Σ Q`, `Σ R`, `€/kWh = Σ Q / Σ I`, `Σ T`.

### 2.2 En ce moment et hypothèses

| Cellule | Règle |
|---|---|
| A6 | n factures réelles |
| B6, C6 | kWh et total **sur la facture** (Q) de la dernière réelle |
| D6, E6 | `C6 / B6`, `C6 / 12` |
| F6 | mensualité en cours = C10 (saisie) |
| G6 | `Σ montant [sous-catégorie = Électricité, année = année de la date du jour]` |
| H6, I6 | fin de période et index fin de la dernière réelle |
| A10, B10, C10 | dérive du prix, dérive du volume, mensualité en cours (saisies) |
| D10 | consommation de référence : `ARRONDI(moyenne de I sur les 3 dernières réelles, 0)` ; vide si n < 3 |
| E10 | prix de référence : `Σ Q / Σ I` sur les mêmes 3 factures |

Exemple inventé : index 10 000 → 13 500 et second cadran 0 → 600 → 4 100 kWh ; facture de 1 025 € → 0,25 €/kWh ;
mensualités 12 × 80 = 960 → solde 65 € à payer.

**Cas limites**
- Les jours se comptent bornes incluses pour l'électricité (`C − B + 1`), bornes exclues pour l'eau (`C − B`).
- Une facture qui ne s'additionne pas au centime (arrondi du fournisseur) garde un écart non nul : il est expliqué,
  pas corrigé.
- Une facture intermédiaire hors du rythme annuel n'est pas dans le tableau.
