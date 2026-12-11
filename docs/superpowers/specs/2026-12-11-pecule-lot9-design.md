# Pécule — lot 9 « Mes tuiles » : conception

Date : 11 décembre 2026. Fait suite au lot 8 (« Lire les PDF », livré en 0.8.0).

## 1. Pourquoi

Le lot 7 a permis de composer le Tableau de bord, mais seulement en empilant des cartes de taille fixe, avec « Monter »,
« Descendre » et « Retirer ». Le foyer utilise Foulée, dont le mode édition est plus souple : chaque tuile se déplace,
s'élargit, se grandit, se règle par une roue crantée (titre, contenu), et des tuiles libres suivent n'importe quelle
métrique. Le foyer veut **la même chose dans Pécule**, et surtout **pouvoir suivre une dépense précise ou une catégorie
au fil du temps** sur son Tableau de bord. Il veut aussi l'**Apparence** de Foulée : un style pour le thème clair, un
pour le sombre, et un style personnalisé.

## 2. Ce que le lot livre

1. **Le mode édition à la Foulée** sur le Tableau de bord : sur chaque tuile, déplacer (← →, ou glisser-déposer sur
   ordinateur), régler la largeur (25 à 100 %) et la hauteur (automatique, ou 1 à 8 rangées), la régler par la roue
   crantée, la retirer. Une même carte peut être posée plusieurs fois, avec des réglages différents.
2. **La roue crantée** : un titre propre à la tuile, pour toutes ; les chiffres affichés et leur ordre pour
   « Indicateurs de l'année » ; tous les réglages des tuiles libres.
