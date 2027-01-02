# L'import des relevés

Macro d'origine : `ImporterCompteEtCartes` (compte et cartes, plusieurs fichiers à la fois) et `ImporterPayPal`.
Les formats sont décrits dans [formats.md](formats.md), le classement dans [classement.md](classement.md).

## 1. Déroulé d'un lot (compte et cartes)

1. Choisir un ou plusieurs fichiers.
2. **Sauvegarde** : une copie complète du classeur, horodatée `…_AAAA-MM-JJ_HHhMMmSSs`, dans le dossier de
   *Paramètres* R10 (vide : à côté du classeur), puis purge des plus anciennes au-delà de R11 copies (20 par
   défaut). Si la copie échoue, le classeur **importe quand même** et l'écrit en fin de rapport. Rubaro, lui,
   **refuse l'import** sans sauvegarde réussie.
3. Lire les règles de classement et les correspondances.
4. **Vérifier tous les noms** et la **couverture** de chaque fichier (§ 2) avant d'écrire quoi que ce soit : un
   nom illisible annule le lot ; un trou ou un recouvrement demande confirmation, un refus annule le lot.
5. Pour chaque fichier, dans l'ordre de sélection : recalculer la couverture (le fichier précédent du même lot a
   pu l'avancer), importer les lignes (§ 3 et 4), inscrire l'import au journal des imports (§ 6).
6. **Neutraliser les règlements de carte** sur tout le journal (§ 5).
7. Retirer tout filtre du journal et le retrier.
8. Rapport : lignes ajoutées par fichier et montant, lignes déjà présentes (dont « par référence »), règlements
   neutralisés, écarts entre un règlement et ses achats, sauvegarde.

## 2. Couverture

**Ce que mesure le contrôle** : si le fichier prolonge exactement ce qui est déjà chargé pour la même source.

**Entrées** : la source du fichier (`Compte <numéro>`, `Carte <NNNN>` ou `PayPal`) et sa date de début `d1` ; le
journal des imports (`tblImports`).

**Règle** : `finPrec` = la plus grande « Période fin » des imports dont la source **contient** celle du fichier
(sans casse). Puis :

| Statut | Condition | Effet |
|---|---|---|
| `PREMIER` | aucun import de cette source | rien à demander |
| `CONTIGU` | `d1 = finPrec + 1 jour` | rien à demander |
| `JOINTIF` | `d1 = finPrec` | le jour commun est vérifié ligne à ligne |
| `RECOUVREMENT` | `d1 < finPrec` | confirmation ; « N jour(s) de recouvrement » avec `N = finPrec − d1 + 1` |
| `TROU` | `d1 > finPrec + 1` | confirmation ; « N jour(s) ne seront jamais chargés » avec `N = d1 − finPrec − 1` |

Pour `PREMIER` et `TROU`, la fenêtre de recouvrement est vide : `finPrec` est ramené à `d1 − 1`.

Exemple inventé : un import « Compte 00000000001 » couvre jusqu'au 31/03/2026. Un fichier qui commence le
01/04 est `CONTIGU`, le 31/03 `JOINTIF`, le 15/03 `RECOUVREMENT` (17 jours), le 05/04 `TROU` (4 jours).

**Cas limites**
- La recherche de source par inclusion fait qu'une source « Carte 11 » trouverait aussi les imports de
  « Carte 1111 ». Rubaro compare la source exacte.

## 3. Lignes déjà présentes (doublons)

Deux mécanismes, dans cet ordre, pour chaque ligne lue (date `d`, libellé `L`, net signé `n`, référence `r`) :

1. **Référence bancaire.** Si `r` (majuscules, espaces retirés) n'est pas vide et figure déjà parmi les
   références de **toutes** les lignes du journal sur le **même compte**, à n'importe quelle date — ou parmi
   celles écrites plus tôt dans ce même import — la ligne est un doublon (« par référence »).
2. **Décompte**, seulement si `d ≤ finPrec`. Clé : `AAAAMMJJ|MAJUSCULES(L sans espaces autour)|n` avec `n` signé à
   deux décimales (`-4.20`). Le journal fournit, pour le même compte et les dates de `d1` à `finPrec`, le
   **nombre** de lignes de chaque clé (montant négatif pour une dépense). Chaque ligne lue dont la clé a encore
   un compte positif est un doublon et **consomme** une unité.

Le décompte, plutôt qu'une simple présence, laisse passer une répétition légitime : quatre cafés identiques le
même jour au journal, cinq dans le fichier → un seul est ajouté.

Exemple inventé : fichier `JOINTIF` au 31/03. Au journal, le 31/03 : deux fois `CAFE EXEMPLE` à −1,10, sans
référence. Le fichier en contient trois le 31/03 : deux sont reconnus, un est ajouté. La ligne du 01/04 n'est pas
comparée (au-delà de `finPrec`).

**Cas limites**
- Le **même fichier deux fois dans le même lot** : le second voit la couverture du premier (`RECOUVREMENT` total)
  et toutes ses lignes sont reconnues — par référence quand il y en a, par décompte sinon.
- Une ligne sans référence datée après `finPrec` n'est jamais comparée : un fichier `TROU` ou `PREMIER` qui
  chevauche en réalité des lignes saisies à la main créera des doublons.
- Les lignes sans référence et hors fenêtre ne sont pas comparées entre elles à l'intérieur d'un fichier.

## 4. Écriture d'une ligne

