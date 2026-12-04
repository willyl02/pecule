# Pécule — document de conception

*4 décembre 2026. Statut : en relecture.*

Ce document décrit ce qu'est Pécule, pourquoi on le construit, et comment. Il doit permettre de
planifier et de construire l'application sans revenir aux questions de départ. **Il est publié dans un
dépôt public : il ne contient aucune donnée personnelle**, et les exemples sont fictifs.

---

## 1. L'intention

Le foyer tient ses finances dans un classeur Excel à macros, construit et enrichi pendant toute
l'année 2026 : 26 feuilles, environ 28 000 formules, 7 modules VBA (environ 9 700 lignes, 59
macros publiques). Le classeur marche, mais il a atteint ses limites :

- il est **fragile** : un tri sur un tableau filtré déplace des lignes, une formule écrasée en
  simulation casse un mois, un module réimporté perd ses accents, une insertion de ligne fausse
  des milliers de références. Une bonne partie des 45 versions décrites dans sa feuille *Lisez-moi*
  corrige des pièges d'Excel, pas des règles de gestion ;
- il **ne se consulte pas bien depuis un téléphone**. Une première interface web (Flask) a été
  construite pour cela, mais elle ne fait que relayer le classeur : il faut qu'Excel recalcule et
  enregistre, et chaque action passe par une file d'attente vers une macro ;
- il est **tenu à deux** mais ne sait pas qui a fait quoi.

**Pécule remplace le classeur.** C'est une application installée sur le PC du foyer, dans le même
esprit que Foulée (même style, même navigation par un bandeau latéral à gauche), qui devient la
seule source de vérité. Les opérations, les charges, les factures et les réglages vivent dans une
base locale. Le classeur sert une seule fois, pour la reprise, puis il est rangé.

## 2. Pour qui

Deux personnes, un foyer, des comptes communs. Les deux voient tout et peuvent tout faire.
Elles utilisent Pécule depuis le PC qui l'héberge et depuis leur téléphone, par Tailscale.

## 3. Objectifs, non-objectifs, anti-objectifs

### Objectifs

1. **Reprendre toutes les vues du classeur**, sans exception (voir §8). On en supprimera peut-être
   plus tard, à l'usage.
2. **Refaire toutes les macros utiles, une seule fois chacune** : les doublons fusionnent, celles qui
   n'existaient qu'à cause d'Excel disparaissent (voir §9).
3. **Reprendre les données du classeur** d'un clic, autant de fois que nécessaire pendant la
   transition, puis se passer d'Excel.
4. **Importer directement les exports bancaires** (compte, cartes à débit différé, PayPal), avec le
   classement, le dédoublonnage et les rapprochements que font aujourd'hui les macros.
5. **Une installation simple** : un `.exe`, rien à taper dans PowerShell, démarrage avec Windows,
   icône près de l'horloge, mises à jour en un clic.
6. **Le téléphone par Tailscale**, en https, installable comme une application, pour les deux
   personnes.
7. **Savoir qui a fait quoi** : chaque import, classement, pointage ou saisie garde son auteur.
8. **Poser ses questions à Claude** : un connecteur pour Claude Desktop, **en lecture seule**, comme
   celui de Foulée.

### Non-objectifs (pour cette version)

- Pas de synchronisation automatique avec la banque (agrégateur, API bancaire) : les relevés
  s'importent à la main, comme aujourd'hui.
- Pas de version Mac, pas de version serveur ni en ligne.
- Pas de gestion de plusieurs foyers ni de plusieurs devises (euros uniquement).
- Pas de reprise des opérations antérieures à 2026 : elles n'existent pas. En revanche, l'historique
  de l'eau, de l'électricité, de la taxe foncière, des déchets et de l'impôt sur le revenu est repris
  en entier.

### Anti-objectifs (ce qui serait un échec même si « ça marche »)

- **Une donnée personnelle dans le dépôt public**, dans le code, les tests, les commentaires,
  l'historique git ou les captures.
- **Des chiffres qui diffèrent d'Excel sans qu'on le voie** au moment de la bascule.
- **Pécule joignable depuis internet**. Il n'est accessible que depuis le PC lui-même et par
  Tailscale.
- **Perdre des données** : pas d'import, de reprise ni de restauration sans sauvegarde préalable.
- **Écrire dans le classeur** : la reprise le lit, elle ne le modifie jamais.

## 4. Contraintes

- **Windows 10 et 11**, installation **sans droits d'administrateur**, pour l'utilisateur courant
  (comme Foulée, dans `%LOCALAPPDATA%\Programs\Pecule`).