3. **Deux tuiles libres** :
   - **Courbe ou barres** : un à cinq éléments au fil du temps (une catégorie, une sous-catégorie, une charge, un texte
     du libellé, le solde d'un livret, ou les revenus, dépenses, solde, épargne versée) ;
   - **Chiffre** : un élément, son total sur une période et l'écart avec la même période un an plus tôt.
4. **L'Apparence** dans Réglages → Affichage : un style pour le thème clair, un pour le sombre, parmi des styles prêts
   ou « Personnalisé » (quatre couleurs). Il remplace la « couleur d'accentuation » du lot 7.
5. Version **0.9.0** : Aide, README, CHANGELOG.

## 3. Non-objectifs, anti-objectifs

Non-objectifs :
- Plusieurs tableaux de bord (les « vues » de Foulée), l'export ou l'import d'une vue : un Tableau de bord par personne.
- Des réglages propres aux autres cartes (période, nombre de postes…) : elles n'ont que le titre ; seule
  « Indicateurs de l'année » gagne le choix de ses chiffres.
- Modifier la disposition des autres pages : les cartes y gardent leur place et leur taille.
- Toucher au connecteur Claude (toujours 24 outils), à la reprise, à la comparaison, à la lecture des PDF.

Anti-objectifs (ce qui ferait échouer le lot même si tout marche) :
- **Un total qui diffère** entre une tuile libre et la page qui montre la même chose (Budget, Explorateur, Épargne).
- **Un Tableau de bord perdu** à la mise à jour : la composition enregistrée en 0.7 / 0.8 doit revenir à l'identique.
- **Une carte qui change** dans sa page d'origine.
- **Un style illisible**, prêt ou personnalisé : texte, accent, revenus / dépenses ou séries des graphiques trop pâles
  sur le fond.
- **Un réglage perdu en silence** : une tuile dont l'élément a disparu (catégorie renommée, livret supprimé) le dit
  dans son cadre ; elle ne disparaît pas.

## 4. Contraintes

Celles du design général, inchangées : interface en français, tutoiement, pages lisibles à 375 px, aucune ressource
chargée depuis internet, règles dataviz (un seul axe des valeurs, teintes dans l'ordre fixe et jamais recyclées,
légende HTML dès deux séries, clair et sombre, un état jamais signalé par la couleur seule), deux personnes aux mêmes
droits (tout se règle aussi depuis le téléphone), **aucune donnée personnelle dans le dépôt** (jeux d'essai inventés).

## 5. Approches considérées

- **A. Le Tableau de bord devient une liste de tuiles (retenue par le foyer)** : chaque tuile a un type, une largeur,
  une hauteur, un titre et des réglages, comme dans Foulée. Les cartes du lot 7 deviennent des types de tuile ; les
  tuiles libres en sont deux de plus. Chaque type décrit ses réglages une seule fois, en Python : cette description
  sert à vérifier ce qui est enregistré et à construire le dialogue de la roue crantée. Les totaux des tuiles libres
  sont calculés par Pécule avec les règles des autres pages. Coût : le plus gros chantier ; en échange, un seul
  mécanisme, et plusieurs tuiles du même type.
- B. Une couche de réglages posée sur la liste du lot 7 (taille et titre à part, tuiles libres dans une autre liste) :
  deux mécanismes parallèles, une carte au plus une fois, ordre bancal entre cartes et tuiles libres. Écartée.
- C. Les totaux calculés dans le navigateur à partir des opérations : tout l'historique chargé sur le téléphone, règles
  de classement recopiées, risque de totaux différents de la page Budget. Écartée.

Pour l'Apparence, une seule approche sensée, celle de Foulée : un style ne donne que quatre couleurs, Pécule en tire
les autres jetons de la feuille de style, et vérifie la lisibilité.

## 6. La conception

### 6.1 La composition enregistrée

La préférence `tableau_de_bord` de la personne devient un objet :

```json
{"version": 2, "tuiles": [
  {"id": "a1b2c3d4", "type": "indicateurs", "w": 12, "h": 0, "titre": "", "reglages": {"chiffres": ["revenus", "depenses"]}},
  {"id": "e5f6a7b8", "type": "courbe", "w": 6, "h": 3, "titre": "Courses", "reglages": {…}}
]}
```

- `id` : huit caractères hexadécimaux, donnés par Pécule à la création ; il distingue deux tuiles du même type.
- `type` : une des cartes du catalogue du lot 7 (21 identifiants de `pecule/vues.py`), ou `courbe`, ou `chiffre`.
- `w` : la largeur, en douzièmes de la ligne, parmi **3, 4, 6, 8, 9, 12** (25, 33, 50, 66, 75, 100 %).
- `h` : **0 = automatique** (la hauteur naturelle de la carte), ou **1 à 8 rangées**.
- `titre` : 60 caractères au plus ; vide = le titre de la carte (pour une tuile libre : un titre tiré de ses éléments).
- `reglages` : ceux du type (§ 6.3 et 6.4) ; un type sans réglage a `{}`.

À l'écriture, tout est vérifié strictement (type connu, valeurs permises, 30 tuiles au plus) et refusé avec un message
clair. À la lecture, on est indulgent : une tuile d'un type disparu est ignorée ; un réglage invalide reprend sa valeur
par défaut ; une composition vide ou illisible redevient la vue d'origine.

**Reprise des compositions existantes** : l'ancienne forme (une liste d'identifiants) est lue comme une liste de
tuiles, chacune à sa largeur d'origine (pleine 12, deux tiers 8, moitié 6, tiers 4), hauteur automatique, sans titre
ni réglage. Elle est réécrite dans la nouvelle forme au premier changement, pas avant. La vue d'origine garde les
huit cartes du lot 7, aux mêmes largeurs.

### 6.2 Le mode édition

« Modifier la vue » ouvre le mode édition, comme aujourd'hui. En tête de page : **Ajouter une tuile**, **Revenir à la
vue d'origine**, **Terminer**. Sur chaque tuile, une barre d'outils (reprise de Foulée) :

```
[←] [→]   ↔ [−] 50 % [+]   ↕ [−] Auto [+]   [⚙] [🗑]
```

- ← → : avant / après la tuile voisine. Sur ordinateur, on peut aussi glisser la tuile et la déposer avant ou après
  une autre.
- Largeur : passe d'un cran à l'autre parmi 25, 33, 50, 66, 75, 100 %.
- Hauteur : Auto, 1, 2, … 8 rangées. Une rangée mesure 120 px (plus l'écart entre deux rangées). Quand le contenu
  dépasse la hauteur choisie, il défile à l'intérieur de la tuile.
- ⚙ : le dialogue de réglage (§ 6.3).
- 🗑 : retire la tuile, sans confirmation (on la remet par « Ajouter une tuile »).

Sur un téléphone, la barre passe sur deux lignes si besoin. Chaque changement est enregistré aussitôt, comme au lot 7. Les boutons ont un libellé lisible par un lecteur d'écran
(« Largeur : plus », « Régler la tuile Courses »…) et se manient au doigt. **Ajouter une tuile** ouvre le catalogue :
les cartes rangées par page d'origine, comme au lot 7 (une carte déjà posée peut l'être une seconde fois), puis une
section « Tuiles libres » avec Courbe ou barres et Chiffre. Une tuile ajoutée va en bas ; pour une tuile libre, le
dialogue de réglage s'ouvre aussitôt, et l'annuler n'ajoute rien.

**Largeurs selon l'écran** : la grille a 12 colonnes. De 700 à 1100 px de large, une tuile de 6 colonnes ou moins
prend la moitié de la ligne et les autres la ligne entière ; sous 700 px, toutes prennent la ligne entière. La hauteur
en rangées est gardée partout.

### 6.3 La roue crantée

Le dialogue est construit à partir de la description du type (comme `editTile` de Foulée) : un champ par réglage,
précédé du **Titre (laisser vide pour le titre automatique)**. Annuler ne change rien ; Enregistrer vérifie et ferme.

- Toutes les cartes : le titre seul.
- **Indicateurs de l'année** : les neuf chiffres, chacun avec une case « afficher » et des flèches pour l'ordre ; par
  défaut, les neuf dans l'ordre d'aujourd'hui. Au moins un.
- Les tuiles libres : § 6.4.

Le titre ne change que sur le Tableau de bord ; la carte garde son titre dans sa page.

### 6.4 Les tuiles libres

**Les éléments.** Un élément est un des suivants ; on le choisit dans une liste avec recherche (sans accents ni
majuscules), rangée par groupes, comme le choix d'une métrique dans Foulée :

| Groupe | Élément | Valeur pour une période |
|---|---|---|
| Ensemble | Revenus, Dépenses, Solde (revenus − dépenses), Épargne versée | comme le Tableau de bord (« Indicateurs ») |
| Catégories | une catégorie | ses dépenses ; ses revenus si c'est une catégorie de revenus ; dépenses moins revenus pour une catégorie « Revenu / Dépense » |
| Sous-catégories | une sous-catégorie (« Catégorie › Sous-catégorie ») | même règle, sur la sous-catégorie |
| Charges | une charge de la liste des charges | les dépenses dont le libellé contient sa clé bancaire (la règle de la Surveillance) |
| Libellé | « Libellé contenant… » un texte (2 à 40 caractères) | les dépenses dont le libellé contient ce texte, sans tenir compte des majuscules ni des accents |
| Livrets | un livret | son solde à la fin de la période (la règle de la page du livret) |

Toutes les sommes suivent la **vision budget** des autres pages : opérations comptées dans le budget, à leur date
d'achat. La table de vérité de chaque règle se vérifie par un test contre la page qui montre la même chose (§ 7).

Un élément est enregistré par sa nature et sa référence : `{"genre": "categorie", "nom": "Alimentation"}`,
`{"genre": "sous_categorie", "categorie": "Alimentation", "nom": "Courses"}`, `{"genre": "charge", "id": 4}`,
`{"genre": "libelle", "texte": "NETFLIX"}`, `{"genre": "livret", "id": 2}`, `{"genre": "ensemble", "nom": "depenses"}`.
Si la référence n'existe plus, la tuile affiche « Élément introuvable : … » avec un lien vers sa roue crantée.

**Courbe ou barres** — réglages :
- Éléments : 1 à 5 (cinq teintes dans la palette ; jamais de sixième teinte), dans l'ordre choisi ;
- Style : Courbe, Barres (groupées, jamais empilées), Aire ;
- Regrouper par : Mois, Trimestre, Année ;
- Période : Suivre l'année affichée (par défaut), 6, 12, 24 ou 36 derniers mois, Depuis le début (le mois de la
  première opération). Un livret n'a pas de point avant son premier solde connu.

