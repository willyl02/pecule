# Pécule — lot 7 « À ma façon » : conception

Date : 11 décembre 2026. Fait suite au lot 6 (« Voir clair », livré en 0.6.0).

## 1. Pourquoi

Les deux personnes du foyer ont leurs vues préférées, éparpillées dans plusieurs pages : le rythme de l'année et les
12 postes les plus lourds (Graphiques), le calendrier du mois (Charges), l'analyse de Claude (Bilan), le schéma des
flux (Budget). Elles veulent **les voir tout de suite en ouvrant le Tableau de bord**, **sans qu'elles quittent leur
page d'origine**, comme le permet « Modifier la vue » dans Foulée. Et elles veulent **choisir les couleurs** de Pécule,
pour aller au bout de la personnalisation.

## 2. Ce que le lot livre

1. **« Modifier la vue » sur le Tableau de bord** : composer son Tableau de bord à partir d'un catalogue de cartes,
   celles du Tableau de bord d'aujourd'hui et des copies de cartes d'autres pages ; ajouter, retirer, monter,
   descendre ; revenir à la vue d'origine. Une composition par personne.
2. **Les palettes de couleurs** dans Réglages → Affichage : une palette parmi cinq, vérifiées, et une couleur
   d'accentuation parmi une courte liste, vérifiée elle aussi. Un réglage par personne.
3. Version **0.7.0** : Aide, README, CHANGELOG.

## 3. Non-objectifs, anti-objectifs

Non-objectifs :
- Le choix libre de n'importe quelle couleur (approche écartée, § 5).
- Redimensionner une carte, la glisser-déposer : on monte et on descend par des boutons, qui marchent aussi au doigt
  sur le téléphone.
- Une vue commune au foyer, ou copier la vue de l'autre personne.
- Toucher au connecteur Claude (toujours 24 outils), à la reprise, à la comparaison.
- La lecture des PDF : c'est le lot 8.

Anti-objectifs (ce qui ferait échouer le lot même si tout marche) :
- Une carte qui **quitte** sa page d'origine, ou qui y change d'aspect.
- Une copie qui **diverge** de l'original (autres chiffres, autre graphique) : c'est le même code qui dessine les deux.
- Une palette qui rend un texte ou un graphique illisible, en clair ou en sombre, ou qui confond deux séries pour un
  daltonien.
- Un Tableau de bord vide ou cassé après une mise à jour qui retire ou renomme une carte.

## 4. Contraintes

Celles du design général, inchangées : interface en français, tutoiement, pages lisibles à 375 px, aucune ressource
chargée depuis internet, règles dataviz (un seul axe des valeurs, teintes dans l'ordre fixe, légende HTML dès deux
séries, clair et sombre, un état jamais signalé par la couleur seule), deux personnes aux mêmes droits (réglages
possibles depuis le téléphone), **aucune donnée personnelle dans le dépôt** (jeux d'essai inventés).

## 5. Approches considérées

**Composer le Tableau de bord** :
- **A. Un catalogue de cartes (retenue)** : chaque carte concernée devient un morceau réutilisable, qui sait charger
  ses données et se dessiner dans l'élément qu'on lui donne. La page d'origine l'utilise comme aujourd'hui ; le
  Tableau de bord en affiche une copie. La composition (liste ordonnée de cartes) est une préférence de la personne.
- B. Des cases « afficher sur le Tableau de bord » dans chaque page, ordre fixe : plus simple, mais l'ordre n'est pas
  choisi. Écartée par le foyer.
- Écartée d'emblée : recopier des pages entières dans le Tableau de bord (lourd, fragile).

**Les couleurs** :
- **A. Des palettes toutes faites (retenue)** : cinq palettes et six couleurs d'accentuation, chaque combinaison
  vérifiée par un test automatique, en clair et en sombre.
- Écartée : le choix libre d'une couleur, qui peut rendre l'interface illisible.

## 6. La conception

### 6.1 Le catalogue de cartes

Chaque carte a un **identifiant stable**, un titre, sa page d'origine, sa largeur (pleine ou demi-largeur sur PC ;
toujours pleine sur téléphone) et une fonction qui la dessine dans un élément donné. La même fonction sert à la page
d'origine et au Tableau de bord.

Le catalogue du lot 7 :

| Origine | Cartes |
|---|---|
| Tableau de bord (vue d'origine) | Reste à vivre ce mois-ci, Indicateurs de l'année (tuiles), Les douze mois, Rapprochement bancaire, Revenus, dépenses et solde du compte, Excédent ou déficit, Dépenses et socle de charges fixes, Projection du mois |
| Graphiques | Le rythme de l'année, Les 12 postes les plus lourds, Des revenus au solde, Fixe et variable |
| Budget | Schéma des flux |
| Charges | Le calendrier du mois, Les douze plus lourdes |
| Tendances | Règle 50/30/20, Moyenne mobile sur trois mois |
| Bilan | L'analyse de Claude, Ce qui a bougé |
| Épargne | Patrimoine |
| Prévision | Solde cumulé et marge de manœuvre |

Une copie suit l'**année choisie** en haut de page, comme l'original. Les cartes « du mois » gardent leur logique :
le calendrier ouvre le mois en cours et ses flèches changent de mois **dans la carte** (sans changer l'adresse de la
page) ; l'analyse de Claude et « Ce qui a bougé » portent sur le dernier mois complet (celui que le Bilan ouvre par
défaut). Chaque copie a un lien discret « Ouvrir dans {page} » vers sa page d'origine.