- Le PC reste allumé environ 95 % du temps ; c'est lui qui sert Pécule aux téléphones.
- **Hors ligne** : aucune ressource chargée depuis internet à l'usage (bibliothèques embarquées).
  Internet ne sert qu'à vérifier les mises à jour.
- **Dépôt GitHub public** `pecule`, sans données (voir §13).
- Interface **en français**, montants en euros.

## 5. Les approches envisagées

| Approche | Ce que c'est | Pour | Contre |
|---|---|---|---|
| **A. La recette de Foulée** *(retenue)* | Python, FastAPI, SQLite, interface en JavaScript et ECharts ; installateur Inno Setup, icône près de l'horloge, bouton Tailscale ; les calculs du classeur réécrits en Python. | Même style et même navigation que Foulée ; briques déjà éprouvées (installation, mises à jour, Tailscale, coffre) ; code connu. | On repart de zéro côté code ; toutes les formules sont à réécrire et à vérifier. |
| B. Repartir de l'interface actuelle | Garder ses pages Flask, remplacer la lecture d'Excel par la base. | Les pages existent. | Pas le style ni la navigation de Foulée ; tout son code repose sur « Excel calcule, je relaie » ; pas d'installateur. On passerait son temps à la défaire. |
| C. Une appli de bureau (Electron, Tauri) | Une fenêtre native. | — | Le téléphone a de toute façon besoin d'un serveur web : une couche de plus pour rien. |

**Choix : A.** De l'interface actuelle, on garde ce qui y est bien pensé : ce que montre chaque page,
et ses deux règles de graphiques (*jamais deux échelles verticales sur un même graphique* ; *la
couleur ne porte jamais seule le sens*).

## 6. Architecture

```
exports bancaires (CSV)  ─┐
classeur .xlsm (reprise)  ─┤──►  Pécule (Python, FastAPI)  ──►  base SQLite locale
                           │           │   calculs          │
                           │           ▼                    ▼
                           │   interface web (JS, ECharts)  sauvegardes datées
                           │           │
              PC (127.0.0.1)  ◄────────┴────────►  Tailscale (https privé)  ──►  téléphones
```

- **Serveur** : Python 3.12, FastAPI, uvicorn. Écoute **uniquement sur `127.0.0.1`**, port **8771**
  (Foulée utilise 8770). Le téléphone passe par `tailscale serve`, qui relaie en https vers ce port.
- **Base** : SQLite, dans le dossier de données de l'utilisateur (`%LOCALAPPDATA%\Pecule`).
  Montants stockés **en centimes entiers** ; dates en ISO. Migrations de schéma versionnées.
- **Interface** : pages statiques en JavaScript (sans framework), qui appellent une API JSON, comme
  Foulée. Graphiques **ECharts** embarqués (pas de CDN). Le style de Foulée est repris : couleurs,
  bandeau latéral, tuiles, thème clair et sombre, comportement sur téléphone.
- **Calculs** : un module Python par domaine (prévision, échéancier, budget, cartes, compteurs,
  fiscalité…). Ils lisent la base et rendent des structures que l'API sert. Aucun calcul n'est fait
  dans le navigateur, sauf la mise en forme.
- **Windows** : icône près de l'horloge (pystray) avec « Ouvrir Pécule », « Sauvegarder
  maintenant », « Lancer au démarrage de Windows », « Quitter ». L'interface s'ouvre dans sa propre
  fenêtre (mode application d'Edge), comme Foulée.
- **Installateur** : la chaîne de Foulée (Python autonome embarqué, bibliothèques aux versions
  exactes du `uv.lock`, `Pecule.exe`, Inno Setup), construite par GitHub Actions et publiée dans les
  *Releases* du dépôt avec ses empreintes SHA-256.
- **Mises à jour** : comme Foulée, Pécule consulte les *Releases* publiques et propose « Mettre à
  jour ». Une sauvegarde est faite avant.
- **Connecteur Claude** (lot 3) : un serveur MCP local que Claude Desktop lance, comme celui de
  Foulée. **Il n'expose que des outils de lecture** (opérations filtrées, résumés de période,
  analyses, prévision, charges, épargne, factures, impôts) et ouvre la base en lecture seule : il
  ne peut rien modifier. Ce que Claude lit pour répondre part dans la conversation ; l'Aide le dit.

## 7. Les données

Le schéma détaillé revient au plan. Les entités, et ce qu'elles remplacent dans le classeur :