Un seul axe des valeurs (en euros), la légende HTML dès deux éléments, le titre automatique quand le titre est vide
(« Courses », ou « Courses et Restaurants », ou « 3 éléments »), une bulle au survol ou au toucher avec la période et
les valeurs, et un tableau des valeurs sous « Voir les chiffres », comme les autres graphiques de Pécule.

**Chiffre** — réglages :
- Élément : un ;
- Période : Ce mois-ci (par défaut), Le mois dernier, Cette année, Les 12 derniers mois.

La tuile montre le total, et l'écart avec la même période un an plus tôt (« +8 % sur un an », avec une flèche et le
mot, jamais la couleur seule). Pour « Ce mois-ci » et « Cette année », la période d'il y a un an s'arrête au même
jour. Pas d'écart quand la période d'il y a un an est nulle (« pas de comparaison »). Pour un livret : le solde à la
fin de la période et son écart avec un an plus tôt.

**Le calcul** est fait par Pécule (un module Python, exposé par une route de l'API qui reçoit les éléments, le
regroupement et la période, et rend les périodes et une valeur par élément et par période). La liste des éléments
proposables vient d'une autre route (catégories, sous-catégories, charges, livrets existants).

### 6.5 L'Apparence

Dans Réglages → Affichage, la section « Couleur d'accentuation » est remplacée par :

- **Style du thème clair** : Pécule (celui d'aujourd'hui), Sable, Ciel, Contraste, Personnalisé ;
- **Style du thème sombre** : Pécule (celui d'aujourd'hui), Ardoise, Encre, Braise, Personnalisé.

