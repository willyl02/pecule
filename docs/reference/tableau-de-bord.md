# Tableau de bord

Feuille *Tableau de bord*. Année analysée en C3 (= *Paramètres* R9). Rien n'y est saisi, sauf le compte à
rapprocher (C32), son solde de départ (C33) et le solde du relevé (C37).

## 1. Indicateurs de l'année — vision budget (C6:C14)

**Ce que montre le bloc** : ce que le foyer a gagné et consommé sur l'année analysée.

**Entrées** : journal (date, type, montant, budget) ; total annuel des charges récurrentes ; feuille *Épargne*.

| Cellule | Indicateur | Règle |
|---|---|---|
| C6 | Revenus | `Σ montant [année = C3, type = Revenu, budget = Oui]` |
| C7 | Dépenses | `Σ montant [année = C3, type = Dépense, budget = Oui]` |
| C8 | Solde | `C6 − C7` |
| C9 | Taux d'épargne | `C8 / C6` ; vide si `C6 = 0` |
| C10 | Charges fixes (annuel) | total « coût annuel » des charges récurrentes (*Charges récurrentes* G45, voir [recurrent.md](recurrent.md)) |
| C11 | Part des charges fixes | `C10 / C7` ; vide si `C7 = 0` |
| C12 | Reste à vivre moyen / mois | `(C6 − C10) / 12` |
| C13 | Épargne estimée | *Épargne* C6 (voir [epargne.md](epargne.md)) |
| C14 | Versé sur l'épargne cette année | *Épargne* C18 |

Exemple inventé : revenus 30 000, dépenses 27 000 → solde 3 000, taux d'épargne 10 %. Charges fixes 9 000 →
part 33,3 %, reste à vivre (30 000 − 9 000) / 12 = 1 750 par mois.

**Cas limites** : le reste à vivre du classeur divise toujours par 12, même en cours d'année (il compare des revenus
partiels à des charges annuelles pleines).

**Rubaro (0.21.0)**
- **Taux d'épargne** : `((R − retraits) − (D − versements)) / (R − retraits)`, où versements et retraits sont les
  opérations du budget classées dans une catégorie de nature Épargne. Verser 500 € sur un livret n'est pas une dépense ; en
  retirer n'est pas un revenu. Même règle pour les douze mois et le bilan. Exemple inventé : revenus 2 000 + 100 retirés du
  livret, dépenses 1 200 + 500 versés → (2 000 − 1 200) / 2 000 = 40 %.
- **Reste à vivre moyen** : pour l'année en cours ou à venir, les revenus reçus **et ceux encore attendus** jusqu'en
  décembre (revenus récurrents) ; sans revenu récurrent, les revenus au rythme des mois écoulés. Une année finie garde
  la règle du classeur, et le contrôle avec le classeur aussi.

## 2. Les douze mois (A16:G28)

**Ce que montre le bloc** : une ligne par mois (B = numéro 1 à 12), en vision budget, et le solde du compte en
vision trésorerie.

| Col. | Règle (ligne du mois `m`) |
|---|---|
| C Revenus | `Σ montant [année = C3, mois = m, type = Revenu, budget = Oui]` |
| D Dépenses | `Σ montant [année = C3, mois = m, type = Dépense, budget = Oui]` |
| E Solde | `C − D` |
| F Taux d'épargne | `E / C` ; vide si `C = 0` |
| G Solde du compte | voir ci-dessous |
| ligne 28 | totaux de C, D, E ; F28 = `E28 / C28` |

**Solde du compte en fin de mois** (G16:G27), pour le compte `K` = C32, **sans filtre budget** :

```
G(janvier) = C33
           + Σ montant [compte = K, année < C3, Revenu] − Σ montant [compte = K, année < C3, Dépense]
           + revenus − dépenses [compte = K, année = C3, mois = 1]
G(m)       = G(m − 1) + revenus − dépenses [compte = K, année = C3, mois = m]
```