| Entité | Remplace | Points d'attention |
|---|---|---|
| **Opérations** | `tblTransactions` | Date, type (Revenu / Dépense), catégorie, sous-catégorie, libellé, montant **toujours positif**, compte, pointée, récurrente, commentaire, **budget** (oui/non), date de règlement carte, référence bancaire, import d'origine, **classée à la main** (oui/non), auteur et date de chaque modification. |
| **Comptes** | Paramètres H, I | Nature : compte courant, carte à débit différé, épargne. Découvert autorisé. Pour une carte : son identifiant dans les noms de fichiers d'export. |
| **Catégories, sous-catégories** | Paramètres A:E, AH:AI | Type (Revenu / Dépense), nature 50/30/20 (Besoin / Envie / Épargne), drapeau « budget variable » de la prévision. Ordre d'affichage. |
| **Périodicités** | Paramètres J:L | Nombre d'échéances par an, 1er mois, et **mois consécutifs** (oui/non). Cette case remplace la convention « le nom commence par *Mensuel* » de `CorrigerPasEcheancier`. |
| **Règles de classement** | Paramètres M:O | Mot-clé → catégorie, sous-catégorie. Toujours appliquées **du mot-clé le plus long au plus court** : plus besoin de les trier. |
| **Correspondances bancaires** | Paramètres U:X | Catégorie et sous-catégorie de la banque → les nôtres. |
| **Imports** | `tblImports` | Fichier, source, période couverte, lignes, montant, remarque, auteur. |
| **Charges récurrentes** | `tblCharges` | Libellé, catégorie, sous-catégorie, montant, périodicité, jour, commentaire, **projection** et **prévision** (oui/non), libellé bancaire, 1er mois, doublon vérifié. |
| **Revenus récurrents** | `tblRevenus` | Même forme, avec projection. |
| **Paiements échelonnés** | Échelonnés | Marchand, montant total, nombre d'échéances, 1re échéance, catégorie, payé via. Ils alimentent directement l'échéancier : **plus d'emplacements réservés** dans les charges. |
| **Opérations PayPal** | `tblPayPal` | Numéro de transaction PayPal (clé), nature (Achat, Prélèvement bancaire, Autorisation, Remboursement, Retrait, Autre), marchand, correspondance bancaire. |
| **Prévision annuelle** | Prévision annuelle | Par année : mode de chaque mois (Auto / Réel / Simulation), réglage de simulation par poste, **saisies par-dessus** (poste × mois). |
| **Épargne** | Épargne | Livrets (titulaire, sous-catégorie rattachée), solde au 1er janvier par année, solde relevé. |
| **Rapprochement** | Tableau de bord C32:C37 | Par compte : solde de départ, solde du relevé. |
| **Budget (flux)** | Flux budget F | Bloc forcé par catégorie. |
| **Compteurs** | Eau, Électricité | Factures : dates, index (deux cadrans possibles), volumes, montants par bloc, total imprimé. Hypothèses de dérive. |
| **Fiscalité** | Taxe foncière, Fiscalité locale, Impôt sur le revenu | Avis de taxe foncière (base, taux et cotisations par collectivité, frais de gestion), factures du service déchets (abonnement, levées), avis d'impôt sur le revenu. |
| **Hypothèses** | Paramètres Q:S | Frais de gestion, revalorisation des bases, taux du Livret A, découvert… avec leur source en commentaire. |
| **Personnes** | — | Nom affiché, identifiant Tailscale, réglages d'affichage. |
| **Journal des actions** | — | Qui a fait quoi, quand : imports, reprises, reclassements, restaurations. |

## 8. Les pages

Un sélecteur d'**année** en haut de page vaut pour toutes les pages (il remplace *Paramètres!R9* et
la macro `PreparerAnneeSuivante`). Le badge **« Journal à jour au … »** est visible partout.
<kbd>Ctrl</kbd>+<kbd>K</kbd> ouvre une recherche globale (pages, opérations, charges).

Le bandeau latéral, par groupes :

```
AUJOURD'HUI   Tableau de bord · Prévision
OPÉRATIONS    Journal · Importer · Cartes & PayPal
RÉCURRENT     Charges · Revenus · Échelonnés
COMPRENDRE    Analyse · Tendances · Explorateur · Budget · Graphiques
MAISON        Eau · Électricité · Fiscalité
              Épargne · Surveillance
              Réglages · Aide
```

### Tableau de bord
- **Indicateurs de l'année**, vision *budget* : revenus, dépenses, solde, taux d'épargne, charges
  fixes annuelles et leur part, reste à vivre moyen par mois, épargne estimée, versé sur l'épargne.
- **Tableau des douze mois** : revenus, dépenses, solde, taux d'épargne, et **solde du compte**
  (vision *trésorerie* : mouvements du compte courant seulement, budget ou non).
- **Trois graphiques** : revenus et dépenses avec le solde du compte ; excédent ou déficit ; dépenses
  contre socle de charges fixes.
