# Surveillance (page « À vérifier »)

Feuille *Surveillance*, remplie par la macro `AnalyserSurveillance` : une photo prise au moment du lancement
(C3 = « le JJ/MM/AAAA à HH:MM »). Quatre blocs ; le classeur garde 22 lignes par bloc (30 pour le bloc 3).
« Aujourd'hui » = la date du lancement.

## 0. Rattacher les prélèvements à une charge

Pour chaque charge récurrente (nom non vide) :
- **clé** = son libellé bancaire (colonne N), à défaut les 12 premiers caractères de son nom ; en majuscules ;
- ses **prélèvements** = les **dépenses** du journal (toutes dates) dont le libellé, en majuscules, **contient** la
  clé.

Quand plusieurs charges partagent la même clé (deux prêts chez le même organisme, deux forfaits chez le même
opérateur) :
1. une ligne revient à la charge dont le montant déclaré est **le plus proche en relatif**
   (`|montant − montant déclaré| / montant déclaré`) ;
2. si plusieurs charges sont exactement à égalité (même montant), on les départage par **rang dans le mois** : le
   1er prélèvement du mois revient à la 1re de ces charges (ordre de la table), le 2e à la 2e, etc. (modulo leur
   nombre) ;
3. une charge sans montant déclaré (0) garde toutes les lignes de sa clé.

Pour chaque charge : la liste de ses montants, la date et le montant du **dernier** prélèvement, et s'il y en a
un **dans le mois en cours**.

## 1. Charges attendues et non encore prélevées (A7:F29)

**Règle** : une charge est listée si sa Projection n'est pas `Non`, qu'elle a un jour de prélèvement, que ce jour
est **passé ou aujourd'hui**, qu'elle est **due ce mois** et qu'aucun prélèvement n'est trouvé ce mois-ci.

Colonnes : nom, catégorie, montant déclaré, jour, date du dernier prélèvement, et le motif :
- `Libellé bancaire à renseigner` : aucun prélèvement jamais trouvé et pas de libellé bancaire ;
- `Jamais trouvé au journal` : aucun prélèvement jamais trouvé ;
- `Rien trouvé ce mois-ci` : sinon.

« Due ce mois » suit la règle de [echeancier.md](echeancier.md) — mais la macro calcule le pas comme `12 / occ`
(s'il est entier, sinon 1) **sans** l'exception `Mensuel`, et prend le 1er mois de la seule périodicité. Pécule
utilise la règle de l'échéancier.

**Pécule (0.21.0)** : « passé » se mesure au relevé du compte où la charge passe d'habitude, pas à la dernière date du journal
tout entier ; un prélèvement tombé jusqu'à 10 jours en avance ou en retard, même dans le mois voisin, vaut pour
l'échéance. Le rattachement sert aussi à dire ce qui reste à venir ([a-venir.md](a-venir.md)).

## 2. Écarts de montant (A33:F55)

**Règle**, pour une charge avec au moins **3** prélèvements et un montant déclaré > 0 :
- trier ses montants ; former des **paliers** : un nouveau palier s'ouvre dès qu'un montant s'écarte de plus de
  10 % du **premier montant du palier en cours** ;
- 2 paliers ou plus → listée, motif `Plusieurs montants : a / b / c` (premier montant de chaque palier) ;
- sinon, si le dernier prélèvement s'écarte de plus de 10 % du montant déclaré → `Montant en hausse` ou
  `Montant en baisse`.

Colonnes : nom, montant déclaré, dernier montant, écart relatif `(dernier − déclaré) / déclaré`, date du dernier,
motif.

Exemple inventé : déclaré 30 € ; prélèvements 30, 30, 30, 34,50 → 34,50 s'écarte de 15 % du palier ouvert à 30 :
deux paliers `30,00 / 34,50` → `Plusieurs montants`. Avec 30, 30, 31 : un seul palier, dernier à +3 % → rien.

## 3. Libellés jamais vus (A59:E89)

**Règle** : clé d'un libellé = ses **14 premiers caractères** en majuscules (espaces autour retirés). Une clé est
« ancienne » si elle apparaît sur une ligne datée de **plus de 60 jours** avant aujourd'hui. Listée : la première
ligne (dans l'ordre du journal) de chaque clé non ancienne datée des 60 derniers jours.

Colonnes : date, libellé, montant, compte, catégorie.

## 4. Paiements non ventilés, par montant cumulé (A93:E115)

**Règle** : dépenses de catégorie `Paiements non ventilés`, regroupées par les **30 premiers caractères** du
libellé (majuscules) ; triées par montant cumulé décroissant.

Colonnes : libellé (clé), nombre de lignes du journal dont le libellé **commence par** la clé et de catégorie
`Paiements non ventilés`, montant, part du total, part cumulée.

**Cas limites**
- Le bloc 4 couvre tout le journal, pas l'année analysée.
- Les quatre blocs ne se mettent à jour qu'au lancement de la macro. Pécule les recalcule à l'ouverture de la page.