| Colonne | Valeur |
|---|---|
| A Date | date du champ 1 |
| B Type | `Dépense` si net < 0, sinon `Revenu` |
| C, D | classement (voir [classement.md](classement.md)) à partir du libellé et des champs 7 et 8 |
| E Libellé | champ 2, espaces autour retirés |
| F Montant | valeur absolue du net |
| G Compte | `Compte courant`, ou le compte de la carte |
| H Pointé, I Récurrent | `Non` |
| M Budget | `Oui` |
| O Référence | champ 4, espaces autour retirés |
| J Commentaire | carte : `Achat carte NNNN - <catégorie banque> / <sous-catégorie banque>` |
| N Règlement carte | carte : date de valeur (champ 12) si lisible ; compte : la date elle-même si le libellé contient `DEBIT DIFFERE` |

## 5. Neutralisation des règlements de carte

**Ce que fait l'étape** : une carte à débit différé est réglée en une ligne groupée sur le compte (`DEBIT DIFFERE
… NNNN`). Ses achats sont déjà au journal un par un, à leur date d'achat ; la ligne groupée doit sortir du budget,
sinon tout serait compté deux fois.

**Entrées** : **tout le journal** (pas seulement les lignes importées : la ligne groupée arrive souvent avec le
relevé du compte, importé après celui de la carte).

**Règle**, pour chaque ligne datée dont le libellé contient `DEBIT DIFFERE` :
- carte = les **4 derniers caractères** du libellé ;
- `Budget` passe à `Non` (comptée comme « neutralisée » si elle ne l'était pas) ;
- `Règlement carte` = sa date, si vide ;
- contrôle : `somme = Σ montant des achats` dont le compte **commence par** `Carte <carte>` (sans casse) et dont
  la date de règlement est à **±2 jours** de la date de la ligne groupée, les dépenses en plus et les revenus
  (remboursements) en moins. Si `|somme − montant de la ligne| > 0,02`, l'écart est signalé (six au plus dans le
  rapport).

Exemple inventé : `DEBIT DIFFERE CARTE 1111` de 312,40 € le 06/03. Achats de « Carte 1111 » réglés le 06/03 :
250,00 + 70,00 − 7,60 (un remboursement) = 312,40 : aucun écart.

**Cas limites**
- La neutralisation est **sans condition** : même sans détail de carte importé, la ligne groupée sort du budget
  (le rapport montre alors un écart égal à tout son montant).
- Convention du classeur : un règlement dont les achats sont antérieurs à l'année analysée passe aussi à
  `Budget = Non` (le premier mois d'une reprise règle des achats de l'année précédente).

## 6. Journal des imports (`tblImports`)

Une ligne par fichier : date d'import, source, période début et fin (celles du **nom** du fichier), lignes
ajoutées, montant total (somme des valeurs absolues des lignes ajoutées), nom du fichier, remarque (`N ligne(s)
déjà présentes ignorées, dont M par référence`).

## 7. Relevé PayPal (`ImporterPayPal`)

1. Lire le fichier (UTF-8), garder les lignes de 14 champs ou plus avec une date ; période = plus petite et plus
   grande date lues. Couverture calculée pour la source `PayPal`.
2. Sauvegarde, référentiel.
3. **Marchand** : pour chaque couple `date|heure`, le premier nom non vide rencontré. Une ligne sans nom reprend
   celui de son couple (PayPal écrit le marchand sur une ligne et l'alimentation bancaire sur une autre, à la même
   seconde).
4. **Doublon** : clé `MAJUSCULES(numéro)|type|état|heure`, comparée au relevé PayPal déjà en place et aux lignes
   déjà lues dans ce fichier.
5. **Nature** (d'après le type PayPal, sans casse) :

   | Le type… | Nature |
   |---|---|
   | commence par « Virement bancaire » | `Prélèvement bancaire` |
   | contient « utorisation » | `Autorisation` |
   | contient « Remboursement » | `Remboursement` |
   | commence par « Paiement » | `Achat` |
   | commence par « Retrait » | `Retrait` |
   | commence par « Dépôt » | `Dépôt` |
   | sinon | `Autre` |

6. **Classement** du marchand par les **seules règles par mot-clé** (pas de catégorie banque) ; la catégorie n'est
   écrite que pour les natures `Achat` et `Prélèvement bancaire`.
7. Journal des imports : source `PayPal`, montant total = somme des valeurs absolues des **achats**, remarque
   `x achat(s), y prélèvement(s) bancaire(s)`.

Le rapprochement avec le journal bancaire est décrit dans [cartes-paypal.md](cartes-paypal.md).

## 8. Le résumé et le rappel (Rubaro, 0.22.0)

**Résumé du dernier import** (`pecule/resume_import.py`) : tous les fichiers importés ensemble. Il se recalcule sur le
journal d'aujourd'hui : une ligne classée depuis n'est plus « à classer ». Un prélèvement « a bougé » au-delà de 1 € et de
2 % par rapport au dernier d'avant cet import. Les opérations d'un import repris du classeur ne lui sont pas liées : ce
sont alors celles de son compte, sur ses dates.

**Rappel** (`pecule/rappel_import.py`) : un relevé (compte suivi, chaque carte) est en retard au-delà du seuil (10 jours
par défaut ; 5, 10, 15, 30 ou jamais). Un compte sans rien depuis 60 jours, quand d'autres sont à jour, est tenu pour
fermé. « Plus tard » : trois jours, pour la personne qui l'a demandé.

## 9. Le compte d'un fichier d'une autre banque (Rubaro, 0.35.0)

Les fichiers décrits dans [formats.md § 5](formats.md) ne disent pas toujours leur compte. Il est alors choisi dans l'aperçu
(POST `/api/imports/{id}/choix`), et l'import attend cette réponse. La couverture (§ 2) se lit sur ce compte, avec un statut de
plus : `ECART`, des jours sans opération dans un fichier qui ne dit pas sa période. C'est un avis, pas une demande de confirmation.