- **Rapprochement bancaire** : un compte, son solde de départ et le solde du relevé (saisis) ; revenus
  et dépenses pointés, solde théorique, **écart** (doit être nul), lignes non pointées. Il porte sur
  tout le journal, pas sur l'année.
- **Projection du mois en cours**, jour par jour : mouvements enregistrés, revenus récurrents à
  venir, charges restant à prélever, débits différés des cartes à venir ; solde projeté en fin de
  mois, **point bas** et sa date, ligne de découvert.
  **Frontière réel / projeté = la dernière date du journal**, pas la date du jour.
- Règle constante : **un achat carte compte à sa date d'achat** pour le budget, et **à sa date de
  règlement** pour la trésorerie.

### Prévision
- Douze colonnes, janvier à décembre. Pour chaque mois : statut (réalisé, en cours, à venir),
  **mode** (Auto, Réel, Simulation) et mode appliqué. *Auto* = réel pour les mois terminés,
  simulation pour le mois en cours et les suivants.
- Revenus (salaires, prestations, autres), charges cochées *Prévision*, **budgets variables** (les
  catégories marquées comme telles), total des sorties, solde du mois, solde cumulé (réel pour les
  mois passés), débits différés en attente, **marge de manœuvre** (solde cumulé − débits en
  attente − charges récurrentes du mois suivant), découvert.
- Colonne **réglage de simulation** par poste, et moyenne des mois réels à côté.
- En simulation, une case peut être **saisie par-dessus** ; changer le mode du mois efface ces
  saisies (avec confirmation). La ligne **Contrôle** signale un mois réel qui ne correspond plus au
  journal.
- Synthèse : solde de départ, solde projeté au 31 décembre, marge la plus faible, reste avant le
  découvert. Graphique et encarts « comment lire ».

### Journal
- Toutes les opérations, recherche plein texte, filtres combinables, tri, pagination.
- **Édition sur place** : catégorie et sous-catégorie en cascade, commentaire, budget, récurrent.
  Une modification de classement marque la ligne « classée à la main ».
- **Pointage** : cases à cocher puis « Pointer » ou « Dépointer » ; ou un clic sur la ligne.
- **Ajouter une opération** à la main (espèces, oubli) ; supprimer, avec confirmation.
- Depuis une opération : **« Créer une règle »** à partir de son libellé.
- Auteur et date de chaque modification, au survol.

### Importer
- Déposer un ou plusieurs fichiers d'un coup : relevé du compte, relevés des cartes, relevé PayPal.
  Pécule reconnaît chaque fichier (nom et contenu).
- **Aperçu avant d'écrire** : nouvelles opérations, opérations déjà connues, **trous** de
  couverture, lignes classées et lignes « À classer », règlements de carte neutralisés et leur écart
  avec les achats détaillés.
- « Importer » écrit tout, fait une sauvegarde avant, et inscrit l'import au **journal des imports**
  (affiché sous la zone de dépôt).

### Cartes & PayPal
- **Cartes** : synthèse par carte ; rapprochement mois par mois entre règlements prélevés et achats
  détaillés (écart) ; répartition par catégorie ; achats mois par mois ; détail par sous-catégorie.
- **PayPal** : le relevé, filtrable par nature ; correspondance avec le débit bancaire et décalage en
  jours ; marchand reporté sur l'opération bancaire.

### Charges
- Le tableau des charges récurrentes, triable et filtrable, édition sur place.
- **Contrôle doublon permanent** (les quatre critères de `DetecterDoublonsCharges`), avec « C'est
  voulu » pour écarter une alerte, et « Réafficher les alertes écartées ».
- **Récurrences détectées** : un assistant qui propose les dépenses qui reviennent (au moins trois
  fois, écart régulier), **reconnaît d'abord les charges existantes par leur libellé bancaire**,
  montre son plan (à mettre à jour, à créer, laissées de côté) et n'écrit qu'après accord. Il ne
  touche pas aux charges qui partagent un libellé bancaire.
- Synthèse par catégorie, anneau de répartition, les douze charges les plus lourdes.

### Revenus
- Le tableau des revenus récurrents (même forme), qui alimente la projection du mois.

### Échelonnés
- « Ajouter un paiement » : marchand, montant total, nombre d'échéances, 1re échéance,
  catégorie, sous-catégorie, payé via.
- Les plans en cours et terminés : échéances payées, reste dû, prochaine échéance. Un plan terminé
  sort de l'échéancier tout seul.

### Analyse
- Croisement catégories × mois (Revenu ou Dépense), en tableau et en carte de chaleur, avec l'allure
  de chaque poste.
