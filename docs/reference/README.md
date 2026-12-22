# Référence du classeur d'origine

Ces pages décrivent, **sans aucune donnée**, ce que calcule le classeur Excel que Pécule remplace : chaque
format de fichier lu, chaque règle de classement, chaque bloc de chaque feuille. Elles ont été écrites une fois,
classeur ouvert à côté, pour que Pécule puisse être construit et vérifié sans lui.

Aucun montant, libellé bancaire, nom, numéro de compte, de carte, de compteur ou de contrat réel n'y figure. Les
exemples chiffrés sont **inventés**. Les noms de catégories cités (« Logement », « Paiements non ventilés »…)
sont ceux du référentiel par défaut : ce sont des intitulés, pas des données.

## Sommaire

| Page | Ce qu'elle couvre | Lot |
|---|---|---|
| [formats.md](formats.md) | Les trois exports lus (compte, carte, PayPal) et leurs noms de fichiers | 1 |
| [classement.md](classement.md) | Règles de classement, correspondances bancaires, reclassement en masse | 1 |
| [import.md](import.md) | Couverture, doublons, neutralisation des règlements de carte, PayPal | 1 |
| [reprise.md](reprise.md) | Où lire chaque entité dans le classeur, colonne par colonne | 1 |
| [tableau-de-bord.md](tableau-de-bord.md) | Indicateurs de l'année, douze mois, rapprochement, projection du mois | 1 et 2 |
| [echeancier.md](echeancier.md) | Quand une charge ou un revenu récurrent tombe | 2 |
| [a-venir.md](a-venir.md) | Ce qui est encore attendu : relevé de chaque compte, retards, avances, reste des budgets | Pécule |
| [anticiper.md](anticiper.md) | Budgets du mois en direct, cagnotte des charges annuelles, « Que faire de cette prime ? » | Pécule |
| [bilan-annuel.md](bilan-annuel.md) | Bilan de l'année à imprimer, « Qui achète quoi » | Pécule |
| [prevision.md](prevision.md) | Prévision annuelle : réel, simulation, marge de manœuvre | 2 |
| [recurrent.md](recurrent.md) | Charges, revenus, échelonnés, détection des récurrences et des doublons | 2 |
| [analyse.md](analyse.md) | Analyse croisée, tendances (Pareto, moyenne mobile, 50/30/20), explorateur, graphiques | 3 |
| [budget-flux.md](budget-flux.md) | D'où vient l'argent et où il va | 3 |
| [cartes-paypal.md](cartes-paypal.md) | Cartes à débit différé, relevé PayPal et rapprochement | 4 |
| [surveillance.md](surveillance.md) | Les quatre contrôles automatiques du journal | 4 |
| [epargne.md](epargne.md) | Livrets : soldes, versements, intérêts projetés | 4 |
| [compteurs.md](compteurs.md) | Eau et électricité : factures, index, projections | 5 |
| [fiscalite.md](fiscalite.md) | Taxe foncière, fiscalité locale du logement, impôt sur le revenu | 5 |

## Conventions

**Le journal** est la table `tblTransactions` de la feuille *Transactions* (lignes 5 à 2003). Ses colonnes, citées
partout par leur lettre :

| Col. | Champ | Valeurs |
|---|---|---|
| A | Date | date de l'opération (date de comptabilisation pour un compte, date d'achat pour une carte) |
| B | Type | `Revenu` ou `Dépense` |
| C | Catégorie | texte, normalement une catégorie de *Paramètres* A |
| D | Sous-catégorie | texte, normalement une sous-catégorie de *Paramètres* E |
| E | Libellé | libellé bancaire simplifié |
| F | Montant | **toujours positif** ; le signe est porté par le type |
| G | Compte | `Compte courant`, `Carte NNNN (titulaire)`… (*Paramètres* H) |
| H | Pointé | `Oui` / `Non` |
| I | Récurrent | `Oui` / `Non` |
| J | Commentaire | texte libre ; l'import y écrit « Achat carte NNNN - … » ou « PayPal : … » |
| K | Année | formule `ANNEE(A)` |
| L | Mois | formule `MOIS(A)` (1 à 12) |
| M | Budget | `Oui` / `Non` — `Non` sort la ligne de toutes les analyses budgétaires |
| N | Règlement carte | date à laquelle l'opération sort du compte courant (carte : date de valeur) |
| O | Référence | référence bancaire de l'opération, si l'export en donne une |
| P | À pointer | case à cocher de travail (sans valeur durable) |

**Année analysée** : *Paramètres* R9. Presque toutes les feuilles la reprennent.

**Vision budget** : opérations de l'année analysée avec `Budget = Oui`. Les achats carte y comptent à leur date
d'achat, les règlements groupés de carte (`Budget = Non`) n'y comptent pas.
**Vision trésorerie** : mouvements d'un compte, sans filtre Budget, règlements de carte compris.

**Pseudo-formules.** `Σ montant [conditions]` se lit « somme des montants (colonne F) des lignes du journal qui
remplissent toutes les conditions ». `nb [conditions]` compte les lignes. `revenus − dépenses` sous-entend deux
sommes, l'une avec `type = Revenu`, l'autre avec `type = Dépense`.

**Plages.** Les formules du classeur lisent le journal sur les lignes 5 à 10000 ; quelques blocs (Explorateur,
Eau, Électricité) s'arrêtent à la ligne 2003. Pécule n'a pas de telles limites : ce n'est pas un comportement à
reproduire.

## Gabarit de chaque bloc

> **Ce que montre le bloc** — **Entrées** (feuille, colonnes, avec leur sens) — **Règle de calcul** (en français et
> en pseudo-formule) — **Cas limites** (relevés dans les formules et le mode d'emploi du classeur) —
> **Cellules du classeur** qui portent le résultat (pour la page de comparaison).

## Ce que le classeur contenait aussi

À côté du classeur se trouvait une ébauche d'interface web qui pilotait les macros par des fichiers d'échange
(macros `ActiverEcouteInterface`, `TraiterDemandes`…). Pécule la remplace entièrement ; elle n'est pas décrite ici.