### 6.2 La composition

- Préférence par personne `tableau_de_bord` : la liste ordonnée des identifiants. **Absente : la vue d'origine**,
  exactement le Tableau de bord d'aujourd'hui (les huit cartes de la première ligne du tableau, dans cet ordre).
- Le serveur refuse une liste avec un identifiant inconnu, un doublon ou plus de 30 cartes. À la lecture, un
  identifiant qui n'existe plus (carte retirée par une mise à jour) est **ignoré en silence** ; une liste qui devient
  vide montre la vue d'origine.
- Une carte qui échoue à se dessiner affiche son message d'erreur dans son cadre ; les autres s'affichent.

### 6.3 « Modifier la vue »

- Un bouton « Modifier la vue » dans l'en-tête du Tableau de bord. En mode modification :
  - chaque carte porte une barre : monter, descendre, retirer (icônes avec texte accessible) ;
  - « Ajouter une carte » ouvre le catalogue groupé par page d'origine ; une carte déjà présente y est marquée
    « déjà sur le Tableau de bord » et ne peut pas être ajoutée deux fois ; une carte ajoutée va **en bas** ;
  - « Revenir à la vue d'origine » (avec confirmation) et « Terminer ».
- Chaque changement est enregistré tout de suite (pas de bouton « Enregistrer » à oublier).
- Aperçu de la barre d'une carte en mode modification :

  ```
  ┌ Le rythme de l'année ─────────────── ↑ Monter  ↓ Descendre  ✕ Retirer ┐
  │  (le graphique, comme dans Graphiques)                                 │
  └────────────────────────────────────────────── Ouvrir dans Graphiques ┘
  ```

### 6.4 Les palettes

- Préférence par personne `palette` : `pecule` (la palette d'aujourd'hui, par défaut), `ocean`, `foret`, `crepuscule`,
  `contraste` ; préférence `accent` : `or` (celui d'aujourd'hui, par défaut), `bleu`, `vert`, `violet`, `rose`,
  `orange`. Les noms affichés : « Pécule », « Océan », « Forêt », « Crépuscule », « Contraste élevé » ; « Or »,
  « Bleu », « Vert », « Violet », « Rose », « Orange ».
- Une palette redéfinit les cinq teintes des séries (`--serie-1` à `--serie-5`), en clair et en sombre. Elle ne
  touche **pas** aux couleurs d'état (bon, alerte, mauvais), ni à revenu / dépense, ni aux fonds et aux textes.
- La couleur d'accentuation redéfinit `--accent` et `--accent-ink`, en clair et en sombre.
- **Vérification automatique** (un test, pour chaque palette, en clair et en sombre), selon les règles dataviz de
  référence : clarté et saturation de chaque teinte dans la plage lisible ; deux teintes voisines restent distinctes
  pour la protanopie et la deutéranopie (écart d'au moins 8 en OKLab × 100) et pour une vision normale (au moins 15).
  Un contraste sous 3:1 avec le fond des cartes reste permis, comme pour la palette d'aujourd'hui en clair, parce que
  chaque graphique a sa légende, ses info-bulles et, souvent, son tableau ; **« Contraste élevé » garantit au moins 3:1
  pour chaque teinte**, en clair et en sombre. Pour chaque accent : au moins 3:1 avec le fond des cartes, et au moins
  3:1 entre `--accent-ink` et `--accent` (le texte des boutons d'accent, en gras). Une combinaison qui échoue ne peut pas
  être livrée.
- Dans Réglages → Affichage : pour chaque palette, son nom et cinq pastilles ; pour chaque accent, une pastille et son
  nom ; le choix s'applique tout de suite, sans recharger, et vaut pour toutes les pages. Appliqué avant le premier
  dessin de la page (pas de clignotement), comme le thème aujourd'hui.

### 6.5 Le reste

- Aide : une fiche « Composer ton Tableau de bord » et une mention des palettes dans la fiche des réglages
  d'affichage. README et CHANGELOG 0.7.0.
- Les captures d'écran des tests couvrent le Tableau de bord composé et chaque palette, en clair et en sombre.

## 7. Laissé au bâtisseur

L'organisation du code des cartes réutilisables, la forme exacte de la préférence (JSON), la mise en page fine du
mode modification et du catalogue, les cinq teintes exactes de chaque palette et les valeurs des accents (pourvu
qu'elles passent la vérification), la rédaction des textes.

## 8. Choix faits par Claude (à vérifier)

1. Nom du lot : « À ma façon ». Version 0.7.0.
2. Le catalogue du § 6.1 (21 cartes) ; d'autres pourront s'y ajouter plus tard.
3. La vue d'origine est le Tableau de bord d'aujourd'hui ; une carte ajoutée va en bas ; monter et descendre par
   boutons, pas de glisser-déposer.
4. Les cartes « du mois » d'une autre page (calendrier, analyse, ce qui a bougé) portent sur le mois en cours ou le
   dernier mois complet, comme leur page par défaut.
5. Les cinq palettes et six accents nommés au § 6.4 ; les couleurs d'état ne changent pas. Les seuils de la
   vérification suivent les règles dataviz de référence, que la palette et l'accent d'aujourd'hui passent ; le seuil
   strict de 3:1 pour chaque teinte est réservé à « Contraste élevé ».
6. Chaque changement de composition est enregistré aussitôt.
