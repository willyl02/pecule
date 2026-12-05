# Pécule — lot 5 (Maison : Eau, Électricité, Fiscalité) : plan de construction

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** livrer la version 0.5.0 de Pécule : les pages Eau et Électricité (un seul moteur de compteur : factures,
chaîne des index, projections, en ce moment, par année, graphiques, « Saisir une facture »), la page Fiscalité à
trois onglets (taxe foncière, fiscalité locale du logement, impôt sur le revenu, avec tous les contrôles du
classeur) ; la reprise de tout l'historique des factures, avis et levées ; leurs chiffres dans la comparaison ;
trois outils de plus pour Claude ; le menu complet (plus rien « à venir »).

**Architecture:** trois modules de calcul (`compteurs`, `fiscalite`, `impot`), testés seuls sur des exemples
inventés. La base ne garde que **ce qui se saisit** (factures reçues, avis, années de déchets) ; projections,
totaux et contrôles se recalculent à chaque lecture. Comme aux lots 3 et 4, ce que le classeur fait autrement
passe par une option (`comme_le_classeur`, horizon lu dans le classeur) : les pages gardent les règles de Pécule,
la comparaison passe les options. Deux routeurs d'API, deux modules de page (Eau et Électricité partagent le leur).

**Tech Stack:** inchangée (Python ≥ 3.12, FastAPI, SQLite, openpyxl, JavaScript sans framework, ECharts embarqué,
pytest, Playwright, `mcp>=2.3`). Aucune dépendance nouvelle.

**Spec:** `docs/superpowers/specs/2026-12-04-pecule-design.md` (§ 7 Compteurs, Fiscalité, Hypothèses ; § 8 Eau et
Électricité, Fiscalité, Aide ; § 10 ; § 15 ; § 17 « historique complet pour l'eau, l'électricité et l'impôt »).
Règles de calcul : `docs/reference/compteurs.md`, `docs/reference/fiscalite.md` ; lecture du classeur :
`docs/reference/reprise.md` (Compteurs, Fiscalité).

## Global Constraints

- **Montants en centimes entiers** partout (API et connecteur compris) ; volumes et index en unités entières (m³,
  kWh) ; taux et dérives en fractions (`0.2` = 20 %) ; rapports en fractions, `None` quand le dénominateur est nul.
  Arrondi « à l'Excel », la moitié s'éloigne de zéro : `ARRONDI(x ; 2)` → centime, `ARRONDI(x ; 0)` sur des euros →
  multiple de 100 centimes (`argent.arrondir`, `argent.produit`, tâche 1).
- Interface **en français**, tutoiement ; aucune ressource chargée depuis internet ; page lisible à **375 px** sans
  débordement horizontal (grands tableaux dans `.cp-defile`). Les compteurs ne dépendent pas du sélecteur d'année
  (tout l'historique, « en ce moment » à la date du jour) ; la Fiscalité non plus.
- **Aucun nom de script ou d'adresse visé par les bloqueurs de publicité** (0.3.1) : pas de « compteur » dans une
  adresse (les listes françaises visent les scripts de compteurs de visites) — module de page
  `eau-electricite.js`, API `/api/maison/…` et `/api/fiscalite/…`.
- **Graphiques** (règles dataviz) : un seul axe des valeurs ; teintes `--serie-1` à `--serie-5` dans l'ordre fixe,
  **attachées au bloc de facture** (ordre du réglage), jamais au rang ; légende HTML dès deux séries ; info-bulle ;
  clair et sombre. Un écart non nul se signale par une icône et un mot, jamais par la couleur seule.
- **Aucune donnée personnelle dans le dépôt** : jeux d'essai inventés (Personne A / B, « … Exemple », déclarant 1 /
  2, montants plausibles), `uv run --quiet python scripts/verifier_donnees.py` avant **chaque** commit, messages de
  commit relus contre `.pecule-interdits.txt`. Le vrai classeur ne sert qu'aux vérifications de structure et de
  comparaison : n'afficher que des nombres, des types, des vrai/faux et des libellés génériques (la partie avant
  « — ») ; ne rien committer qui en vienne ; effacer les bases d'essai construites avec lui. **Jamais** : la
  constante écrite dans la formule *Fiscalité locale* G6, les références des factures déchets (G36:G59), un nom de
  fournisseur, un numéro de compteur, de contrat ou de facture.
- Catégories et sous-catégories désignées **par leur nom** : le rattachement d'un compteur suit un renommage
  (`classement.TABLES_NOMMEES`), la suppression d'une sous-catégorie rattachée est refusée
  (`referentiels._NOMMANTS`).
- Toute écriture passe par `db.transaction` et note une action (`actions.noter`) ; deux personnes, mêmes droits
  (écritures permises depuis le téléphone). Une erreur de saisie lève `ValueError` (message en français), que l'API
  rend en 400.
- **Le connecteur Claude n'écrit jamais** (connexion `mode=ro`, `PRAGMA query_only`).
- Commits en français, terminés par les lignes d'attribution de la session.

## Décisions de ce plan (à valider)

1. **Un seul moteur de compteur**, deux réglages (eau : deux factures par an, jours bornes exclues, un cadran ;
   électricité : une facture par an, bornes incluses, deux cadrans) ; Eau et Électricité sont la même page.
2. On ne saisit que des **factures reçues** ; les projections se recalculent à chaque affichage. « Saisir une
   facture » propose les dates de la prochaine facture projetée.
3. **Coût projeté de l'eau** : Pécule applique la dérive du prix **et** celle du volume (comme pour l'électricité :
   un volume projeté plus grand coûte plus cher) ; le classeur n'applique que celle du prix → option de
   comparaison. La régularisation de la facture de référence reste retirée.
4. Une facture **« exceptionnelle »** (une fuite) reste affichée telle quelle, mais n'est la référence d'aucune
   projection ni de la consommation de référence : on remonte d'un an de plus (à défaut d'une autre, elle reste la
   référence).