- Classement des sous-catégories.
- **Détail mensuel d'une catégorie** : ses sous-catégories mois par mois, en tableau et en barres
  empilées (six teintes au plus, le reste en « Autres »).

### Tendances
- **Pareto** : classement des postes, part cumulée, zones A / B / C, nombre de postes qui font
  80 % des dépenses.
- **Moyenne mobile** sur trois mois, écart en alerte au-delà de +15 % de la moyenne de l'année.
- **50/30/20** à quatre parts : besoins, envies, épargne, non classé.

### Explorateur
- Sept filtres : année, période (mois, trimestre, semestre…), type, catégorie, sous-catégorie en
  cascade, compte, inclure le hors budget.
- Résultat : montant total, nombre, moyenne, plus grosse opération, mois couverts, moyenne par mois,
  part dans l'année, même période l'année précédente, évolution.
- Détail mois par mois (montants et nombre d'opérations en deux graphiques séparés), les quinze plus
  grosses opérations.

### Budget
- Le **schéma de flux** (Sankey) : sources de revenu → total des entrées → socle incompressible,
  dépenses pilotables, épargne → postes.
- Par catégorie : incompressible = min(dépense réalisée ; coût récurrent annuel), pilotable = le
  reste ; un **bloc forcé** par catégorie l'emporte.
- Le schéma s'équilibre toujours : **trésorerie mobilisée** quand les dépenses dépassent les revenus,
  **hors liste** pour les montants dont la catégorie n'existe plus.

### Graphiques
- Les six vues du classeur : combiné mensuel, cascade, classement des postes, socle de charges fixes,
  fixe contre variable, part identifiée des dépenses.

### Eau et Électricité
Un **seul moteur de compteur**, deux réglages : l'eau est facturée deux fois par an, l'électricité
une fois (solde annuel).
- **En ce moment** : factures réelles, derniers chiffres, mensualité en cours.
- **Hypothèses** : dérives de prix par an.
- **Chaque facture** : index de départ = index d'arrivée de la précédente (la chaîne n'a pas de trou),
  deux cadrans possibles à partir d'une date, volumes, blocs de montant (eau, assainissement,
  organismes, régularisation pour l'eau ; abonnement, consommation, taxes, TVA pour l'électricité),
  **écart** entre la somme des blocs et le total imprimé (en rouge s'il n'est pas nul).
- **Projection** : une facture projetée reprend **la même période de l'année précédente**, revalorisée
  par les dérives ; une période marquée « exceptionnelle » n'entre dans aucune projection.
- **Par année** : volume et montant, reçu et projeté ; **prélevé** d'après le journal (sous-catégorie
  rattachée), écart sur les années complètes.
- Graphiques : composition de la facture par année, rythme de consommation.
- « Saisir une facture » : un formulaire, la ligne passe de projetée à réelle.

### Fiscalité
Trois onglets.
- **Taxe foncière** : par année, base et évolution, taux et cotisation par collectivité, frais de
  gestion, total, montant de l'avis, **écart** (doit être nul), statut (réel, projection, à
  compléter). Une année non saisie projette la précédente (base revalorisée, taux reconduits).
- **Fiscalité locale** : coût total annuel du logement (taxe foncière + service déchets),
  décomposition de la facture déchets, levées de bac contre forfait, **simulation** (forfait, prix
  unitaire, objectif de levées, tarif de l'année suivante), comparaison avec une taxe d'enlèvement.
- **Impôt sur le revenu** : historique des avis, contrôle du revenu fiscal de référence, passage du
  barème à l'impôt net, prélèvement à la source, crédits et réductions, observations, avec tous les
  **contrôles** du classeur (chaque bloc recalcule l'avis et doit dire OK). « Saisir un avis ».

### Épargne
- Un livret par titulaire : solde au 1er janvier, versements et retraits de l'année (d'après la
  sous-catégorie), solde estimé, intérêts projetés (solde de départ au taux plein + versements à
  demi-taux), solde relevé pour recaler.
- **Contrôle d'attribution** : mouvements d'épargne du journal non rattachés à un livret.

### Surveillance
Calculée à chaque ouverture, plus besoin de la lancer :
1. charges attendues dont le jour est passé et absentes du journal ;
2. écarts de plus de 10 % entre le dernier prélèvement et le montant habituel (et libellés qui
   cachent plusieurs montants) ;
3. libellés jamais vus sur les 60 derniers jours ;
4. paiements non ventilés, par montant cumulé, avec « Créer une règle ».

### Réglages
- **Catégories et sous-catégories**, **comptes**, **périodicités**, **hypothèses**.
- **Règles de classement** et correspondances bancaires ; **reclasser en masse** (un libellé vers
  une catégorie, ou renommer une catégorie ou sous-catégorie partout), avec aperçu du nombre de
  lignes et du montant avant d'agir ; **rejouer les règles** sur le journal (lignes « À classer »
  seulement, ou toutes sauf celles classées à la main).
