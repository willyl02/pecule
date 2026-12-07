# Pécule — lot 6 « Voir clair » : conception

Date : 5 décembre 2026. Fait suite à `2026-12-04-pecule-design.md` (lots 1 à 5, livrés en 0.5.0).

## 1. Pourquoi

Les lots 1 à 5 refont le classeur, vue par vue. Le lot 6 va au-delà du classeur : il aide le foyer à **savoir où il en
est au quotidien** et à **comprendre chaque mois**, à deux. Les idées retenues viennent d'une liste de onze
propositions ; le foyer a gardé celles qui suivent et en a écarté ou reporté d'autres (§ 3).

Le fil conducteur : **ne pas surcharger l'interface**. Tout va dans les pages existantes, sauf le bilan du mois, qui
est la seule entrée de menu nouvelle.

## 2. Ce que le lot livre

1. **Le reste à vivre du mois**, en tête du Tableau de bord : combien on peut encore dépenser librement d'ici la fin
   du mois, et par jour.
2. **Le calendrier des prélèvements**, dans Charges : le mois en calendrier, avec ce qui part et ce qui arrive
   chaque jour.
3. **La règle 50/30/20 mois par mois**, dans Tendances (la carte existante ne montre que l'année).
4. **Le patrimoine**, dans Épargne : comptes, livrets, biens et dettes, mois après mois.
5. **Le bilan du mois**, nouvelle page de « Comprendre », avec **l'analyse écrite par Claude** et rangée dans
   Pécule, pour que les deux personnes du foyer la lisent.
6. Version **0.6.0** : Aide, Réglages → Claude, README et CHANGELOG à jour.

## 3. Non-objectifs, anti-objectifs

Non-objectifs de ce lot :
- **Projets d'épargne** et **« Et si… »** : un lot suivant. Le « Et si » s'intégrera à la Prévision, sans section
  nouvelle.
- Le trajet de l'argent (il existe : Budget, schéma des flux), l'année en cases, l'inflation personnelle : écartés.
- Un outil « abonnements » : Charges donne déjà le coût annuel de chaque charge, Surveillance signale une hausse de
  plus de 10 %. Rien à ajouter.
- Aucun appel direct à l'API de Claude, aucune clé d'API.
- Rien de neuf dans la reprise ni dans la comparaison : ces vues n'existent pas dans le classeur.

Anti-objectifs (ce qui ferait échouer le lot même si tout marche) :
- Une interface plus chargée : une seule entrée de menu en plus.
- Un connecteur Claude qui puisse toucher aux chiffres : sa seule écriture est le texte de l'analyse du mois.
- Un reste à vivre qui laisse croire à un chiffre en temps réel : il est toujours daté du dernier relevé importé.

## 4. Contraintes

Celles du design général, inchangées : montants en centimes entiers, interface en français et au tutoiement, pages
lisibles à 375 px, aucune ressource chargée depuis internet, règles dataviz (un seul axe des valeurs, teintes dans
l'ordre fixe, légende HTML dès deux séries, clair et sombre, un état jamais signalé par la couleur seule), deux
personnes aux mêmes droits, toute écriture notée dans le journal des actions, **aucune donnée personnelle dans le
dépôt** (jeux d'essai inventés).

## 5. Approches considérées

**L'analyse de Claude** — trois façons de la faire arriver ; dans les trois, les chiffres du mois partent chez
Claude, comme avec le connecteur aujourd'hui :
- A. Dans Claude Desktop seulement : une commande « Bilan du mois » fait écrire l'analyse dans la conversation. Rien
  ne change au connecteur, mais la seconde personne du foyer ne voit pas l'analyse dans Pécule.
- **B. Écrite par Claude, rangée dans Pécule (retenue)** : comme A, et Claude enregistre son texte dans
  Pécule, qui l'affiche en tête du bilan. Le connecteur reçoit **une seule** exception à la lecture seule :
  enregistrer ce texte.
- C. Pécule appelle Claude lui-même (bouton dans Pécule, même depuis le téléphone) : il faut une clé d'API Anthropic,
  facturée à part de l'abonnement. Écartée : coût et clé à gérer, pour un geste mensuel.

**Où ranger les nouveautés** — une page « Voir clair » regroupant tout, ou chaque nouveauté dans la page qui en parle
déjà. Retenu : les pages existantes, plus la seule page Bilan.

## 6. La conception

### 6.1 Le reste à vivre du mois (Tableau de bord)

- Il part de la **projection du mois** existante : solde du compte suivi réel jusqu'au dernier relevé importé, puis
  revenus récurrents attendus, charges cochées « Projection » et débits différés des cartes. Elle donne le solde
  projeté au dernier jour du mois.
- **Reste à vivre = solde projeté en fin de mois − solde à garder.** Le solde à garder est une hypothèse
  (Réglages → Hypothèses, clé `solde_plancher`, en euros) ; absente, il vaut 0.
- **Par jour** = reste à vivre ÷ nombre de jours entre le lendemain du dernier relevé et la fin du mois (inclus) ; si
  le dernier relevé est d'un mois précédent, tous les jours du mois. Pas de « par jour » si le reste est négatif ou
  nul, ou si le mois est entièrement relevé.
- Affichage : un bandeau en tête du Tableau de bord, avant les tuiles de l'année. Exemple :

  ```
  ┌────────────────────────────────────────────────────────────────────┐
  │ Reste à vivre ce mois-ci                                           │
  │ 640,00 €  à dépenser d'ici le 31 décembre · soit 20,64 € par jour  │
  │ Au relevé du 3 décembre, une fois passés les charges, les revenus  │
  │ et les cartes attendus, en gardant 200,00 € sur le compte.         │
  └────────────────────────────────────────────────────────────────────┘
  ```

  Négatif : icône d'alerte et « Le mois finirait à 120,00 € sous ce que tu veux garder. » Mois entièrement relevé :
  « Le mois est entièrement relevé : il finit à 1 234,00 €. » Sans compte suivi (pas de projection) : pas de
  bandeau.
- La tuile annuelle « Reste à vivre moyen / mois » (revenus − charges fixes, ÷ 12) ne change pas ; le bandeau dit
  « ce mois-ci » pour ne pas les confondre.

### 6.2 Le calendrier des prélèvements (Charges)

- Une carte « Le calendrier du mois », entre les tuiles et le tableau des charges. Lecture seule.
- Un mois (par défaut celui du jour ; `#/charges?mois=AAAA-MM`), flèches ‹ › vers le mois précédent ou suivant.
- Chaque jour porte ses **échéances** : charges cochées « Projection » qui ont un jour, échéances des échelonnés,
  revenus récurrents (en entrée), débits différés des cartes (achats importés réglés ce jour-là). Un jour absent du
  mois (29, 30, 31) tombe le dernier jour, comme dans la projection.
- Grille lundi → dimanche ; dans chaque case : le numéro du jour, jusqu'à trois échéances (libellé, montant), puis
  « + N ». Le fond de la case fonce avec le **total des sorties** du jour (quatre paliers d'une seule teinte, relatifs
  au jour le plus chargé du mois), avec sa légende « moins → plus ». Les jours déjà relevés sont atténués ; le mois
  en cours marque le **point bas** de la projection (icône et mot).
- Au-dessus : « Sorties prévues · Entrées prévues · Jour le plus chargé : le 5 (1 240,00 €) ». En dessous : les
  charges sans jour, qui ne sont pas placées.
- Toucher un jour affiche toutes ses échéances sous la grille.
- À 375 px, la grille devient la liste des seuls jours qui ont des échéances.

### 6.3 La règle 50/30/20 mois par mois (Tendances)

Dans la carte « Règle 50/30/20 », sous les deux barres de l'année : douze barres empilées à 100 % (Besoin, Envie,
Épargne, Non classé), une par mois ; deux repères en pointillé à 50 % et 80 % (la cible cumulée des besoins, puis
des besoins et envies) ; un mois sans dépense reste vide. Mêmes teintes que la carte. L'info-bulle donne parts et
montants.

### 6.4 Le patrimoine (Épargne)

- Une carte « Patrimoine », la première de la page Épargne. Elle couvre tout l'historique (pas seulement l'année
  choisie) : un point par fin de mois, du premier mois du journal au dernier relevé (le dernier point est daté du
  relevé).
- Quatre composantes :
  - **Comptes** : solde des comptes courants au journal (solde de départ du rapprochement + opérations).
  - **Livrets** : ceux de la page Épargne : solde au 1er janvier, plus versements moins retraits cumulés du mois,
    intérêts ajoutés en décembre ; en décembre, le solde relevé au 31/12 s'il est saisi.
  - **Biens** et **Dettes** : saisis à la main (la maison estimée, le capital restant dû d'un prêt…). Chaque élément
    a des valeurs datées ; entre deux dates la valeur varie en ligne droite, après la dernière elle reste, avant la
    première l'élément ne compte pas. Une dette se saisit en positif.
- **Patrimoine net = comptes + livrets + biens − dettes.** Les cartes à débit différé ne comptent pas (leurs achats
  sont réglés le mois suivant).
- Tuiles : patrimoine net (au relevé du …), évolution sur un an (ou depuis le premier mois s'il y en a moins), comptes
  et livrets, biens moins dettes.
- Graphique : une barre empilée par mois (comptes, livrets, biens au-dessus de zéro, dettes en dessous) et la courbe
  du net ; un seul axe en euros ; légende HTML.
- « Biens et dettes » : un tableau (nom, bien ou dette, dernière valeur et sa date) ; « Ajouter un bien ou une
  dette », « Nouvelle valeur », « Modifier », « Supprimer ».
- Compte courant sans solde de départ : une note le dit (la courbe des comptes part alors de 0).

### 6.5 Le bilan du mois (page Bilan)

- Nouvelle page « Bilan » dans « Comprendre », `#/bilan?mois=AAAA-MM`. Choix du mois : flèches et liste des mois qui
  ont des opérations. Par défaut, **le dernier mois complet** : celui du dernier relevé s'il s'arrête au dernier jour
  du mois, sinon le mois d'avant. Un mois pas encore complet le dit : « Mois en cours : chiffres au relevé du … ».
- Vision budget, comme Tendances. Dans l'ordre :
  1. **L'analyse de Claude** (§ 6.6) ; sans analyse, comment la demander.
  2. **Tuiles** : revenus, dépenses, solde du mois, taux d'épargne (solde ÷ revenus) ; sous chacune, « d'habitude »
     = la moyenne des douze mois précédents qui ont des opérations (rien si aucun).
  3. **Ce qui a bougé** : jusqu'à trois hausses et trois baisses de dépense par sous-catégorie, face à leur moyenne
     mensuelle des douze mois précédents (écart d'au moins 10 €) ; montant du mois, d'habitude, écart signé, avec une
     icône et le mot « en hausse » / « en baisse ».
  4. **Besoin, envie, épargne** du mois face à la cible (barres comme dans Tendances).
  5. **Les plus grosses dépenses** : les cinq opérations de dépense les plus lourdes du mois.
  6. **Le patrimoine** en fin de mois et sa variation sur le mois (lien vers Épargne).

### 6.6 L'analyse de Claude

- Pécule garde une analyse par mois (texte, date d'écriture). La page Bilan l'affiche en tête : « Écrite par Claude
  le 1er décembre 2026 », et « Supprimer l'analyse ».
- Le texte est affiché tel quel : une ligne vide sépare deux paragraphes, une ligne qui commence par « - » est un
  point de liste ; tout est échappé (aucun HTML venu de Claude n'est interprété).
- Le connecteur Claude gagne :
  - deux outils de lecture : `bilan_du_mois` (le même contenu que la page) et `patrimoine` ;
  - **un outil d'écriture, le seul** : `enregistrer_analyse(mois, texte)`. Il remplace l'analyse du mois ; il ne peut
    rien écrire d'autre. Texte non vide, 4 000 caractères au plus ; le mois doit avoir des opérations. Il note
    l'action « analyse du mois écrite par Claude ».
  - une **commande toute prête** « Bilan du mois » (un prompt du connecteur) : Claude lit le bilan, écrit en français
    une analyse de 150 à 300 mots pour le foyer (ce qui va bien, ce qui a bougé et pourquoi, une ou deux pistes
    concrètes, sans jugement, montants en euros), puis l'enregistre.
- Les consignes du connecteur le disent : lecture seule, avec cette seule exception, à n'utiliser que quand on lui
  demande le bilan du mois ou d'enregistrer une analyse.
- Si Pécule n'a pas été ouvert depuis la mise à jour (la base n'a pas encore la table des analyses), l'outil le dit
  au lieu d'échouer.
- La reprise du classeur ne touche ni aux analyses ni aux biens et dettes, et leur saisie ne compte pas comme « des
  modifications faites dans Pécule depuis la dernière reprise ».

### 6.7 Livrets : reprendre en cours d'année

**Livré à part, en correctif 0.5.1** (migration 0008) : un livret peut recevoir un **solde à une date** (« 5 230 €
au 10/12 ») ; le calcul de l'année en déduit le solde au 1er janvier, puis repart tout seul (versements, retraits,
intérêts, années suivantes). Un virement est attribué à un livret en le classant dans la sous-catégorie du livret.
Puis le **correctif 0.5.2** (migration 0009) : le type d'un livret, son taux propre facultatif et le choix du
titulaire ; et le **correctif 0.5.3** (migration 0010) : nom usuel, plafond, nouvelle sous-catégorie créée avec le
livret ; en 0.5.4 le tableau de bord de chaque livret ; en 0.5.5 (migration 0011) une charge qui alimente un
livret (ses prélèvements comptent comme versements du livret). Le patrimoine du lot 6 s'appuie sur tout cela sans
rien y changer (taux effectif de chaque livret, versements des charges liées compris) ; la migration du lot 6
devient donc la 0012.

Reportés : la personnalisation (« Modifier la vue » du Tableau de bord, palettes de couleurs) au lot 7 ; la lecture
des PDF (factures, avis) au lot 8. Importer plusieurs fichiers d'un coup existe déjà.

### 6.8 Le reste

- Aide : quatre fiches (le reste à vivre du mois, le calendrier des prélèvements, le patrimoine, le bilan du mois et
  l'analyse de Claude) ; la fiche Claude et Réglages → Claude disent « rien modifier, sauf écrire l'analyse du bilan
  du mois ». README et CHANGELOG 0.6.0.
- Le connecteur passe de 21 à 24 outils ; l'essai Windows vérifie « 24 outils, tous en lecture seule sauf
  l'analyse du mois ».

## 7. Laissé au bâtisseur

La mise en page fine de chaque carte (dans le style des pages existantes), les noms internes, la forme exacte des
réponses d'API, la rédaction des textes « Comment lire » et de l'Aide.

## 8. Choix faits par Claude (à vérifier)

1. Nom du lot : « Voir clair ». Version 0.6.0.
2. Le reste à vivre s'appelle « Reste à vivre ce mois-ci » ; son solde à garder est une hypothèse, 0 par défaut (pas
   le découvert autorisé).
3. Le calendrier se place entre les tuiles et le tableau des charges ; il montre aussi les revenus attendus.
4. Le patrimoine est la première carte d'Épargne et couvre tout l'historique ; les biens et dettes varient en ligne
   droite entre deux valeurs.
5. Le bilan s'ouvre sur le dernier mois complet ; « d'habitude » = moyenne des douze mois précédents ; « ce qui a
   bougé » se fait par sous-catégorie, à partir de 10 € d'écart.
6. L'analyse de Claude est rédigée pour le foyer (« vous ») ; 4 000 caractères au plus ; texte simple (paragraphes et
   listes).
7. Icône du menu « Bilan » : le calendrier.