5. **En ce moment**, le coût sur 12 mois se prend sur le **total imprimé** de chaque facture (à défaut, le total
   calculé), pour l'eau comme pour l'électricité (le classeur : total calculé pour l'eau).
6. **Prélevé** (« payé cette année », « par année ») : dépenses − remboursements du couple (catégorie,
   sous-catégorie) rattaché au compteur (le classeur additionne tout, par nom de sous-catégorie) ; sans
   rattachement, la page invite à en choisir un.
7. **Compteur remplacé** : la case « nouveau compteur » donne un index de départ à la facture ; le **second
   cadran** part de 0 à son apparition (ou de l'index saisi).
8. **Horizon** : projections jusqu'au 31 décembre de l'année en cours + 10 (compteurs, taxe foncière, fiscalité
   locale) ; la comparaison demande l'horizon du classeur (lignes de factures, dernière année du tableau).
9. L'électricité a aussi son tableau **« Par année »** (le classeur ne l'a que pour l'eau).
10. **Déchets : une ligne par année** (tarif, abonnement, régularisation, levées). Le classeur saisit le coût du
    service, la facture et l'abonnement des levées à trois endroits (ils concordent dans le vrai classeur) : le
    contrôle « OK / ÉCART » de la facture déchets n'a plus d'objet et disparaît. Avant la première facture, le
    service coûte 0 ; après la dernière, il est projeté (simulation).
11. **Simulation** : levées moyennes des **trois dernières** années saisies (le classeur : les trois premières) ;
    **coût réel de la redevance** (« et si la TEOM… ») : celui de la dernière année facturée (le classeur : la
    dernière année du tableau, projetée) ; **part déchets** d'une année sans redevance : recalculée depuis la TEOM
    de la taxe foncière (cotisation + frais), sans constante.
12. Un avis de taxe foncière enregistré sans montant d'avis est une **projection** ; sans base, **à compléter**.
    Un avis d'impôt sans revenu imposable est **à compléter**.
13. **Comparaison** : montants, volumes, nombres, dates, statuts et contrôles ; pas les rapports (évolutions, prix
    unitaires, taux moyens, parts, couverture), qui se déduisent des montants comparés.
14. **Claude** : trois outils (`eau`, `electricite`, `fiscalite`) → 21 outils.

## Review Focus

1. **Un compteur sans facture, avec une seule, ou avec moins d'un an** : vue vide sans erreur, pas de projection
   (« il faut un an de factures pour projeter »), consommation de référence absente. → `test_sans_facture_vue_vide`,
   `test_moins_d_un_an_pas_de_projection`, `test_reference_absente_trop_peu_de_factures` (tâche 2).
2. **Un second cadran qui apparaît, un compteur remplacé, une facture du milieu supprimée** : le cadran 2 part de 0,
   l'index de départ casse la chaîne voulue, la suppression ré-enchaîne la suivante ; un index qui recule sans
   « nouveau compteur » est refusé. → `test_second_cadran_part_de_zero`, `test_nouveau_compteur_index_de_depart`,
   `test_index_qui_recule_refuse`, `test_supprimer_facture_du_milieu_rechaine` (tâches 1 et 2).
3. **Une année de taxe foncière manquante entre deux avis, un taux vide, une base non saisie** : l'année manquante
   est projetée depuis la précédente, la taxe au taux vide n'existe pas (ni cotisation ni frais), la base vide rend
   l'année « à compléter » et coupe la projection. → `test_annee_manquante_projetee`,
   `test_taux_vide_taxe_absente`, `test_base_vide_a_completer` (tâche 3).
4. **Des crédits d'impôt signés, un écart d'exactement 1 €, un avis incomplet** : 100 centimes d'écart = OK, 101 =
   écart ; les champs absents comptent 0 sans faire tomber le calcul. → `test_controle_tolere_un_euro`,
   `test_credits_signes`, `test_avis_incomplet_a_completer` (tâche 4).
5. **Une simulation déchets avec un objectif à 0, sans aucune levée saisie, ou une année à 0 levée** : pas de
   division par zéro, valeurs `None` affichées « — ». → `test_simulation_objectif_zero`,
   `test_simulation_sans_levees`, `test_levees_zero` (tâche 3).

## Structure des fichiers

```
pecule/compteurs.py                 réglages eau / électricité, saisie des factures, chaîne, projections, vue
pecule/fiscalite.py                 taxe foncière, années de déchets, fiscalité locale, simulation, TEOM
pecule/impot.py                     avis d'impôt sur le revenu, contrôles, synthèse
pecule/migrations/0005_compteurs.sql, 0006_fiscalite.sql, 0007_impot.sql
pecule/web/api_maison.py            compteurs et factures
pecule/web/api_fiscalite.py         taxe foncière, déchets, impôt
pecule/reprise/maison.py            lecture des feuilles Eau, Électricité, Taxe foncière, Fiscalité locale, Impôt
pecule/reprise/blocs.py             Bloc, Valeur, centimes, lire_cellule (déplacés de comparaison.py, réexportés)
pecule/reprise/comparaison_maison.py  les cinq blocs du lot 5
pecule/demo/maison.py               les factures, avis et levées inventés, écrits dans le classeur inventé
pecule/static/js/pages/{eau-electricite,fiscalite}.js
tests/test_{compteurs,fiscalite,impot}.py, tests/web/test_api_{maison,fiscalite}.py, tests/reprise/test_maison.py,
tests/e2e/test_pages_lot5.py
```

---

### Task 1: Compteurs — schéma, réglages, saisie des factures

**Files:**
- Create: `pecule/migrations/0005_compteurs.sql`, `pecule/compteurs.py`, `tests/test_compteurs.py`
- Modify: `pecule/argent.py`, `tests/test_argent.py`, `pecule/classement.py` (`TABLES_NOMMEES`),
  `pecule/referentiels.py` (`_NOMMANTS`), `tests/test_db.py` (version du schéma : 5)

**Interfaces:**
- Produces: `argent.arrondir(valeur: Decimal, pas: int = 1) -> int` (au multiple de `pas` le plus proche, la moitié
  s'éloigne de zéro) ; `argent.produit(montant: int, *taux: float, pas: int = 1) -> int` =
  `arrondir(Decimal(montant) × Π Decimal(str(t)), pas)`.
- Produces: table `compteurs` (`id TEXT PRIMARY KEY CHECK (id IN ('eau', 'electricite'))`, `categorie`,
  `sous_categorie` (NULL = non rattaché), `derive_prix REAL NOT NULL DEFAULT 0`, `derive_volume REAL NOT NULL
  DEFAULT 0`, `mensualite INTEGER`, `modifie_par`, `modifie_le`), avec ses deux lignes insérées par la migration ;
  table `factures` (`id INTEGER PRIMARY KEY`, `compteur TEXT NOT NULL REFERENCES compteurs(id)`, `date_facture TEXT
  NOT NULL`, `debut TEXT`, `fin TEXT NOT NULL`, `index_depart INTEGER`, `index_fin INTEGER NOT NULL`,
  `index_depart_2 INTEGER`, `index_fin_2 INTEGER`, montants `eau`, `assainissement`, `organismes`,
  `regularisation`, `abonnement`, `consommation`, `services`, `taxes`, `tva` (INTEGER, NULL = non saisi),
  `total_facture INTEGER`, `mensualite INTEGER`, `reglees INTEGER`, `exceptionnelle INTEGER NOT NULL DEFAULT 0`,
  `commentaire TEXT NOT NULL DEFAULT ''`, `cree_par`, `cree_le`, `modifie_par`, `modifie_le`,
  `UNIQUE (compteur, fin)`).
- Produces: `compteurs.Reglage` (dataclass gelée) et `compteurs.REGLAGES: dict[str, Reglage]` :

  | champ | eau | electricite |
  |---|---|---|
  | `nom`, `unite` | « Eau », « m³ » | « Électricité », « kWh » |
  | `factures_par_an` | 2 | 1 |
  | `bornes_incluses` | False (jours = fin − début) | True (début = fin précédente + 1 j ; jours = fin − début + 1) |
  | `cadrans` | 1 | 2 |
  | `blocs` (clé → libellé, dans l'ordre) | eau « Eau », assainissement « Assainissement », organismes « Organismes publics », regularisation « Régularisation » | abonnement « Abonnement », consommation « Consommation », services « Services », taxes « Taxes », tva « TVA » |
  | `bloc_hors_reference` | `"regularisation"` | None |
  | `annees_de_reference` | 2 | 3 |
  | `mensualite_par_facture` | True (Q) | False (mensualité du compteur, « réglées » par facture) |
  | `cout_du_classeur` | `"total_calcule"` | `"total_facture"` |
  | `derive_volume_sur_le_cout_classeur` | False | True |
  | `lignes_du_classeur`, `sous_categorie_du_classeur` | 29, « Eau » | 18, « Électricité » |

- Produces: `lire_compteur(conn, compteur: str) -> dict` (la ligne de `compteurs` + `"reglage"`) ;
  `regler(conn, personne_id, compteur, *, derive_prix: float, derive_volume: float, mensualite: int | None,
  categorie: str | None, sous_categorie: str | None) -> None` (couple inconnu du référentiel refusé ; action
  « réglages du compteur ») ; `lister_factures(conn, compteur) -> list[dict]` (`ORDER BY fin`) ;
  `enregistrer_facture(conn, personne_id, compteur, *, id: int | None, date_facture: str, fin: str, index_fin: int,
  debut: str | None = None, index_depart: int | None = None, index_fin_2: int | None = None, index_depart_2: int |
  None = None, montants: dict[str, int | None], total_facture: int | None = None, mensualite: int | None = None,
  reglees: int | None = None, exceptionnelle: bool = False, commentaire: str = "") -> int` ;
  `supprimer_facture(conn, personne_id, compteur, id: int) -> None`. Actions « facture d'eau » / « facture
  d'électricité » (détail : « du JJ/MM/AAAA », sans montant).
- Validation (`ValueError`, dans cet ordre) : compteur inconnu → « Compteur inconnu. » ; clé de `montants` hors du
  réglage, ou cadran 2 pour l'eau → refus ; aucun montant → « Saisis au moins un montant de la facture. » ; une autre
  facture finit déjà ce jour → « Une facture finit déjà le JJ/MM/AAAA. » ; début connu (saisi, ou fin de la
  facture précédente) et `fin` ≤ début → « La fin de période doit suivre son début. » ; index de début (départ
  saisi, sinon fin de la précédente) > `index_fin`, ou même chose sur le cadran 2 → « L'index de fin (N) est plus
  petit que l'index de début (M) : coche « nouveau compteur » s'il a été changé. » ; la facture suivante, sans
  index de départ propre, partirait d'un index plus grand que son index de fin → « La facture du JJ/MM/AAAA
  partirait d'un index plus grand que son index de fin. ».
- `classement.TABLES_NOMMEES` += `("compteurs", "categorie", "sous_categorie")` ; `referentiels._NOMMANTS` +=
  `("compteurs", "compteur")`.

- [ ] **Step 1: Tests** — `tests/test_argent.py` : `test_arrondir_au_pas` (`arrondir(Decimal("2.5"))` = 3,
  `arrondir(Decimal("-2.5"))` = −3, `arrondir(Decimal(12350), 100)` = 12400, `arrondir(Decimal(12349), 100)` =
  12300), `test_produit` (`produit(200000, 0.2, pas=100)` = 40000 ; `produit(23500, 1.03)` = 24205 ;
  `produit(1000, 1.05, 1.1)` = 1155). `tests/test_compteurs.py` (exemple inventé de `compteurs.md` : eau, première
  facture du 15/09/2025, du 01/03/2025 au 31/08/2025, index 1 200 → 1 260, eau 12 000 + assainissement 9 000 +
  organismes 2 500, total 23 500) : `test_deux_compteurs_crees_par_la_migration`, `test_enregistrer_facture_eau`
  (relue par `lister_factures`, action notée), `test_aucun_montant_refuse`, `test_fin_en_double_refusee`,
  `test_fin_avant_debut_refusee`, `test_index_qui_recule_refuse` (seconde facture à index fin 1 250 : refusée ;
  avec `index_depart=0` : acceptée), `test_modifier_qui_casse_la_suivante_refuse` (relever l'index fin de la
  première au-dessus de l'index fin de la seconde → refusé), `test_cadran_2_refuse_pour_l_eau`, `test_bloc_inconnu_refuse`, `test_regler_compteur` (dérives,
  mensualité, couple Logement / Électricité ; couple inconnu refusé), `test_renommer_suit_le_compteur`,
  `test_supprimer_sous_categorie_d_un_compteur_refusee`.
- [ ] **Step 2:** `uv run --quiet pytest -q tests/test_argent.py tests/test_compteurs.py` → FAIL (`arrondir`,
  module `compteurs` absents).
- [ ] **Step 3: Écrire** la migration, `argent.arrondir` / `argent.produit`, la partie saisie de
  `pecule/compteurs.py`, les ajouts à `classement` et `referentiels` ; `tests/test_db.py` attend la version 5.
- [ ] **Step 4:** `uv run --quiet pytest -q tests/test_argent.py tests/test_compteurs.py tests/test_db.py
  tests/test_classement.py tests/test_referentiels.py` → PASS.
- [ ] **Step 5: Commit** `git commit -m "Compteurs : réglages eau et électricité, saisie des factures"`.

---

### Task 2: Compteurs — chaîne, projections, en ce moment, par année

**Files:**
- Modify: `pecule/compteurs.py`, `tests/test_compteurs.py`

**Interfaces:**
- Consumes: tâche 1 (`REGLAGES`, `lister_factures`, `lire_compteur`, `argent.produit`, `argent.arrondir`) ;
  `echeancier.plus_mois(d, n)` (même jour n mois plus tard, ramené au dernier jour du mois : EDATE).
- Produces: `factures(conn, compteur, *, jusqu_a: date | None = None, lignes: int | None = None,
  comme_le_classeur: bool = False) -> list[dict]` — les factures reçues enchaînées puis les projetées, chacune
  `{"id", "date_facture", "debut", "fin", "jours", "index_debut", "index_fin", "index_debut_2", "index_fin_2",
  "volume", "par_jour", "montants": {bloc: int | None}, "total_calcule", "total_facture", "ecart",
  "prix_unitaire", "mensualite", "reglees", "solde", "statut", "exceptionnelle", "a_completer", "commentaire"}`.
  Projections tant que `date_facture ≤ jusqu_a` (ou jusqu'à `lignes` factures en tout) ; ni l'un ni l'autre : aucune.
- Produces: `paye(conn, compteur, annee: int, *, comme_le_classeur: bool = False) -> int | None` — Σ dépenses −
  Σ revenus du couple rattaché sur l'année (None sans rattachement) ; `comme_le_classeur` : Σ des montants des
  lignes dont la sous-catégorie s'appelle `sous_categorie_du_classeur`, tous types.
- Produces: `vue(conn, compteur, aujourd_hui: date, *, jusqu_a: date | None = None, lignes: int | None = None,
  comme_le_classeur: bool = False) -> dict` (défaut `jusqu_a` = 31/12/(année du jour + 10)) :
  `{"compteur": {"id", "nom", "unite", "blocs": [{"cle", "libelle"}], "factures_par_an", "cadrans",
  "mensualite_par_facture", "categorie", "sous_categorie"},
  "en_ce_moment": {"reelles", "volume", "cout", "prix_moyen", "cout_par_mois", "mensualite", "paye", "annee",
  "dernier_releve", "dernier_index"},
  "hypotheses": {"derive_prix", "derive_volume", "mensualite", "consommation_reference", "prix_reference"},
  "factures": [...], "totaux_reels": {"volume", "total_calcule", "total_facture", "ecart", "reglees",
  "prix_unitaire"},
  "par_annee": {"lignes": [{"annee", "volume", "facture", "prix_unitaire", "cout_par_mois", "evolution",
  "preleve", "ecart", "statut"}], "reel": {"volume", "facture", "preleve"}, "projection": {…}},
  "composition": [{"annee", "montants": {bloc: int}}], "rythme": [{"fin", "par_jour", "statut"}],
  "prochaine": {"date_facture", "debut", "fin"} | None}`.

Règles (`compteurs.md`) :
- **Chaîne** : début = fin de la facture précédente (+ 1 jour si `bornes_incluses`) ; la première prend son `debut`
  (vide → `a_completer`). Index de début = `index_depart` s'il est saisi, sinon index fin de la précédente (la
  première sans départ → `a_completer`, volume None). Cadran 2 : `index_depart_2`, sinon index fin 2 de la
  précédente, sinon 0 ; un cadran vide compte 0. Réelle : volume = (fin − début) + (fin 2 − début 2) ; total
  calculé = Σ des montants saisis ; écart = total calculé − total imprimé (None sans total imprimé) ; solde
  (électricité) = total imprimé − réglées ; `prix_unitaire` = total calculé / volume, `par_jour` = volume / jours
  (None sur dénominateur nul) ; statut `réel`.
- **Projection** : la référence d'une facture projetée est celle `factures_par_an` rangs plus haut (projetée
  comprise) ; si c'est une réelle exceptionnelle, on remonte d'autant, à défaut on la garde. `date_facture` et `fin`
  = celles de la référence + 12 mois (`plus_mois`) ; volume = `arrondir(volume_ref × (1 + dv))` ; total calculé =
  `produit(total_ref − (montant hors référence de la réf. ou 0), 1 + dp, 1 + dv)` (`comme_le_classeur` et
  `derive_volume_sur_le_cout_classeur` faux : sans `1 + dv`) ; ni index, ni montants, ni total imprimé ; statut
  `projection`. Pas de référence (moins de `factures_par_an` factures) : aucune projection.
- **En ce moment** (n = factures reçues, f = `factures_par_an`) : `volume` = Σ des f dernières (None si n < f) ;
  `cout` = Σ de leur total imprimé, à défaut calculé (`comme_le_classeur` : le champ `cout_du_classeur`) ;
  `prix_moyen` = cout / volume ; `cout_par_mois` = `diviser(cout, 12)` ; `mensualite` = celle de la dernière reçue
  (eau) ou du compteur (électricité) ; `paye` = `paye(…, aujourd_hui.year)` ; `dernier_releve`, `dernier_index` =
  fin et index fin (cadran principal) de la dernière reçue.
- **Hypothèses** : `consommation_reference` = `arrondir(Σ volume des a × f dernières reçues non exceptionnelles
  (toutes si comme_le_classeur) / a)` (a = `annees_de_reference`), None s'il en manque ; `prix_reference` = Σ coût /
  Σ volume sur les mêmes.
- **Par année** (de l'année de la première facture à celle de la dernière) : volume et facturé (Σ total calculé)
  des factures datées dans l'année ; `cout_par_mois` = `diviser(facture, 12)` ; `evolution` = facture / facture
  précédente − 1 ; `preleve` = `paye` (None si 0) ; statut `projection` si une facture de l'année est projetée,
  sinon `réel`, None si facturé = 0 ; `ecart` = facturé − prélevé seulement si statut `réel`, facturé ≠ 0 et
  prélevé non None. `reel` / `projection` : sommes des lignes de ce statut (prélevé None si 0).
- `composition` : montants par bloc des factures **reçues**, par année ; `rythme` : `par_jour` de chaque facture ;
  `prochaine` : dates de la première projetée, sinon (moins d'un an) début enchaîné et fin = dernière fin + 12 / f
  mois, date de facture None ; aucune facture → None.

- [ ] **Step 1: Tests** (factures inventées ; eau : cinq factures semestrielles 2024-2026 dont une régularisation de
  −1 000 sur la quatrième ; électricité : trois factures annuelles, cadran 2 apparu sur la deuxième) :
  `test_chaine_des_index` (index de début = fin précédente, jours bornes exclues pour l'eau),
  `test_exemple_eau_compteurs_md` (60 m³, 183 jours, total 23 500, `prix_unitaire` ≈ 391,67 c/m³),
  `test_exemple_electricite_compteurs_md` (10 000 → 13 500 et cadran 2 0 → 600 : 4 100 kWh ; total imprimé 102 500 ;
  réglées 96 000 → solde 6 500 ; jours bornes incluses), `test_second_cadran_part_de_zero`,
  `test_nouveau_compteur_index_de_depart`, `test_supprimer_facture_du_milieu_rechaine`,
  `test_projection_meme_periode_annee_precedente` (dates + 12 mois ; 31/08 reste 31/08 ; régularisation retirée ;
  dérives 3 % et 2 % : volume et total attendus calculés à la main), `test_projection_eau_comme_le_classeur` (sans
  la dérive du volume sur le coût), `test_exceptionnelle_sautee_comme_reference`,
  `test_exceptionnelle_seule_reference_gardee`, `test_horizon_en_lignes` (`lignes=29` → 29 factures),
  `test_moins_d_un_an_pas_de_projection` (une seule facture d'eau : aucune projetée, `prochaine` enchaînée),
  `test_sans_facture_vue_vide` (tout None ou vide, aucune erreur), `test_en_ce_moment_eau` (deux dernières, coût
  sur le total imprimé ; `comme_le_classeur` : total calculé), `test_en_ce_moment_electricite`,
  `test_reference_absente_trop_peu_de_factures` (eau à trois factures : None), `test_reference_saute_exceptionnelle`,
  `test_paye_par_couple_rembourse_deduit` (dépense 9 000 et remboursement 1 000 → 8 000 ; `comme_le_classeur` :
  10 000), `test_paye_sans_rattachement_none`, `test_par_annee` (statuts, écart seulement sur l'année réelle avec
  prélevé, totaux réel et projection), `test_composition_factures_recues_seulement`.
- [ ] **Step 2:** `uv run --quiet pytest -q tests/test_compteurs.py` → FAIL (`factures`, `vue` absents).
- [ ] **Step 3: Écrire** `factures`, `paye`, `vue` dans `pecule/compteurs.py`.
- [ ] **Step 4:** `uv run --quiet pytest -q tests/test_compteurs.py` → PASS.
- [ ] **Step 5: Commit** `git commit -m "Compteurs : chaîne des index, projections, en ce moment, par année"`.

---

### Task 3: Taxe foncière et fiscalité locale

**Files:**
- Create: `pecule/migrations/0006_fiscalite.sql`, `pecule/fiscalite.py`, `tests/test_fiscalite.py`
- Modify: `tests/test_db.py` (version 6)

**Interfaces:**
- Consumes: `argent.produit`, `argent.arrondir`, `argent.diviser` ; hypothèses `frais_gestion_tf_gemapi` (R5),
  `frais_gestion_teom` (R6), `frais_gestion_tse` (R7), `revalorisation_bases` (R8) — absentes : 0, signalées.
- Produces: tables `taxe_fonciere` (`annee INTEGER PRIMARY KEY`, `base INTEGER` (centimes, NULL = à compléter),
  `taux_commune`, `taux_interco`, `taux_teom`, `taux_tse`, `taux_gemapi` (REAL, NULL = taxe non appliquée), `avis
  INTEGER`, `modifie_par`, `modifie_le`) et `dechets` (`annee INTEGER PRIMARY KEY`, `tarif`, `abonnement`,
  `regularisation`, `levees` (INTEGER, NULL = non saisi), `modifie_par`, `modifie_le`).
- Produces: `COLLECTIVITES = {"commune": "Commune", "interco": "Intercommunalité", "teom": "Ordures ménagères
  (TEOM)", "tse": "Taxe spéciale d'équipement", "gemapi": "GEMAPI"}` ; hypothèses de la simulation
  `HYPOTHESES_DECHETS = {"dechets_forfait_levees": "Levées incluses dans l'abonnement", "dechets_prix_levee": "Prix
  d'une levée supplémentaire (€)", "dechets_objectif_levees": "Objectif de levées par an", "dechets_tarif": "Tarif
  d'abonnement retenu pour l'avenir (€)", "teom_taux_avant": "Taux de TEOM avant sa suppression"}` (lues dans la
  table `hypotheses`, euros convertis par `en_centimes`).
- Produces: `enregistrer_taxe_fonciere(conn, personne_id, *, annee: int, base: int | None, taux: dict[str, float |
  None], avis: int | None) -> None` (remplace l'année ; action « avis de taxe foncière ») ;
  `supprimer_taxe_fonciere(conn, personne_id, annee: int)` ; `enregistrer_dechets(conn, personne_id, *, annee: int,
  tarif: int | None, abonnement: int | None, regularisation: int | None, levees: int | None) -> None` (tout vide
  refusé ; levées négatives refusées) ; `supprimer_dechets(conn, personne_id, annee: int)`.
- Produces: `taxe_fonciere(conn, aujourd_hui: date, *, jusqu_a: int | None = None) -> dict` :
  `{"annees": [{"annee", "base", "evolution_base", "taux": {c: float | None}, "cotisations": {c: int | None},
  "total_cotisations", "frais", "total", "avis", "ecart", "evolution_total", "statut", "saisie"}],
  "collectivites": [{"cle", "libelle", "utilisee"}], "hypotheses_manquantes": [cle]}` — années de la première
  saisie à `max(jusqu_a, dernière saisie)` (défaut année du jour + 10) ; aucune saisie → `annees` vide.
- Produces: `fiscalite_locale(conn, aujourd_hui: date, *, jusqu_a: int | None = None, comme_le_classeur: bool =
  False) -> dict` : `{"annees": [{"annee", "taxe_fonciere", "dechets", "total", "evolution", "cout_par_mois",
  "part_dechets", "statut"}], "evolution": {"euros", "part", "par_mois"}, "factures": [{"annee", "tarif",
  "abonnement", "regularisation", "total"}], "levees": [{"annee", "levees", "forfait", "supplementaires",
  "cout_supplementaires", "abonnement", "cout_reel", "cout_par_levee", "intervalle"}], "simulation": {"forfait",
  "prix", "objectif", "tarif", "annees_moyenne", "levees_moyennes", "ecart_objectif", "economie", "cout_projete",
  "cout_marginal", "frequence"}, "teom": {"annee_base", "base", "taux", "cotisation", "frais", "theorique",
  "reel", "ecart"}, "hypotheses_manquantes": [cle]}`.

Règles (`fiscalite.md` § 1 et § 2) :
- **Taxe foncière** : cotisation = `produit(base, taux, pas=100)`, None si le taux ou la base est vide ; total des
  cotisations = Σ des non vides ; frais = `arrondir(R5 × (commune + interco + gemapi) + R6 × teom + R7 × tse, 100)`
  (vides = 0) ; total = cotisations + frais ; écart = total − avis (None sans avis) ; statut : base vide → `à
  compléter`, avis vide → `projection`, sinon `réel` ; année non saisie → base = `produit(base précédente, 1 + R8,
  pas=100)` (None si la précédente est vide), taux de la précédente (vides compris), statut `projection`,
  `saisie` faux. `utilisee` : la collectivité a un taux dans au moins une année.
- **Service déchets d'une année** : abonnement + régularisation de sa ligne si l'un des deux est saisi ; sinon 0
  avant la première année facturée (ou sans aucune) ; sinon `simulation.cout_projete`.
- **Coût du logement** (années de la taxe foncière) : `taxe_fonciere` = total de l'année ; total = TF + déchets
  (None si les deux sont vides ou nuls) ; `cout_par_mois` = `diviser(total, 12)` ; `part_dechets` = déchets /
  total, et quand les déchets valent 0 : (cotisation TEOM + `produit(cotisation TEOM, R6, pas=100)`) / total ;
  statut = celui de la taxe foncière. `evolution` : dernier total non vide − premier (euros, part, `diviser(…, 12)`).
- **Levées** (années avec levées saisies) : forfait = hypothèse ; supplémentaires = `max(0, levées − forfait)` ;
  coût = supplémentaires × prix ; abonnement = celui de la ligne ; coût réel = abonnement + coût ;
  `cout_par_levee` = coût réel / levées, `intervalle` = 365 / levées (None si 0 levée).
- **Simulation** : `annees_moyenne` = les trois dernières années aux levées saisies (`comme_le_classeur` : les trois
  premières) ; `levees_moyennes` = leur moyenne (None sans année) ; `ecart_objectif` = moyenne − objectif ;
  `economie` = `arrondir(max(0, écart) × prix)` calculé en `Decimal` exact ; `cout_projete` = tarif + `max(0,
  dernières levées saisies − forfait)` × prix (None sans tarif) ; `cout_marginal` = prix ; `frequence` = 365 /
  objectif (None si 0 ou absent).
- **TEOM** : base de la dernière année saisie qui a un avis et une base ; cotisation = `produit(base, taux, pas=100)` ;
  frais = `produit(cotisation, R6, pas=100)` ; théorique = somme ; réel = service déchets de la dernière année
  facturée (`comme_le_classeur` : de la dernière année du tableau) ; écart = réel − théorique ; None dès qu'il
  manque la base ou le taux.

- [ ] **Step 1: Tests** (exemple inventé de `fiscalite.md` : base 200 000, commune 20 %, interco 5 % → 40 000 +
  10 000 ; R5 = 3 % → frais 1 500 ; total 51 500 ; et trois années de déchets 2024-2026 aux levées 30, 26, 22, forfait
  24, prix 500, tarif 15 000) : `test_exemple_taxe_fonciere`, `test_ecart_avec_l_avis`,
  `test_annee_manquante_projetee` (2024 et 2026 saisies, 2025 projetée depuis 2024 : base revalorisée de R8,
  taux reconduits), `test_projection_jusqu_a`, `test_taux_vide_taxe_absente` (TEOM vide : ni cotisation ni frais
  TEOM, `utilisee` faux), `test_base_vide_a_completer` (statut, total None, l'année suivante non saisie a une base
  None), `test_hypothese_absente_signalee`, `test_service_dechets_avant_pendant_apres`,
  `test_part_dechets_par_la_teom` (année sans redevance), `test_cout_du_logement` (total, coût par mois, statut,
  évolution depuis la première année), `test_levees` (supplémentaires, coût réel, intervalle),
  `test_levees_zero`, `test_simulation_trois_dernieres_annees` (et `comme_le_classeur` : trois premières),
  `test_simulation_objectif_zero`, `test_simulation_sans_levees`, `test_teom_theorique`
  (`comme_le_classeur` : réel de la dernière année du tableau), `test_dechets_vides_refuses`.
- [ ] **Step 2:** `uv run --quiet pytest -q tests/test_fiscalite.py` → FAIL (module absent).
- [ ] **Step 3: Écrire** la migration et `pecule/fiscalite.py` ; `tests/test_db.py` attend la version 6.
- [ ] **Step 4:** `uv run --quiet pytest -q tests/test_fiscalite.py tests/test_db.py` → PASS.
- [ ] **Step 5: Commit** `git commit -m "Fiscalité : taxe foncière, coût du logement, déchets, simulation, TEOM"`.

---

### Task 4: Impôt sur le revenu

**Files:**
- Create: `pecule/migrations/0007_impot.sql`, `pecule/impot.py`, `tests/test_impot.py`
- Modify: `tests/test_db.py` (version 7)

**Interfaces:**
- Produces: table `impot_revenu` (`annee INTEGER PRIMARY KEY`, `avis_en INTEGER`, `parts REAL`, `taux_marginal
  REAL`, montants INTEGER (centimes, NULL = non saisi) `salaires_1`, `salaires_2`, `revenu_imposable`,
  `revenu_fiscal`, `impot_net`, `solde`, `heures_sup_1`, `heures_sup_2`, `prime_partage`, `bareme`, `decote`,
  `reduction`, `reprise_avance`, `credit_garde`, `credit_modernisation`, `retenue_source`, `avance_reprise`,
  `garde_depenses`, `garde_retenu`, `modifie_par`, `modifie_le`).
- Produces: `MONTANTS: tuple[str, ...]` (les 20 champs montants ci-dessus, dans l'ordre), `NOMBRES = ("avis_en",
  "parts", "taux_marginal")` ; `enregistrer_avis(conn, personne_id, *, annee: int, **champs) -> None` (remplace
  l'année ; champ inconnu refusé ; `avis_en` vide → année + 1 ; action « avis d'impôt sur le revenu ») ;
  `supprimer_avis(conn, personne_id, annee: int)`.
- Produces: `calculer(conn) -> dict` :
  `{"annees": [{"annee", "avis_en", "parts", "salaires_1", "salaires_2", "total_brut", "revenu_imposable",
  "revenu_fiscal", "impot_net", "taux_moyen", "taux_marginal", "solde", "statut",
  "rfr": {"ecart", "heures_sup_1", "heures_sup_2", "prime_partage", "exonere", "controle"},
  "bareme": {"bareme", "decote", "reduction", "reprise_avance", "credit_garde", "credit_modernisation",
  "impot_net", "controle"},
  "source": {"impot_net", "retenue_source", "avance_reprise", "solde_recalcule", "solde", "controle",
  "couverture"},
  "garde": {"depenses", "retenu", "plafond_atteint", "credit", "au_dela"},
  "heures_sup": {"exonere", "taux_marginal", "economie", "part"}}],
  "evolution": {champ: {"premiere", "derniere", "ecart", "part"}} (salaires_1, salaires_2, total_brut,
  revenu_imposable, revenu_fiscal, impot_net),
  "totaux": {"bareme": {les sept montants}, "garde": {"depenses", "retenu", "credit", "au_dela"},
  "heures_sup": {"exonere", "economie"}},
  "synthese": {"evolution_revenu", "evolution_impot", "rapport", "taux_moyen_premiere", "taux_moyen_derniere",
  "impot_cumule", "retenue_cumulee", "credits_garde_cumules", "exoneres_cumules", "economie_cumulee",
  "annees_saisies", "annees_remboursees", "solde_moyen"}}` — années par ordre croissant.
- Un contrôle vaut `{"ok": bool, "ecart": int}` (`ok` si `|ecart| ≤ 100`) ou None.

Règles (`fiscalite.md` § 3 ; un champ vide compte 0 dans une somme, comme `N()`) : total brut = salaires 1 + 2
(None si les deux sont vides) ; taux moyen = impôt net / revenu imposable ; statut : revenu imposable vide → `à
compléter`, solde > 0 → `à payer`, < 0 → `remboursé`, sinon `soldé`. **RFR** : écart = revenu fiscal − revenu
imposable (None si revenu fiscal vide ou nul) ; exonéré = HS 1 + HS 2 + prime (None si revenu imposable vide) ;
contrôle sur écart − exonéré. **Barème** : contrôle sur Σ des six montants signés − impôt net (None sans impôt
net). **Source** : solde recalculé = impôt net − retenue + avance reprise ; contrôle sur recalculé − solde (None
sans impôt net) ; couverture = retenue / impôt net. **Garde** : `plafond_atteint` = retenu < dépenses (None si
dépenses vides ou nulles) ; crédit = −(crédit frais de garde ou 0) ; au-delà = `max(0, dépenses − retenu)` (None si
dépenses vides ou nulles). **Heures sup** : économie = `produit(exonéré, taux marginal)` (None sans taux) ; part =
exonéré / revenu fiscal. **Totaux** : sommes ; `totaux.heures_sup.economie` et `synthese.economie_cumulee` =
`arrondir` de la somme **exacte** des `exonéré × taux` (le classeur additionne avant d'arrondir).
**Synthèse** : évolutions = dernière valeur non vide / première − 1 ; rapport = évolution de l'impôt / évolution du
revenu ; taux moyens de la première et de la dernière année ; cumuls ; `annees_saisies` = revenu imposable saisi ;
`annees_remboursees` = statut `remboursé` ; `solde_moyen` = `diviser(Σ soldes, nombre de soldes saisis)`.

- [ ] **Step 1: Tests** (exemple inventé : revenu imposable 4 000 000, impôt net 240 000 → taux 6 % ; retenue
  270 000 → solde recalculé −30 000, couverture 1,125 ; barème 300 000, décote −20 000, crédit garde −40 000) :
  `test_exemple_fiscalite_md`, `test_statuts` (à payer, remboursé, soldé), `test_avis_incomplet_a_completer`
  (seulement les salaires : statut, contrôles None, aucune erreur), `test_controle_tolere_un_euro` (écart 100 →
  OK, 101 → écart, −101 → écart), `test_credits_signes` (barème − décote − crédit = impôt net : OK ; crédit saisi
  positif par erreur : écart), `test_rfr_heures_sup_et_prime`, `test_garde_plafond_et_credit_positif`,
  `test_economie_heures_sup_somme_exacte` (deux années dont les arrondis séparés différeraient d'un centime),
  `test_synthese`, `test_avis_en_par_defaut`, `test_champ_inconnu_refuse`.
- [ ] **Step 2:** `uv run --quiet pytest -q tests/test_impot.py` → FAIL (module absent).
- [ ] **Step 3: Écrire** la migration et `pecule/impot.py` ; `tests/test_db.py` attend la version 7.
- [ ] **Step 4:** `uv run --quiet pytest -q tests/test_impot.py tests/test_db.py` → PASS.
- [ ] **Step 5: Commit** `git commit -m "Impôt sur le revenu : avis, contrôles, synthèse des années"`.

---

### Task 5: API — compteurs et fiscalité

**Files:**
- Create: `pecule/web/api_maison.py`, `pecule/web/api_fiscalite.py`, `tests/web/test_api_maison.py`,
  `tests/web/test_api_fiscalite.py`
- Modify: `pecule/web/app.py` (inclure les deux routeurs sous `/api`)

**Interfaces:**
- Consumes: tâches 1 à 4.
- Produces (sous `/api`, routeurs protégés par `personne` comme `api_epargne`) :
  - `GET /maison/{compteur}` → `compteurs.vue(c, compteur, date.today())` + `"sous_categories": [{"categorie",
    "sous_categorie"}]` (couples de dépense du référentiel, pour le rattachement) ; compteur inconnu → 404.
  - `PUT /maison/{compteur}/reglages` (`derive_prix`, `derive_volume`, `mensualite`, `categorie`,
    `sous_categorie`) ; `POST /maison/{compteur}/factures` → `{"id"}` ; `PUT /maison/{compteur}/factures/{id}` ;
    `DELETE /maison/{compteur}/factures/{id}`. Corps facture : les arguments d'`enregistrer_facture` (montants en
    objet `montants`).
  - `GET /fiscalite/taxe-fonciere` → `fiscalite.taxe_fonciere(c, date.today())` ; `PUT
    /fiscalite/taxe-fonciere/{annee}` (`base`, `taux` (objet), `avis`) ; `DELETE /fiscalite/taxe-fonciere/{annee}`.
  - `GET /fiscalite/locale` → `fiscalite.fiscalite_locale(c, date.today())` + `"hypotheses": {cle: {"libelle",
    "valeur"}}` (les cinq de la simulation) ; `PUT /fiscalite/dechets/{annee}` ; `DELETE /fiscalite/dechets/{annee}`.
  - `GET /fiscalite/impot` → `impot.calculer(c)` ; `PUT /fiscalite/impot/{annee}` (champs de `MONTANTS` et
    `NOMBRES`, tous facultatifs) ; `DELETE /fiscalite/impot/{annee}`.
  - Les hypothèses de la simulation passent par l'API existante (`POST /api/hypotheses`).
  - `ValueError` → 400 avec le message (même gestion qu'`api_epargne`).

- [ ] **Step 1: Tests** : `test_lire_un_compteur` (clés de la vue, `sous_categories`), `test_compteur_inconnu_404`,
  `test_saisir_modifier_supprimer_une_facture` (statut 200, relue dans la vue, action notée avec la personne),
  `test_facture_refusee_400` (aucun montant : message), `test_regler_un_compteur`,
  `test_taxe_fonciere_saisie_et_lecture`, `test_dechets_saisie_et_simulation` (hypothèses lues dans la réponse),
  `test_impot_saisie_et_lecture`, `test_impot_champ_inconnu_400`, `test_ecriture_depuis_le_telephone`
  (comme les autres routeurs : permise).
- [ ] **Step 2:** `uv run --quiet pytest -q tests/web/test_api_maison.py tests/web/test_api_fiscalite.py` → FAIL
  (404 sur toutes les routes).
- [ ] **Step 3: Écrire** les deux routeurs et les inclure dans `app.py`.
- [ ] **Step 4:** `uv run --quiet pytest -q tests/web` → PASS.
- [ ] **Step 5: Commit** `git commit -m "API des compteurs et de la fiscalité"`.

---

### Task 6: Reprise — factures, avis, déchets ; le classeur inventé

**Files:**
- Create: `pecule/reprise/maison.py`, `pecule/demo/maison.py`, `tests/reprise/test_maison.py`
- Modify: `pecule/reprise/classeur.py` (`DonneesClasseur`, `lire`), `pecule/reprise/appliquer.py` (`ENTITES`,
  `TABLES_REMPLACEES`, `_ecrire_lot5`), `pecule/static/js/pages/reglages-reprise.js` (libellés des entités),
  `pecule/demo/foyer.py` (`FoyerFictif.maison`), `pecule/demo/classeur.py` (`fabriquer` écrit les feuilles du
  lot 5), `tests/reprise/test_appliquer.py`

**Interfaces:**
- Consumes: `classeur._Lecteur` (`brute`, `texte`, `date`, `montant`, `entier`, `signaler`), `ouvrir(chemin,
  formules=True)` (valeurs et formules), `HYPOTHESES_PARAMETRES` ; tables des tâches 1, 3 et 4.
- Produces: `DonneesClasseur` += `compteurs: dict[str, dict]` (`{"derive_prix", "derive_volume", "mensualite",
  "categorie", "sous_categorie"}`), `factures: list[dict]` (clé `compteur` + les colonnes de `factures`),
  `taxe_fonciere`, `dechets`, `impot_revenu: list[dict]` (colonnes des tables) ; les cinq hypothèses de la
  simulation s'ajoutent à `d.hypotheses`.
- Produces: `maison.annee(v) -> int | None` (entier, flottant entier ou texte de quatre chiffres : les années de
  *Taxe foncière*, *Fiscalité locale* et *Impôt sur le revenu* sont du texte dans le vrai classeur) ;
  `maison.lire_compteurs(wb, d, lecteur) -> None` ; `maison.lire_fiscalite(wb, wf, d, lecteur) -> None`, appelées
  par `classeur.lire`.
- Produces: `appliquer.ENTITES` += `"factures", "taxe_fonciere", "dechets", "impot_revenu"` ;
  `TABLES_REMPLACEES` += les mêmes (les deux lignes de `compteurs` restent, leurs réglages sont remplacés) ;
  `_ecrire_lot5(conn, d, quand)` appelée à la fin de `_ecrire`.
- Produces: `demo.maison.MAISON: dict` (`compteurs`, `factures_eau`, `factures_electricite`, `taxe_fonciere`,
  `dechets`, `simulation`, `impot`) et `demo.maison.ecrire_feuilles(feuilles: dict, maison: dict) -> None` (cellules
  **de saisie** seulement, aux adresses que lit la reprise ; années de TF, FL et IR écrites en texte).

Règles de lecture (`reprise.md`, Compteurs et Fiscalité) :
- **Eau** (lignes 14-42) : réelle = au moins un montant en I:L ; A date, C fin, F index fin, I à L, N total imprimé,
  Q mensualité ; première réelle seulement : B début, E index début (vides → signalés « à compléter dans Pécule »).
  Une réelle sans fin ou sans index fin est écartée et signalée. A10, B10 dérives.
- **Électricité** (lignes 14-31) : réelle = au moins un montant en K:O ; A, C, F, H (cadran 2, vide avant son
  apparition), K à O, Q, T réglées ; première : B, E, G. A10, B10 dérives, C10 mensualité en cours.
- Rattachement : la première sous-catégorie du référentiel repris nommée « Eau » (« Électricité ») avec sa
  catégorie ; aucune → non rattaché, signalé.
- **Taxe foncière** (lignes 5-29) : années dont la base B est une **valeur** dans le classeur des formules ; A, B,
  D, F, H, J, L (taux ; vide = taxe non appliquée), Q avis.
- **Fiscalité locale** : A36:D59 → `tarif`, `abonnement`, `regularisation` ; A64:B87 → `levees` (et F64:F87
  abonnement des levées) ; C6:C30 **valeurs** (coût du service). Une seule ligne `dechets` par année : une valeur
  C non nulle sans facture devient l'abonnement (signalé) ; C ≠ abonnement + régularisation, ou F ≠ abonnement →
  signalé, la facture l'emporte ; C = 0 sans facture → rien. **G36:G59 n'est jamais lu.** B92:B95 et B105 →
  hypothèses de la simulation (euros pour le prix et le tarif ; fraction pour le taux), avec leur libellé
  générique et le commentaire « repris du classeur ».
- **Impôt** : lignes 6-34 où G est une valeur ; historique B, C, D, E, G, H, I, K, L ; puis, à la même position k
  (ligne 6 + k) : E, F, G de la ligne 40 + k ; B à G de la ligne 73 + k ; C, D de la ligne 107 + k ; B, C de la
  ligne 140 + k. Déclarants « 1 » et « 2 », aucun nom.

- [ ] **Step 1: Tests** — données de `demo.maison` (inventées : eau 2024-2026 deux factures par an et index
  1 200 → …, électricité 2022-2026 avec le cadran 2 dès 2024, taxe foncière 2022-2026 avec la TEOM en 2022-2023 puis la
  redevance, déchets 2024-2026, impôt sur les revenus 2021-2025) : `test_annee_texte_ou_nombre`,
  `test_lire_factures_eau` (réelles seulement, chaîne, première avec début et index), `test_debut_vide_signale`,
  `test_lire_factures_electricite_second_cadran`, `test_reglages_et_rattachement`,
  `test_sans_sous_categorie_eau_non_rattache`, `test_taxe_fonciere_valeurs_seulement` (une base en formule dans la
  feuille → année non reprise), `test_dechets_une_ligne_par_annee`, `test_cout_sans_facture_repris_et_signale`,
  `test_dechets_discordants_signales`, `test_references_des_factures_jamais_lues` (une valeur en G36 n'apparaît nulle
  part dans `DonneesClasseur`), `test_hypotheses_simulation`, `test_lire_impot_blocs_alignes` ;
  `tests/reprise/test_appliquer.py` : `test_reprise_ecrit_le_lot5` (comptes de l'aperçu, tables remplies, réglages
  des compteurs), `test_reprise_remplace_les_factures_saisies` (une facture saisie dans Pécule disparaît après une
  nouvelle reprise).
- [ ] **Step 2:** `uv run --quiet pytest -q tests/reprise` → FAIL (`reprise.maison` absent).
- [ ] **Step 3: Écrire** `pecule/demo/maison.py` (+ `FoyerFictif.maison`, appel dans `fabriquer`),
  `pecule/reprise/maison.py`, les ajouts à `classeur.py` et `appliquer.py`, les libellés de `reglages-reprise.js`
  (« factures d'eau et d'électricité », « avis de taxe foncière », « années de déchets », « avis d'impôt »).
- [ ] **Step 4:** `uv run --quiet pytest -q tests/reprise tests/demo tests/test_cli.py` → PASS (la comparaison de la
  démo reste verte : les blocs du lot 5 n'existent pas encore).
- [ ] **Step 5: Commit** `git commit -m "Reprise des factures, avis et années de déchets ; le classeur inventé les contient"`.

---

### Task 7: Comparaison — cinq blocs, et le vrai classeur

**Files:**
- Create: `pecule/reprise/blocs.py`, `pecule/reprise/comparaison_maison.py`
- Modify: `pecule/reprise/comparaison.py` (importe et réexporte `Bloc`, `Valeur`, `LigneComparaison`,
  `centimes`, `lire_cellule` depuis `blocs` ; `BLOCS` += `comparaison_maison.BLOCS_MAISON`),
  `tests/reprise/test_comparaison.py`

**Interfaces:**
- Consumes: tâches 2, 3, 4 et 6 ; `Bloc(nom, lire_excel, calculer, unites, libelles_du_classeur=True, parametres,
  vers_excel)`.
- Produces: `comparaison_maison.BLOCS_MAISON: list[Bloc]` : « Eau », « Électricité », « Taxe foncière »,
  « Fiscalité locale », « Impôt sur le revenu », tous `libelles_du_classeur=True`. Chaque `lire_excel` **n'émet que
  les cellules non vides** (une cellule vide des deux côtés serait rouge) et compte ses lignes (« Factures du
  tableau », « Années du tableau » : nombre), pour qu'une ligne en trop ou en moins se voie. Libellés : le champ,
  puis « — » et la facture (« facture du JJ/MM/AAAA ») ou l'année ; contrôles ramenés à « OK » / « écart ».
- `parametres(wb)` lit l'horizon dans le classeur et passe `comme_le_classeur=True` : compteurs → `lignes` = nombre de
  lignes datées en A14:A42 (A14:A31) ; taxe foncière → `jusqu_a` = dernière année de A5:A29 dont B est non vide ;
  fiscalité locale → dernière année de A6:A30 dont D est non vide. `vers_excel(conn, annee, aujourd_hui)` (classeur
  inventé) calcule « comme le classeur » avec l'horizon des données saisies (factures reçues, dernière année saisie)
  — ce que `parametres` relira — et n'écrit **que des colonnes calculées et des cellules de synthèse**, jamais une
  cellule que la reprise lit.

Cellules comparées (unités : montants en euros, sauf indication) :
- **Eau** : par facture (lignes 14-42) C fin (date), D jours, G volume (nombre), M total calculé, O écart, R statut ;
  ligne 43 G, M, O ; A6 factures reçues, B6 volume 12 mois (nombres), C6, E6, F6, G6, H6 (date), I6 (nombre), C10
  (nombre) ; par année (lignes 49-63, année en A) B volume (nombre), C facturé, G prélevé, H écart, I statut ;
  lignes 64 et 65 B (nombre), C, G.
- **Électricité** : par facture (lignes 14-31) C (date), D, I (nombre), P, R, U solde, V statut ; ligne 32 I
  (nombre), Q, R, T ; A6, B6 (nombres), C6, E6, F6, G6, H6 (date), I6, D10 (nombres).
- **Taxe foncière** (lignes 5-29) : B base, E, G, I, K, M cotisations, N, O, P, Q, R, T statut.
- **Fiscalité locale** : lignes 6-30 B, C, D, F, H ; D31 ; lignes 36-59 E total facturé ; lignes 64-87 (levées
  saisies) D (nombre), E, G ; B98, B99, B100 ; B104, B106, B107, B108, B109, B110.
- **Impôt sur le revenu** : lignes 6-34 F, M ; 40 + k : D, H, I ; 73 + k : I ; ligne 102 B à H ; 107 + k : E, G ;
  140 + k : D (texte « OUI » / « non »), E, F ; ligne 169 B, C, E, F ; 173 + k : B, D ; ligne 202 B, D ; C211 à C215,
  C216 et C217 (nombres), C218.

- [ ] **Step 1: Tests** (`tests/reprise/test_comparaison.py`, classeur inventé) :
  `test_comparaison_verte_apres_reprise_du_faux_classeur` (existant : couvre désormais les cinq blocs, aucune ligne
  rouge),
  `test_blocs_maison_presents` (les cinq noms dans le rapport), `test_facture_modifiee_rouge` (après la reprise,
  changer le total imprimé d'une facture dans la base → « Écart — facture du … » rouge),
  `test_cellule_vide_non_comparee`, `test_controle_ecart_normalise` (une cellule « écart 3 » du classeur se lit
  « écart »), `test_horizon_lu_dans_le_classeur` (`parametres` d'un classeur aux 29 lignes datées → `lignes=29`),
  `test_comparaison_reexporte_bloc` (`from pecule.reprise.comparaison import Bloc` marche toujours).
- [ ] **Step 2:** `uv run --quiet pytest -q tests/reprise/test_comparaison.py` → FAIL.
- [ ] **Step 3: Écrire** `blocs.py` (déplacement sans changement), `comparaison_maison.py`, l'ajout à `BLOCS`.
- [ ] **Step 4:** `uv run --quiet pytest -q tests/reprise tests/demo tests/web/test_api_reprise.py` → PASS.
- [ ] **Step 5: Le vrai classeur** : un script du dossier de travail (hors dépôt) reprend le vrai classeur dans une
  base temporaire du dossier de travail, lance `comparer`, imprime **par bloc** le nombre de lignes vertes et rouges
  et, pour chaque rouge, la partie du libellé avant « — », le type des deux valeurs et l'écart ; puis efface la base.
  Expected : les cinq blocs du lot 5 tout verts (et les blocs des lots 1 à 4 comme avant). Un rouge →
  superpowers:systematic-debugging ; une règle changée pour coller au classeur → une option `comme_le_classeur` et une
  ligne `Ruling:` au registre.
- [ ] **Step 6: Commit** `git commit -m "Comparaison : eau, électricité, taxe foncière, fiscalité locale, impôt"`.

---

### Task 8: Page Eau et Électricité

**Files:**
- Create: `pecule/static/js/pages/eau-electricite.js`, `tests/e2e/test_pages_lot5.py`
- Modify: `pecule/static/js/app.js` (`FICHIERS` : `eau` et `electricite` → `"eau-electricite"`),
  `pecule/static/css/app.css` (styles `.ma-*` si besoin)

**Interfaces:**
- Consumes: `GET/PUT/POST/DELETE /api/maison/…` (tâche 5) ; `parametres.page` (`"eau"` ou `"electricite"`) ;
  `G.*` (graphiques), `format.js` (`euros`, `dateCourte`, `versCentimes`, `pourChamp`), `icone`.
- Produces: la page, de haut en bas :
  - **En ce moment** : tuiles « Volume sur 12 mois » (« dernière facture » pour l'électricité), « Coût sur 12
    mois », « Prix moyen » (€ / m³, € / kWh), « Coût par mois », « Mensualité en cours », « Payé en AAAA »
    (sans rattachement : lien « Rattacher à une sous-catégorie »), « Dernier relevé » (date et index). Aucune
    facture : « Saisis ta première facture » et le bouton.
  - **Hypothèses** : dérive du prix, dérive du volume (en %), mensualité en cours (électricité), sous-catégorie
    rattachée ; saisissables sur place (`PUT …/reglages`) ; consommation et prix de référence en lecture.
  - **Chaque facture** (`.cp-defile`) : date, période, jours, index (deux cadrans pour l'électricité), volume,
    par jour, un montant par bloc, total calculé, total imprimé, écart (s'il n'est pas nul : en rouge, avec
    l'icône `warning` et le mot « écart »), prix unitaire, mensualité ou réglées et solde (« à payer » / « remboursé »), statut ; les
    projetées en retrait (classe `.ma-projetee`), une facture exceptionnelle marquée « exceptionnelle » ; « à
    compléter » sur la première facture sans début. Boutons « Modifier » et « Supprimer » (confirmation) sur les
    reçues ; « Saisir une facture » en tête et sur la première projetée.
  - **Saisir une facture** (`<dialog>`) : prérempli avec `prochaine` (ou la facture modifiée) ; date de facture,
    fin de période, index fin (et cadran 2), un champ par bloc, total imprimé, mensualité ou réglées, case
    « exceptionnelle », commentaire ; case « nouveau compteur » qui montre l'index de départ (et celui du cadran 2) ;
    première facture : début de période et index de départ. Le message d'erreur de l'API s'affiche dans le
    formulaire.
  - **Par année** : volume, facturé, prix unitaire, coût par mois, évolution, prélevé, écart, statut ; lignes de
    total réel et projection.
  - **Graphiques** : « Composition de la facture par année (factures reçues) » — barres empilées, une série par bloc
    (teintes dans l'ordre du réglage ; la régularisation négative de l'eau sous l'axe) ; « Rythme de consommation » —
    volume par jour de chaque facture, ligne pleine pour les reçues, pointillée pour les projetées. Moins de deux
    factures : pas de graphique, une phrase.
  - « Comment lire » (`<details class="tb-lire">`) : la chaîne des index, la projection (même période de l'année
    précédente revalorisée, l'exception), le prélevé.

- [ ] **Step 1: Tests** (`tests/e2e/test_pages_lot5.py`, avec une fixture `autouse` qui met
  `navigation.LOT_LIVRE` à 5 pour ce fichier seulement) : `test_eau_s_affiche` (démo : tuiles remplies, factures
  reçues puis projetées, « Par année », deux graphiques, aucun débordement à 375 px),
  `test_saisir_une_facture_d_eau` (le formulaire propose la prochaine fin ; enregistrer → la ligne devient
  « réel », un toast), `test_facture_refusee_affiche_le_message` (aucun montant), `test_modifier_les_derives`
  (la projection change), `test_electricite_deux_cadrans` (colonnes du cadran 2, solde « à payer » ou « remboursé »).
- [ ] **Step 2:** `uv run --quiet pytest -q tests/e2e/test_pages_lot5.py --trace off` → FAIL (module de page absent).
- [ ] **Step 3: Écrire** la page et l'entrée de `FICHIERS`.
- [ ] **Step 4:** `uv run --quiet pytest -q tests/e2e/test_pages_lot5.py --trace off` → PASS ; regarder une capture
  (clair et sombre, 375 px et large) avant de conclure.
- [ ] **Step 5: Commit** `git commit -m "Pages Eau et Électricité"`.

---

### Task 9: Page Fiscalité — taxe foncière et fiscalité locale

**Files:**
- Create: `pecule/static/js/pages/fiscalite.js`
- Modify: `tests/e2e/test_pages_lot5.py`, `pecule/static/css/app.css` si besoin

**Interfaces:**
- Consumes: `GET/PUT/DELETE /api/fiscalite/taxe-fonciere…`, `/api/fiscalite/locale`, `/api/fiscalite/dechets/…`,
  `POST /api/hypotheses` ; `parametres.query.onglet` (`taxe-fonciere` par défaut, `locale`, `impot`).
- Produces: une barre d'onglets (liens `#/fiscalite?onglet=…`, l'onglet actif marqué `aria-current`) ; à cette
  tâche elle n'a que deux onglets (`onglet=impot` montre la taxe foncière), la tâche 10 ajoute le troisième.
  - **Taxe foncière** : tableau par année (`.cp-defile`) : base et évolution, pour chaque collectivité utilisée son
    taux et sa cotisation, total des cotisations, frais de gestion, total, avis, écart (s'il n'est pas nul : en rouge,
    avec l'icône et le mot), statut ; projetées en retrait. « Saisir un avis » (`<dialog>`) : année, base, cinq taux en %, montant de
    l'avis ; « Modifier » / « Supprimer » sur les années saisies. Une hypothèse manquante : lien vers Réglages →
    Hypothèses.
  - **Fiscalité locale** : « Ce que coûte le logement » (année, taxe foncière, service déchets, total, évolution,
    coût par mois, part déchets, statut ; évolution depuis la première année) ; « La facture déchets » et « Les levées
    de bac » (années saisies) ; « Saisir une année de déchets » (`<dialog>` : année, tarif, abonnement,
    régularisation, levées) ; « Simulation : une sortie de bac en moins » — les quatre hypothèses saisissables sur
    place (`POST /api/hypotheses`), les résultats recalculés ; « Et si la TEOM n'avait pas été supprimée ? » (taux
    saisissable sur place). Valeurs None affichées « — ».

- [ ] **Step 1: Tests** : `test_taxe_fonciere_s_affiche` (démo : années réelles puis projetées, colonnes des seules
  collectivités utilisées, 375 px), `test_saisir_un_avis_de_taxe_fonciere` (une année projetée devient « réel »),
  `test_fiscalite_locale_s_affiche` (quatre sections), `test_simulation_recalculee` (changer l'objectif de levées →
  l'économie change), `test_saisir_une_annee_de_dechets`.
- [ ] **Step 2:** `uv run --quiet pytest -q tests/e2e/test_pages_lot5.py --trace off` → FAIL (module absent).
- [ ] **Step 3: Écrire** la page (onglets taxe foncière et fiscalité locale).
- [ ] **Step 4:** `uv run --quiet pytest -q tests/e2e/test_pages_lot5.py --trace off` → PASS ; capture regardée.
- [ ] **Step 5: Commit** `git commit -m "Page Fiscalité : taxe foncière et fiscalité locale"`.

---

### Task 10: Page Fiscalité — impôt sur le revenu

**Files:**
- Modify: `pecule/static/js/pages/fiscalite.js`, `tests/e2e/test_pages_lot5.py`

**Interfaces:**
- Consumes: `GET/PUT/DELETE /api/fiscalite/impot…`.
- Produces: le troisième onglet « Impôt sur le revenu » :
  - **Historique des avis** : année des revenus, avis établi en, parts, salaires des déclarants 1 et 2, total brut,
    revenu imposable, revenu fiscal de référence, impôt net, taux moyen, taux marginal, solde (« à payer » /
    « remboursé »), statut ; ligne d'évolution de la première à la dernière année.
  - Un tableau par contrôle, chacun avec sa colonne **Contrôle** (« OK » avec l'icône `check`, sinon icône
    `warning`, « écart » et le montant) : « Revenu fiscal de référence : d'où vient l'écart », « Du barème à l'impôt
    net » (ligne de totaux), « Prélèvement à la source et solde » (couverture en %) ; puis « Crédit pour frais de
    garde » (totaux) et « Ce que rapporte l'exonération des heures supplémentaires » (totaux).
  - **Ce que disent ces années** : la synthèse en tuiles et phrases (évolutions, taux moyens, cumuls, années
    saisies et remboursées, solde moyen).
  - Bandeau en tête : « Tous les contrôles sont OK » ou « N contrôles en écart » (lien vers la première ligne).
  - « Saisir un avis » (`<dialog>`, champs groupés comme les tableaux ; montants signés comme sur l'avis, l'aide
    du champ le rappelle) ; « Modifier » / « Supprimer ».

- [ ] **Step 1: Tests** : `test_impot_s_affiche` (démo : historique, tous les contrôles « OK », synthèse, 375 px),
  `test_saisir_un_avis_d_impot` (nouvelle année : ligne ajoutée, statut juste),
  `test_avis_en_ecart_signale` (un crédit saisi avec le mauvais signe → bandeau « 1 contrôle en écart »).
- [ ] **Step 2:** `uv run --quiet pytest -q tests/e2e/test_pages_lot5.py --trace off` → FAIL (onglet absent).
- [ ] **Step 3: Écrire** l'onglet.
- [ ] **Step 4:** `uv run --quiet pytest -q tests/e2e/test_pages_lot5.py --trace off` → PASS ; capture regardée.
- [ ] **Step 5: Commit** `git commit -m "Page Fiscalité : impôt sur le revenu et ses contrôles"`.

---

### Task 11: Claude lit les compteurs et la fiscalité

**Files:**
- Modify: `pecule/mcp_serveur.py`, `packaging/mcp_check.py` (`OUTILS_ATTENDUS = 21`), `tests/test_mcp_serveur.py`

**Interfaces:**
- Consumes: `compteurs.vue`, `fiscalite.taxe_fonciere`, `fiscalite.fiscalite_locale`, `impot.calculer`.
- Produces: outils `eau()` et `electricite()` → `compteurs.vue(c, "eau" | "electricite", date.today())` ;
  `fiscalite(onglet: str = "taxe_fonciere")` → `taxe_fonciere` | `locale` | `impot` (autre valeur : erreur
  « onglet : taxe_fonciere, locale ou impot »). `INSTRUCTIONS` : la ligne « Les factures (eau, électricité) et les
  impôts ne sont pas encore dans Pécule » devient une phrase sur ces trois outils (montants en centimes, projections
  marquées « projection », contrôles de l'impôt tolérant 1 €).

- [ ] **Step 1: Tests** : `OUTILS` (21 noms), appels de la démo pour les trois outils (sans erreur, clés
  attendues), `test_compteurs_par_claude` (eau : factures reçues puis projetées), `test_fiscalite_par_claude` (les
  trois onglets ; onglet inconnu → erreur), `test_outils_tous_en_lecture_seule` (existant, toujours vert).
- [ ] **Step 2:** `uv run --quiet pytest -q tests/test_mcp_serveur.py` → FAIL (outils absents).
- [ ] **Step 3: Écrire** les outils et la nouvelle ligne d'`INSTRUCTIONS` ; `OUTILS_ATTENDUS = 21`.
- [ ] **Step 4:** `uv run --quiet pytest -q tests/test_mcp_serveur.py` et `uv run --quiet python
  packaging/mcp_check.py` → PASS, « 21 outils en lecture seule ».
- [ ] **Step 5: Commit** `git commit -m "Claude lit les compteurs, la taxe foncière, la fiscalité locale et l'impôt"`.

---

### Task 12: Menu complet, Aide, version 0.5.0

**Files:**
- Modify: `pecule/web/navigation.py` (`LOT_LIVRE = 5`), `tests/web/test_coquille.py`, `tests/e2e/conftest.py`
  (`max(navigation.LOT_LIVRE, 5)`), `tests/e2e/test_pages_lot5.py` (fixture `autouse` retirée),
  `pecule/static/js/pages/aide.js`, `tests/e2e/test_parcours.py`, `pyproject.toml`, `pecule/__init__.py`,
  `CHANGELOG.md`, `README.md`

**Interfaces:**
- Produces: toutes les pages prêtes ; `aide.js` : cartes « Eau et électricité » (la chaîne des index, saisir une
  facture, la projection et l'exception, le prélevé), « La taxe foncière et la fiscalité locale » (saisir un avis,
  projection, simulation des levées), « L'impôt sur le revenu » (saisir un avis, les contrôles et la tolérance d'un
  euro), placées avant « Poser tes questions à Claude » ; l'introduction cite la maison ; la section « Ce que
  Pécule ne fait pas encore » disparaît (`aVenir` rend déjà "" quand rien n'est à venir) ; la FAQ dit que la
  comparaison couvre les cinq lots et que la bascule peut se faire quand elle est verte.
- CHANGELOG 0.5.0 (date du jour) ; README : liste « livré » complète, outils de Claude.

- [ ] **Step 1: Tests** : `test_menu_complet` (remplace `test_menu_lot4_pret` : aucune page non prête),
  `test_api_navigation` (`p["lot"] <= 5`) ; parcours : étape « maison » (Eau → une facture projetée ; Fiscalité →
  trois onglets ; Aide → les trois cartes, plus de « Lot 5 » ni de section « pas encore »).
- [ ] **Step 2:** `uv run --quiet pytest -q tests/web/test_coquille.py tests/e2e/test_parcours.py --trace off` → FAIL.
- [ ] **Step 3: Écrire** `LOT_LIVRE = 5`, l'Aide, la version, le CHANGELOG, le README.
- [ ] **Step 4:** suite complète `uv run --quiet pytest -q --trace off` → PASS ; `uv run --quiet ruff check` (aucun
  nouveau constat) ; `uv run --quiet python scripts/verifier_donnees.py` → OK.
- [ ] **Step 5: Commit** `git commit -m "Lot 5 : menu complet, Aide, version 0.5.0"`.