- **Personnes et accès** : qui est qui sur Tailscale, qui est « ce PC ».
- **Sur ton téléphone** : le bouton Tailscale et son QR code (repris de Foulée).
- **Claude** : « Relier à Claude Desktop » et « Retirer », comme dans Foulée.
- **Sauvegardes** : dossier, nombre conservé, « Sauvegarder maintenant », **« Restaurer une
  sauvegarde »**.
- **Reprise du classeur**, discrète, en bas : le bouton de reprise et la **comparaison avec le
  classeur** (voir §10).
- **Mises à jour** ; **affichage** (thème, densité, centimes, page d'ouverture), par personne.

### Aide
Un guide réécrit pour Pécule (pas le *Lisez-moi* du classeur, qui raconte ses versions), avec une
FAQ, dans l'esprit de celle de Foulée.

## 9. Les macros : ce que chacune devient

59 macros publiques et une procédure de feuille. **Une douzaine d'actions** les remplacent.

### Disparaissent, parce qu'elles n'existaient qu'à cause d'Excel (37)

| Macro(s) | Pourquoi elle disparaît |
|---|---|
| 19 macros de navigation (`AllerTableauDeBord` … `AllerCodeVBA`, `RetourAccueil`) | Le bandeau latéral. |
| `TraiterDemandes`, `ActiverEcouteInterface`, `DesactiverEcouteInterface`, `EtatEcouteInterface`, `TourDEcoute` | Servaient l'interface actuelle (file d'attente). |
| `PreparerFeuilleEau`, `PreparerFeuilleElec`, `PreparerFeuilleEchelonnes`, `PreparerFluxBudget`, `DessinerFluxBudget` | Construisaient des feuilles et dessinaient le schéma en formes. Ce sont des pages. |
| `RestaurerFormulesPrevision`, `RecalerPrevision` (et `Worksheet_Change`) | Remettaient des formules écrasées. Une saisie par-dessus est une valeur à part, effacée au changement de mode. |
| `TransfererVersJournal`, `ViderZoneImport` | Il n'y a plus de zone de collage : l'import écrit après aperçu. |
| `AfficherToutLeJournal` | Corrigeait le tri d'Excel sur un tableau filtré. |
| `ArchiverAnnee`, `PreparerAnneeSuivante` | Pécule est pluriannuel ; le sélecteur d'année suffit. |
| `TrierReglesParPrecision` | Les règles s'appliquent toujours du mot-clé le plus long au plus court. |
| `NettoyerPaiementsEchelonnes`, `DiagnostiquerEchelonnes` | Plus d'emplacements réservés à libérer ni de câblage à vérifier. |

### Corrections ponctuelles, déjà appliquées (3)

`CorrigerPasEcheancier` (sa règle devient la case *mois consécutifs* de la périodicité),
`AjouterAbonnementMicrosoft`, `RenseignerMoisDepartPayPal` : leurs effets sont dans les données,
la reprise les apporte.

### Fusionnent en une action Pécule (19)

| Action Pécule | Remplace |
|---|---|
| **Importer des fichiers** (Importer) | `ImporterReleveCSV`, `ImporterCompteEtCartes`, `ImporterPayPal` |
| … et, automatiquement à chaque import, sur tout le journal | `NeutraliserReglementsCartes`, `RapprocherPayPal` |
| **Pointer / dépointer** (Journal) | `PointerLignesCochees`, `BasculerPointage` |
| **Reclasser en masse** (Réglages) | `AppliquerReclassement` |
| **Rejouer les règles** (Réglages) | `AppliquerReglesAuJournal` |
| **Récurrences détectées** (Charges) | `DetecterRecurrences`, `MajChargesRecurrentes` |
| **Contrôle doublon** permanent, « C'est voulu », « Réafficher » (Charges) | `DetecterDoublonsCharges`, `EffacerControleDoublons` |
| **Ajouter un paiement** (Échelonnés) | `AjouterPaiementEchelonne` |
| **Surveillance** calculée à l'ouverture | `AnalyserSurveillance` |
| **Sauvegarder maintenant** (Réglages, icône) | `SauvegarderMaintenant` |

Les doublons repérés **dans le code** disparaissent avec lui : les fonctions d'accents recopiées dans
cinq modules, les cinq copies de « la feuille existe-t-elle ? », les deux lectures UTF-8, les deux
médianes, et surtout **Eau et Électricité, qui sont la même mécanique codée deux fois** : un seul
moteur de compteur dans Pécule.