Exemple inventé : solde de départ 1 000 ; en janvier +2 450 de salaire, −2 050 de dépenses → G16 = 1 400.

**Cas limites**
- Les mois futurs répètent le dernier solde (aucun mouvement) : la courbe reste plate.
- Les colonnes C:F (budget) et G (trésorerie) ne se recoupent pas, et c'est voulu : achats carte à leur date
  d'achat d'un côté, règlements groupés de l'autre.

**Mois pas encore entièrement relevé (Rubaro 0.21.0)** : à côté du réel, `revenus_a_venir`, `depenses_a_venir` (charges
encore attendues et reste des budgets), `solde_prevu` et `taux_prevu` ([a-venir.md](a-venir.md)). La tuile montre le
taux prévu : celui du jour ne veut rien dire tant que le salaire n'est pas arrivé.

**Cellules** : C16:F27, G16:G27, C28:F28 — c'est le bloc « Douze mois » de la comparaison (C16:D27).

## 3. Rapprochement bancaire (C32:C39)

**Ce que montre le bloc** : si les lignes pointées du journal reconstituent le solde affiché par la banque. Il
porte sur **tout le journal**, pas sur l'année analysée.

| Cellule | Règle |
|---|---|
| C32 | compte à rapprocher (liste des comptes) |
| C33 | solde de départ : solde du compte avant la première ligne du journal (saisi) |
| C34 | revenus pointés : `Σ montant [compte = C32, pointé = Oui, Revenu]` |
| C35 | dépenses pointées : `Σ montant [compte = C32, pointé = Oui, Dépense]` |
| C36 | solde théorique pointé : `C33 + C34 − C35` |
| C37 | solde réel du relevé (saisi) |
| C38 | écart : `C36 − C37` — doit valoir 0 |
| C39 | lignes non pointées : `nb [compte = C32, pointé ≠ Oui, date non vide]` |

Exemple inventé : départ 1 000, pointé +5 000 / −4 600 → théorique 1 400 ; relevé 1 380 → écart 20 : une ligne
pointée est fausse ou manquante.

## 4. Projection du mois en cours (C48:G88)