Chaque style est montré par un petit aperçu (fond, une carte, deux traits de texte, un trait d'accent), comme dans
Foulée. Le thème (Automatique, Clair, Sombre) et la palette des graphiques restent là où ils sont.

Un style donne **quatre couleurs** : fond de la page, cartes, texte, accent. Pécule en tire les autres jetons de
`app.css` (`--surface-2`, `--ink-2`, `--muted`, `--hair`, `--base`, `--btn-ink`, `--btn-text`, `--accent-ink`) par
mélange, selon la méthode de Foulée (`apparence.js` : `tokens()`). Les couleurs d'état (`--good`, `--bad`, `--warn`),
celles des revenus et dépenses, et les séries des graphiques ne changent pas.

**Personnalisé** : quatre sélecteurs de couleur, l'aperçu en direct, et une vérification affichée en clair :
contraste du texte sur les cartes et sur le fond au moins 4,5 ; de l'accent, des revenus / dépenses, des couleurs
d'état et des cinq séries de la palette choisie sur les cartes au moins 3. Tant qu'une règle échoue, on ne peut pas
enregistrer, et le message dit laquelle (« Le texte est trop pâle sur les cartes : contraste 2,8, il faut 4,5 »). Les
styles prêts passent tous ces contrôles, avec chacune des cinq palettes, par un test automatique.

Le réglage est une préférence de la personne, `apparence` :
`{"clair": "pecule", "sombre": "ardoise", "perso_clair": {"page": "#…", "surface": "#…", "ink": "#…", "accent": "#…"},
"perso_sombre": {…}}`. Pécule le vérifie à l'écriture (styles connus, couleurs `#rrggbb`, contrôles ci-dessus pour
un style personnalisé). Pour éviter un éclair aux couleurs par défaut au chargement, les jetons calculés sont gardés
dans le stockage local du navigateur et posés avant le premier dessin, comme le fait Foulée.

**Reprise de l'accent du lot 7** : une personne qui avait choisi un accent autre que « Or » et n'a pas encore de
préférence `apparence` garde son accent : Pécule le pose par-dessus le style Pécule, tant qu'elle ne choisit pas un
style. La préférence `accent` n'est plus proposée.

## 7. Comment on saura que c'est fini

- Une composition 0.8 (liste d'identifiants) s'affiche à l'identique en 0.9 (test).
- Pour chaque genre d'élément, la valeur d'une période est égale à celle de la page de référence sur un jeu inventé :
  Explorateur (catégorie, sous-catégorie), Tableau de bord (Ensemble), Surveillance
  (charge), page du livret (solde).
- Le mode édition se manie entièrement au clavier et au doigt ; captures à 375 px et sur ordinateur, en clair et en
  sombre, avec une tuile Courbe et une tuile Chiffre.
- Les styles prêts × les cinq palettes passent les contrôles de contraste (test) ; un style personnalisé illisible
  est refusé par l'API et par l'écran.
- Suite complète verte, installateur 0.9.0 vérifié par son essai automatique.

## 8. Laissé au bâtisseur

- Le découpage du code JavaScript (un module pour la barre d'outils, un pour le dialogue, un par tuile libre).
- Les couleurs exactes des styles prêts (adaptées de Foulée, sans les couleurs du club ACCT) tant qu'elles passent
  les contrôles.
- La forme exacte des routes de l'API et du dialogue de choix d'un élément.

## 9. Choix faits par Claude (à vérifier)

- Hauteur **automatique** par défaut (au lieu de rangées fixes) : les cartes de Pécule ont des hauteurs très
  différentes (un tableau de douze mois, un calendrier).
- Rangée de **120 px** (140 dans Foulée), et défilement interne quand le contenu dépasse.
- Une carte peut être posée **plusieurs fois** (le lot 7 l'interdisait).
- Retirer une tuile **sans confirmation**.
- **Cinq éléments au plus** par Courbe : la palette n'a que cinq teintes.
- La catégorie « Revenu / Dépense » compte **dépenses moins revenus**.
- « Libellé contenant… » ne compte que les **dépenses**.
- **Chiffre** compare à la même période **un an plus tôt**, arrêtée au même jour pour une période en cours.
- Seule « Indicateurs de l'année » gagne des réglages propres ; les autres cartes n'ont que le titre.
- Un style personnalisé **ne s'enregistre pas** tant qu'un contraste est insuffisant (au lieu d'un simple avertissement).
- Les styles prêts : Pécule, Sable, Ciel, Contraste en clair ; Pécule, Ardoise, Encre, Braise en sombre ; pas de
  style ACCT (c'est le club de Foulée).
- L'accent choisi au lot 7 est gardé par-dessus le style Pécule.