## 10. La reprise du classeur

- **Réglages → Reprise du classeur → « Reprendre depuis le classeur »** : on désigne le `.xlsm`,
  Pécule l'ouvre **en lecture seule** (une copie, il peut rester ouvert dans Excel) et lit les
  tableaux et les zones de saisie de chaque feuille : opérations, comptes, catégories, périodicités,
  règles, correspondances, hypothèses, imports, charges, revenus, échelonnés, PayPal, prévision
  (modes et réglages), épargne, rapprochement, blocs forcés, factures d'eau et d'électricité, avis
  de taxe foncière et d'impôt, factures du service déchets.
- Elle **remplace tout** (après une sauvegarde). On peut la relancer autant de fois que nécessaire
  pendant la transition. Si des modifications ont été faites dans Pécule depuis la dernière reprise,
  Pécule le dit et demande confirmation : tant que la bascule n'est pas faite, **le classeur fait
  foi**.
- Les lignes du journal dont la catégorie diffère de ce que donneraient les règles sont marquées
  « classées à la main », pour que « rejouer les règles » les respecte.
- **Comparaison avec le classeur** : à côté du bouton, une page qui met côte à côte les chiffres que
  le classeur a calculés (valeurs enregistrées dans le fichier) et ceux de Pécule, bloc par bloc :
  indicateurs et tableau mensuel du tableau de bord, prévision, analyse, cartes, charges, budget,
  tendances, épargne, eau, électricité, taxe foncière, impôt. Vert quand c'est égal au centime, rouge
  sinon avec l'écart. Elle sert le jour de la bascule ; ensuite on ne s'en sert plus.
- La reprise grandit lot par lot (§15) : chaque lot ajoute ses feuilles à la reprise et ses chiffres
  à la comparaison.

## 11. L'import des relevés

Les règles du classeur, conservées telles quelles :