**Ce que montre le bloc** : jour par jour, le solde du compte jusqu'à la fin du mois **calendaire en cours**
(date du jour, pas l'année analysée), réel jusqu'à la dernière date du journal, projeté au-delà.

**Entrées** : journal ; échéancier des charges et des revenus (voir [echeancier.md](echeancier.md)) ; solde de
fin du mois précédent.

**Ce que Rubaro calcule autrement (0.21.0)** — tout est dans [a-venir.md](a-venir.md) : la frontière est celle du relevé
**du compte suivi** ; un prélèvement en avance n'est pas compté deux fois, un prélèvement en retard reste attendu ; les
crédits sans charge et les échéances sans jour comptent ; le **reste des budgets** du mois est retranché. Le reste à vivre
du mois, lui, est donné **avant** le reste des budgets : c'est cet argent-là qu'on dépense. Si le relevé s'arrête avant le
mois en cours, les jours manquants du mois d'avant sont projetés aussi. Le contrôle avec le classeur refait le calcul à sa
manière (sans crédits, budgets ni échéances sans jour).

**Autres mois (0.15.0)** : les flèches ‹ › de la tuile changent de mois. Un mois passé suit les mêmes règles (la
frontière est après lui : tout est réel). Un mois à venir, jusqu'à douze mois après le mois en cours, part du solde
projeté en fin du mois précédent (enchaîné depuis le mois en cours) ; tout y est projeté, et une colonne de plus
retranche les **dépenses courantes prévues** : la somme des budgets de la Prévision du mois (saisie du mois, sinon
réglage de l'année ; une année pas encore réglée reprend la dernière année réglée), répartie jour par jour sur les
jours pas encore relevés (`b × n ÷ jours − b × (n − 1) ÷ jours`, arrondi vers le bas). Les tuiles « Revenus, dépenses et solde du compte » et
« Excédent ou déficit » montrent douze mois glissants : réels jusqu'au mois en cours, projetés au-delà avec ce même
calcul (revenus = revenus récurrents, dépenses = charges + budgets + débits différés, solde du compte = fin de mois
projetée).

| Cellule | Règle |
|---|---|
| C48 | 1er jour du mois en cours |
| C49 | solde au 1er du mois : janvier → C33 ; sinon le solde du compte du mois précédent (G16:G27) |
| C56 | **frontière** : `MAX(date)` de tout le journal (« Journal à jour au ») |
| A58:A88, B58:B88 | une ligne par jour du mois (B = numéro du jour, vide au-delà du dernier jour) |
| C (enregistré) | si jour ≤ C56 : `revenus − dépenses [compte = C32, date = jour]` ; sinon 0 |
| D (revenus prévus) | si jour ≤ C56 : 0 ; sinon montants des revenus récurrents **dus ce mois** dont le jour d'encaissement = ce jour ; le **dernier jour du mois** prend aussi tous les jours supérieurs (29, 30, 31 d'un mois court) |
| E (charges prévues) | même règle avec les charges récurrentes dues ce mois et cochées Projection |
| F (débits différés) | si jour ≤ C56 : 0 ; sinon `dépenses − revenus [compte ≠ C32, règlement carte = jour]` (achats carte déjà faits, prélevés ce jour-là) |
| G (solde projeté) | `C49 + Σ C + Σ D − Σ E − Σ F` cumulés depuis le 1er |
| C50 | mouvements déjà enregistrés : `Σ C` |
| C51 | revenus récurrents à venir : `Σ D` |
| C52 | charges récurrentes restant à prélever : `Σ E` |
| C53 | débits différés à venir : `Σ F` |
| C54 | solde projeté en fin de mois : `C49 + C50 + C51 − C52 − C53` |
| C55, D55 | point bas : `MIN(G)` et le premier jour où il est atteint |

Exemple inventé (mois de 30 jours, journal à jour au 10) : départ 800, enregistré du 1er au 10 : −300 ;
salaire prévu le 28 : +2 450 ; loyer prévu le 15 : −700 ; achats carte réglés le 6 du mois suivant : rien ce
mois-ci. Fin de mois : 800 − 300 + 2 450 − 700 = 2 250 ; point bas −200 le 15 (500 après le 10, moins le
loyer).

**Cas limites**
- La frontière est la dernière date du journal, **pas** la date du jour : des jours déjà passés mais pas encore
  importés restent projetés (sinon un prélèvement passé non importé disparaîtrait des deux côtés).
- C49 en janvier prend le solde de départ C33 : juste seulement si le journal commence cette année-là. Rubaro
  prend le solde réel de fin décembre.
- G16:G27 suit l'année analysée, la projection suit le mois réel : si l'année analysée n'est pas l'année en cours,
  C49 lit le mauvais solde. Rubaro calcule le solde au 1er du mois réel directement.
- Les débits différés ne regardent que les achats dont le compte **n'est pas** le compte rapproché.

**Il y a un an et découvert à venir (Rubaro)**
- La projection porte le solde réel, jour par jour, du même mois un an plus tôt (jusqu'à la dernière date du
  journal), et rien si le journal ne remonte pas jusque-là. Les tuiles qui glissent portent, pour chaque mois, le
  solde du compte en fin du même mois un an plus tôt et son excédent ou déficit (vision budget).
- Découvert à venir : du mois en cours à douze mois devant, chaînés comme la projection, le premier mois où un
  jour **projeté** (après la frontière) passe sous zéro ; on donne ce premier jour, le point bas du mois et si le
  découvert autorisé est dépassé. Les jours déjà au journal ne déclenchent rien.

## 5. Ce que le tableau de bord ne calcule pas

Les liens « ► » de la colonne I sont un menu vers les autres feuilles : ils deviennent le menu de Rubaro
(`pecule/web/navigation.py`).
