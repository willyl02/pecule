# Classement des opérations

## 1. Le référentiel

| Liste | Où (feuille *Paramètres*) | Contenu |
|---|---|---|
| Catégories | A5:A200 (nom), B (type `Revenu` / `Dépense`) | l'ordre des lignes est l'ordre d'affichage partout |
| Sous-catégories | D5:D400 (catégorie parente), E5:E400 (nom) | C compte les sous-catégories de chaque catégorie |
| Nature 50/30/20 | AH5:AH29 (recopie de A), AI (nature) | `Besoin`, `Envie`, `Épargne`, `Non classé` |
| Règles de classement | M5:M400 (mot-clé), N (catégorie), O (sous-catégorie) | voir § 2 |
| Correspondances bancaires | U5:U200 (catégorie banque), V (sous-catégorie banque, peut être vide), W (notre catégorie), X (notre sous-catégorie) | voir § 2 |

Deux valeurs ont un sens particulier : **`À classer`** (catégorie et sous-catégorie d'une ligne qu'aucune règle
n'a reconnue) et **`Paiements non ventilés`** (PayPal, espèces, chèques : un canal de paiement, pas une
destination).

## 2. Classer une ligne (`ClasserLigne`)

**Ce que fait la règle** : donner une catégorie et une sous-catégorie à une ligne importée.

**Entrées** : le libellé (champ 2 du relevé), la catégorie et la sous-catégorie fournies par la banque (champs 7
et 8 ; vides pour PayPal).

**Règle, dans cet ordre — la première qui répond gagne :**

1. **Règles par mot-clé.** Libellé mis en majuscules ; on parcourt les règles **du mot-clé le plus long au plus
   court**, et à longueur égale par ordre alphabétique ; la première dont le mot-clé (majuscules, sans espaces
   autour) est **contenu** dans le libellé donne catégorie et sous-catégorie.
2. **Correspondance exacte** : la ligne de correspondance dont la catégorie banque **et** la sous-catégorie
   banque égalent celles de la ligne (comparaison en majuscules, espaces autour retirés).
3. **Correspondance par catégorie seule** : la ligne de correspondance dont la catégorie banque égale celle de la
   ligne et dont la sous-catégorie banque est **vide**.
4. Sinon : `À classer` / `À classer`.

Exemple inventé : règles `MARCHE EXEMPLE` → Alimentation (courses) / Supermarché et `MARCHE EXEMPLE ESSENCE` →
Transport / Carburant. Le libellé `MARCHE EXEMPLE ESSENCE 0412` prend Transport / Carburant : le mot-clé le plus
long passe en premier. Un libellé `PHARMACIE CENTRALE` sans règle, que la banque classe « Santé / Pharmacie »,
prend la correspondance exacte si elle existe, sinon celle de « Santé » seule.

**Cas limites**
- La recherche est une **inclusion de sous-chaîne** : la règle `GAZ` reconnaît aussi `GAZETTE`. C'est pourquoi le
  plus long passe d'abord ; à Pécule de garder ce comportement, pas de le « corriger ».
- Le classeur ne garantissait l'ordre que si l'on relançait `TrierReglesParPrecision` après chaque ajout. Pécule
  applique toujours l'ordre « plus long d'abord » : plus rien à trier.
- La comparaison passe en majuscules mais garde les accents (`É` ≠ `E`). Les libellés bancaires n'ont
  pratiquement jamais d'accents.
- Une catégorie produite par une règle peut ne pas exister dans le référentiel (règle restée après un renommage) :
  elle est écrite telle quelle. Pécule garde ces valeurs « hors liste » et les signale.

## 3. Ligne « non classée »

`NonClassee(cat, sc)` : catégorie vide, ou `À classer`, ou (`Divers` **et** `Non catégorisé`) — comparaison
après normalisation (majuscules, accents retirés, ponctuation remplacée par des espaces).

## 4. Rejouer les règles sur le journal (`AppliquerReglesAuJournal`)

- **Mode 1** (par défaut) : seulement les lignes non classées.
- **Mode 2** : toutes les lignes — **écrase les classements faits à la main** (le classeur demande confirmation).
- Pour chaque ligne examinée : la première règle (même ordre qu'au § 2) dont le mot-clé est contenu dans le
  libellé s'applique, si elle change quelque chose. **Seules les règles par mot-clé** sont rejouées, pas les
  correspondances bancaires (la catégorie banque n'est pas conservée au journal). Une ligne sans règle ne bouge
  pas.

Pécule remplace le mode 2 par un drapeau « classée à la main » sur chaque opération : rejouer les règles ne touche
jamais une ligne classée à la main.

## 5. Reclassement en masse (`AppliquerReclassement`)

Console en *Paramètres* R13:R19 : mode (R13), texte recherché (R14), nouvelle catégorie (R15), nouvelle
sous-catégorie (R16), nouveau nom (R17), et un aperçu calculé :

- R18, lignes concernées : mode 1 → `nb [libellé contient le texte]` ; mode 2 → `nb [catégorie = texte]` ; mode 3
  → `nb [sous-catégorie = texte]`.
- R19, montant concerné : la même chose en `Σ montant`.

| Mode | Effet |
|---|---|
| 1 · Reclasser un libellé | Toute ligne du journal dont le libellé **contient** le texte (sans casse) prend la nouvelle catégorie et sous-catégorie ; idem pour toute charge récurrente dont le **nom** contient le texte. Puis, sur accord, crée ou met à jour la règle `MOT-CLÉ (majuscules) → catégorie / sous-catégorie`. |
| 2 · Renommer une catégorie | Remplace le nom **exact** partout : liste des catégories, parent des sous-catégories, règles, correspondances (colonne W), journal (C), charges (B). |
| 3 · Renommer une sous-catégorie | Idem pour la sous-catégorie : liste (E), règles (O), correspondances (X), journal (D), charges (C). |

**Cas limites**
- Le renommage ne touche pas une cellule qui contient une formule.
- Le renommage ne met pas à jour les revenus récurrents, la nature 50/30/20 (AH:AI se recopie seule), ni les
  postes de la prévision annuelle écrits en dur dans les formules. Pécule stocke les noms dans des tables liées :
  un renommage les met tous à jour.
- Mode 1 avec une règle existante sur le même mot-clé (même texte, sans casse) : la règle est mise à jour, pas
  dupliquée.

## 6. Partager une opération (Pécule, 0.22.0)

Une opération peut être répartie entre plusieurs catégories (deux parts au moins, dont la somme fait son montant). La
première part **garde la ligne** du relevé (son id, sa référence, son import) avec un montant réduit ; `montant_releve` y
garde le montant d'origine et `partage`, sur toutes les parts, désigne cette ligne.

- Les sommes par catégorie lisent `operations` : chaque part compte dans la sienne.
- Tout ce qui compare le journal à la banque ou à une échéance (doublons d'import, PayPal, rattachement des charges,
  crédits, retards) lit la vue `releve` : une ligne par opération, à son montant d'origine.
- Une part est « classée à la main » : ni les règles rejouées ni le reclassement par libellé n'y touchent.
- Pointer une part les pointe toutes. Le montant d'une part ne se change, et une part ne se supprime, qu'en refaisant ou en
  annulant le partage. Une opération hors budget ne se partage pas.

## 7. « À classer », une opération à la fois (Pécule, 0.35.0)

`pecule/a_classer.py`. Trois propositions au plus, dans l'ordre : ce qui a déjà été choisi pour le même commerce (les mots du
libellé, sans dates ni références), pour un libellé qui commence pareil, pour le même montant, puis les classements les plus
courants. « Retenir » crée la règle et classe les autres opérations du même commerce.