- **Formats** : relevé du compte (export CSV à 13 colonnes de la banque, débit et crédit déjà
  signés, référence en 4e colonne, catégorie et sous-catégorie de la banque) ; relevé de carte
  (fichier nommé d'après la carte et sa période, date de valeur = date de règlement) ; relevé PayPal
  (période lue dans le contenu). Les formats exacts sont documentés dans `docs/reference/`.
- **Dédoublonnage** : la référence bancaire, quand elle existe, écarte une opération connue sur tout
  le journal ; sinon, **dénombrement** sur les jours de recouvrement (quatre cafés identiques le même
  jour restent quatre). Le numéro de transaction PayPal sert de clé.
- **Couverture** : repartir de la dernière date couverte est normal ; un **trou** est signalé avec le
  nombre de jours manquants et la date à partir de laquelle retélécharger.
- **Classement** : règles par mot-clé (le plus long d'abord), puis correspondance de la catégorie
  bancaire, sinon « À classer ».
- **Règlements de carte** : une ligne de débit différé passe « hors budget » ; l'écart avec la somme
  des achats rattachés est signalé. Un règlement dont les achats datent de l'année précédente passe
  aussi hors budget.
- **PayPal** : chaque opération bancaire PayPal est appariée au virement PayPal de même montant, un
  à six jours plus tôt ; le marchand passe dans le commentaire et, si la ligne était non ventilée ou
  à classer, elle prend la catégorie déduite.
- Une **sauvegarde** avant chaque import ; le message de fin dit toujours où elle est.

## 12. Accès, personnes et sécurité

- Pécule n'écoute que `127.0.0.1`. Les téléphones passent par **`tailscale serve`** (https privé,
  jamais *Funnel*). Le bouton de Foulée est repris : il vérifie que Tailscale est installé et
  connecté, que les certificats https sont activés, lance le relais et affiche un QR code.
- **Qui est connecté** : derrière `tailscale serve`, chaque requête porte l'identité Tailscale de la
  personne. Réglages → Personnes associe chaque identité à une personne. Un accès direct depuis le
  PC est « ce PC », associé à une personne choisie. **Pas de mot de passe** : seuls les appareils du
  réseau Tailscale du foyer atteignent Pécule.
- La seconde personne rejoint le réseau Tailscale avec **son propre compte**, à qui l'accès au PC est
  partagé (c'est ce qui permet de la distinguer). La marche à suivre est dans l'Aide.
- Deux personnes peuvent travailler en même temps ; sur une même ligne, la dernière modification
  l'emporte.
- Une identité Tailscale inconnue est refusée (page d'explication), pour qu'un appareil partagé par
  erreur ne voie rien.
- **À vérifier dès le lot 1** : que `tailscale serve` transmet bien l'identité d'une personne d'un
  autre compte Tailscale à qui le PC est partagé. Sinon, repli : chaque appareil se présente une
  fois (« je suis … », confirmé depuis le PC), et Pécule s'en souvient.

## 13. Un dépôt public sans aucune donnée

- `.gitignore` : `*.xlsm`, `*.xlsx`, `*.xls`, `*.csv`, `*.db`, `*.sqlite`, le dossier de données.
- **Un test bloquant** (en local et dans GitHub Actions) échoue si le dépôt contient un de ces
  fichiers.
- **Les tests et la démo utilisent un foyer fictif**, généré par le code (pas de fichiers de
  données), y compris les faux relevés CSV et un faux classeur pour tester la reprise.
- **Rien de personnel dans le code** : catégories, comptes, libellés, hypothèses et montants
  viennent de la reprise ou des réglages, jamais du code. Les commentaires des macros (noms,
  montants, fournisseurs, numéros de contrat) ne sont pas recopiés.
- **Une liste locale de mots interdits** (noms, numéros de contrat, adresse), gardée hors du dépôt,
  est vérifiée avant chaque envoi par un crochet git local.
- Le dépôt est créé **privé**, et passe **public** une fois vérifié qu'il ne contient rien de
  sensible.

## 14. Sauvegardes et restauration

- Une copie datée de la base **avant chaque import, reprise, restauration et mise à jour**, et une
  par jour d'utilisation. Dossier réglable (par défaut `Documents\Pécule\Sauvegardes`), 20 copies
  conservées par défaut.
- **Restaurer une sauvegarde** : on choisit un fichier, Pécule montre sa date et son contenu
  (nombre d'opérations, dernière date), sauvegarde l'état actuel, puis restaure. C'est aussi la voie
  pour une réinstallation.

## 15. Lots de livraison

Chaque lot est utilisable à lui seul, et livré par une version installable.

1. **Le socle** : installation, icône, mises à jour, menu, personnes et Tailscale, sauvegardes et
   restauration ; référentiels (catégories, comptes, périodicités, règles, hypothèses) ; Journal ;
   Importer ; reprise et comparaison de ces données ; Aide de base ; garde-fous du dépôt.
2. **Aujourd'hui et récurrent** : Tableau de bord (rapprochement, projection du mois), Prévision,
   Charges, Revenus, Échelonnés.
3. **Comprendre** : Analyse, Tendances, Explorateur, Budget, Graphiques ; le connecteur Claude, en
   lecture seule.
4. **Cartes & PayPal, Surveillance, Épargne**.
5. **Maison** : Eau, Électricité, Fiscalité (taxe foncière, fiscalité locale, impôt sur le revenu).

Le dépôt passe public à la fin du lot 1. La bascule (ranger Excel) se fait quand la comparaison est
verte sur les cinq lots.

## 16. Ce qui est laissé au bâtisseur

- **Étape 0 du plan** : rédiger `docs/reference/` à partir du classeur, **sans aucune donnée** : les
  formats des exports, et chaque calcul (formules du classeur traduites en règles). Ce sont la
  référence des tests et de la comparaison. Le classeur doit être disponible dans la session qui
  l'écrit.
- Le schéma SQLite exact, le découpage des modules et de l'API.
- Les détails de mise en page de chaque page, dans le style de Foulée.
- Le jeu de données fictif (un foyer plausible sur une année, avec ses cartes, PayPal, charges,
  factures et avis).

## 17. Décisions prises pendant la conception

Décidé ensemble : le nom ; toutes les vues ; l'approche A ; deux utilisateurs avec les mêmes
droits ; le PC perso comme hôte ; opérations à partir de 2026 et historique complet pour l'eau,
l'électricité et l'impôt ; dépôt public sans données ; comparaison rangée dans les Réglages ;
réinstallation par restauration d'une sauvegarde ; connecteur Claude en lecture seule, au lot 3.

Décidé par Claude, à vérifier :
- identité par Tailscale, sans mot de passe ; « ce PC » associé à une personne ;
- port 8771 ; montants en centimes ; base dans `%LOCALAPPDATA%\Pecule` ;
- sélecteur d'année global, en remplacement des macros de changement d'année ;
- règles toujours appliquées du mot-clé le plus long au plus court ;
- « classée à la main », pour que rejouer les règles ne détruise rien ;
- saisies par-dessus en simulation gardées, effacées au changement de mode ;
- surveillance et contrôle doublon calculés en permanence ;
- échelonnés indépendants des charges (plus d'emplacements limités) ;
- une seule mécanique pour l'eau et l'électricité ;
- reprise qui remplace tout, avec avertissement si Pécule a été modifié depuis ;
- la dernière modification l'emporte en cas d'édition simultanée ;
- ordre des lots.
