# Pécule — lot 3 (Comprendre) : plan de construction

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** livrer la version 0.3.0 de Pécule : Analyse, Tendances, Explorateur, Budget (schéma de flux et blocs
forcés), Graphiques ; la reprise des blocs forcés et les chiffres de ces pages dans la comparaison ; le connecteur
Claude Desktop, en lecture seule.

**Architecture:** un module Python par page (`analyse`, `tendances`, `explorateur`, `budget`, `graphiques`), testé
seul sur des exemples inventés, puis un routeur d'API (`api_comprendre`) et cinq pages. Les calculs qui doivent
retomber sur le classeur prennent en option les réglages lus dans le classeur (type d'analyse, liste des
catégories, regroupement par nom) : la page les laisse par défaut, la comparaison les passe. Le connecteur Claude
est un serveur MCP lancé par Claude Desktop (`python.exe -m pecule --mcp`) qui ouvre la base en lecture seule et
appelle ces mêmes fonctions ; Réglages → Claude l'inscrit dans la configuration de Claude Desktop, comme Foulée.

**Tech Stack:** inchangée (Python ≥ 3.12, FastAPI, SQLite, openpyxl, JavaScript sans framework, ECharts embarqué —
`sankey`, `heatmap` et `custom` y sont —, pytest, Playwright), plus **`mcp>=2.3`** (serveur MCP, déjà vérifié
compatible avec FastAPI : `uv add "mcp>=2.3"`).

**Spec:** `docs/superpowers/specs/2026-12-04-pecule-design.md` (§ 3 objectif 8, § 6 « Connecteur Claude », § 8
Analyse, Tendances, Explorateur, Budget, Graphiques, Réglages → Claude, Aide, § 10, § 15). Règles de calcul :
`docs/reference/analyse.md`, `budget-flux.md`, `reprise.md`. Modèle du connecteur : Foulée (`foulee/mcp_server.py`,
`foulee/claude_desktop.py`, `packaging/mcp_check.py`, commit 124ce49).

## Global Constraints

- **Montants en centimes entiers** partout (API et connecteur compris) ; parts et écarts en fractions (`0.125`),
  `None` quand le dénominateur est nul — jamais de division par zéro. Arrondi « à l'Excel » (`argent.diviser`).
- **Vision budget** (`budget = 1`) pour toutes les sommes de ces pages, sauf l'Explorateur quand « inclure le hors
  budget » est coché.
- Interface **en français**, tutoiement ; aucune ressource chargée depuis internet ; page lisible à **375 px** sans
  débordement horizontal (grands tableaux dans `.cp-defile`) ; sélecteur d'année global (`parametres.annee`).
- **Graphiques** (règles dataviz) : un seul axe des valeurs par graphique (jamais deux échelles : deux panneaux) ;
  teintes `--serie-1` à `--serie-5` dans l'ordre fixe, attachées à l'entité et non au rang ; **cinq séries au
  plus, le reste en « Autres »** (gris) ; bleu = entrées, orange = sorties ; jamais vert et rouge côte à côte ;
  carte de chaleur en une seule teinte du clair au foncé ; légende HTML dès deux séries ; info-bulle au survol ;
  clair et sombre.
- **Aucune donnée personnelle dans le dépôt** : jeux d'essai inventés (Personne A / B, « … Exemple »), lancer
  `uv run --quiet python scripts/verifier_donnees.py` avant **chaque** commit et relire les messages de commit
  contre `.pecule-interdits.txt`. Le vrai classeur ne sert qu'aux vérifications de structure et de comparaison :
  n'afficher que des nombres de lignes, des types, des vrai/faux ; ne rien committer qui en vienne ; effacer les
  bases d'essai construites avec lui.
- Catégories et sous-catégories désignées **par leur nom** : un renommage suit partout (`classement`), une
  suppression d'une valeur utilisée est refusée.
- Toute écriture passe par `db.transaction` et note une action (`actions.noter`).
- **Le connecteur Claude n'écrit jamais** : connexion `mode=ro` et `PRAGMA query_only = ON` ; il ne crée pas de base.
- Commits en français, terminés par les lignes d'attribution de la session.

## Review Focus

1. **Une année sans opération** (année future, base neuve) : chaque page s'affiche avec des zéros et des parts
   vides, aucune erreur 500. → `test_annee_vide_sans_division_par_zero` (tâche 1), `test_tendances_annee_vide`
   (tâche 2), `test_explorer_selection_vide` (tâche 3), `test_flux_annee_vide` (tâche 4), `test_vues_annee_vide`
   (tâche 5).
2. **Un budget en déficit, en excédent, ou une catégorie qui dépense moins que son récurrent** : le schéma de flux
   s'équilibre (entrées = sorties à chaque nœud intermédiaire), aucun ruban négatif.
   → `test_sankey_equilibre[deficit]`, `test_sankey_equilibre[excedent]`, `test_mixte_depense_sous_le_recurrent`
   (tâche 4).
3. **Deux sous-catégories de même nom dans deux catégories** : Pécule les garde séparées ; seule la comparaison
   les additionne comme le classeur. → `test_sous_categories_homonymes_separees` (tâche 1),
   `test_pareto_par_nom_comme_le_classeur` (tâche 2).
4. **Le connecteur Claude sans base, pendant que Pécule écrit, ou avec un dossier de profil Windows qui contient un
   espace ou un accent** : il répond par un message clair, ne crée rien, n'écrit rien, lit pendant une écriture.
   → `test_base_absente_jamais_creee`, `test_connexion_lecture_refuse_l_ecriture`, `test_lecture_pendant_une_ecriture`,
   `test_chemin_avec_espace_et_accent` (tâche 13).
5. **Une configuration de Claude Desktop absente, invalide, ou qui contient d'autres serveurs ; Claude Desktop
   ouvert** : les autres serveurs sont gardés, un JSON invalide n'est pas touché (message), une copie est faite
   avant d'écrire, l'application demande de fermer Claude Desktop. → `test_garde_les_autres_serveurs`,
   `test_json_invalide_non_touche`, `test_copie_avant_ecriture`, `test_api_claude_ouvert_409` (tâche 14).

## Structure des fichiers

```
pecule/analyse.py            catégories × mois, classement des sous-catégories, détail d'une catégorie
pecule/tendances.py          Pareto, moyenne mobile, 50/30/20, dépenses par nature
pecule/explorateur.py        périodes, sélection, résultat
pecule/budget.py             blocs forcés, flux par catégorie, synthèse, schéma de flux
pecule/graphiques.py         les six vues
pecule/migrations/0003_budget.sql
pecule/web/api_comprendre.py routes des cinq pages
pecule/mcp_serveur.py        serveur MCP en lecture seule
pecule/claude_desktop.py     inscription dans la configuration de Claude Desktop
pecule/web/api_claude.py     état, relier, retirer
pecule/static/js/pages/{analyse,tendances,explorateur,budget,graphiques,reglages-claude}.js
packaging/mcp_check.py       contrôle du connecteur installé (test de fumée)
tests/test_{analyse,tendances,explorateur,budget,graphiques,mcp_serveur,claude_desktop}.py
tests/web/test_api_{comprendre,claude}.py, tests/e2e/test_pages_lot3.py, tests/e2e/outils.py
```

---

### Task 1: Analyse croisée

**Files:**
- Create: `pecule/analyse.py`, `tests/test_analyse.py`

**Interfaces:**
- Produces: `TYPES = ("Dépense", "Revenu", "Tous")` (`ValueError` pour un autre) ;
  `croise(conn, annee: int, type: str, *, categories: list[str] | None = None) -> dict` :
  `{"type", "lignes": [{"categorie", "mois": [12 int], "total", "moyenne", "part"}], "mois_totaux": [12 int],
  "total", "moyenne", "hors_liste"}` — lignes = `categories` ou le référentiel (`ORDER BY ordre, id`), toutes,
  même à zéro ; `moyenne = diviser(total, 12)` ; `part = total / total général` ; les totaux n'additionnent **que les
  lignes** (règle du classeur), `hors_liste` = le reste de l'année pour ce type (catégorie absente des lignes) ;
  « Tous » additionne revenus et dépenses.
  `sous_categories(conn, annee, type, *, par_nom: bool = False, categories: list[str] | None = None) -> dict` :
  `{"lignes": [{"categorie", "sous_categorie", "montant", "moyenne", "part", "rang_referentiel"}],
  "sans_sous_categorie": int}` — un couple par sous-catégorie du référentiel des catégories retenues (et, quand
  `categories` est None, les couples utilisés dans l'année absents du référentiel, à la suite) ; montant filtré sur
  le couple (catégorie, sous-catégorie), ou sur le seul nom si `par_nom` (le classeur) ; `part = montant /
  croise(...)["total"]` ; trié décroissant, à égalité le plus bas dans le référentiel d'abord ; montants > 0 seuls.
  `detail_categorie(conn, annee, type, categorie: str) -> dict` : `{"categorie", "lignes": [{"sous_categorie",
  "mois", "total", "moyenne", "part"}], "mois_totaux", "total"}` — sous-catégories du référentiel dans l'ordre,
  puis celles utilisées hors référentiel, puis « Sans sous-catégorie » si non nulle ; `part = total / total`.

- [ ] **Step 1: Tests** (données inventées : Logement 800 € en janvier et en février, Courses 300 € en janvier,
  Salaires 2 000 € en janvier, une dépense hors budget de 50 €) : `test_croise_exemple` (Dépense : Logement
  160 000, Courses 30 000, total 190 000, moyenne 15 833, part Logement 160 000 / 190 000, Salaires à 0, hors budget
  ignoré), `test_croise_tous_additionne` (total 390 000), `test_croise_hors_liste_hors_totaux` (`categories=
  ["Logement"]` → total 160 000, `hors_liste` 30 000), `test_sous_categories_homonymes_separees` (Logement /
  Assurance 100 € et Transport / Assurance 50 € → deux lignes 10 000 et 5 000 ; `par_nom=True` → 15 000 toutes
  deux), `test_sous_categories_egalite_le_plus_bas_d_abord`, `test_detail_categorie_sans_sous_categorie`,
  `test_annee_vide_sans_division_par_zero` (parts None, totaux 0), `test_type_inconnu_refuse`.
- [ ] **Step 2:** `uv run --quiet pytest -q tests/test_analyse.py` → FAIL (module absent).
- [ ] **Step 3: Écrire.** **Step 4:** → PASS.
- [ ] **Step 5: Commit** `git commit -m "Analyse : catégories par mois, sous-catégories, détail d'une catégorie"`.

---

### Task 2: Tendances

**Files:**
- Create: `pecule/tendances.py`, `tests/test_tendances.py`

**Interfaces:**
- Consumes: `analyse.croise`, `analyse.sous_categories` (tâche 1), `tableau_de_bord.douze_mois(conn, annee, None)`.
- Produces: `ZONES = ("A — l'essentiel", "B — secondaire", "C — marginal")` ;
  `pareto(conn, annee, *, type="Dépense", par_nom=False, categories=None) -> dict` : `{"total_categories",
  "total_30", "zone_a": int, "postes_positifs": int, "postes": [{"rang", "categorie", "sous_categorie", "montant",
  "part", "cumul", "zone"}]}` — les 30 premiers de `sous_categories` ; zone A si `100 × cumul ≤ 80 ×
  total_categories` (calcul en entiers), B si ≤ 95, sinon C ; `postes_positifs` = toutes les sous-catégories > 0 ;
  `moyenne_mobile(conn, annee, aujourd_hui: date) -> dict` : `{"mois": [{"mois", "depenses", "moyenne_mobile",
  "ecart", "alerte", "revenus", "solde"}], "moyenne_depenses", "moyenne_revenus"}` — moyenne mobile à partir de
  mars `diviser(B[m−2] + B[m−1] + B[m], 3)`, None pour un mois **futur** (1er du mois > `aujourd_hui`) ; moyennes de
  l'année = moyenne des mois > 0 (`diviser`, 0 si aucun) ; `ecart = B / moyenne_depenses − 1` (None si B = 0) ;
  `alerte = ecart > 0.15` ;
  `depenses_par_nature(conn, annee, *, categories=None) -> dict[str, list[int]]` : « Besoin », « Envie »,
  « Épargne », « Non classé » → 12 sommes mensuelles des dépenses ; « Non classé » = catégorie sans nature ou
  absente du référentiel ; **les catégories de type « Revenu » ne comptent dans aucune part** (le classeur leur
  donne l'étiquette « Revenu », hors des quatre) ; avec `categories`, seules celles-là comptent ;
  `cinquante_trente_vingt(conn, annee, *, categories=None) -> dict` : `{"parts": [{"nature", "cible", "montant",
  "part", "ecart"}], "total"}` — cibles 0.50, 0.30, 0.20, None (Non classé) ; `part = montant / total` ;
  `ecart = part − cible`.

- [ ] **Step 1: Tests** : `test_pareto_exemple` (cinq sous-catégories 500, 300, 100, 60, 40 € → cumul 50 %, 80 %,
  90 %, 96 %, 100 % ; zones A, A, B, C, C — 80 % pile reste en A ; `zone_a` 2, `postes_positifs` 5),
  `test_pareto_trente_au_plus`, `test_pareto_par_nom_comme_le_classeur` (deux « Assurance » : deux rangs de
  15 000), `test_moyenne_mobile_exemple` (janvier 1 000, février 2 000, mars 3 000 € → mars 200 000 ; janvier et
  février None), `test_moyenne_mobile_pas_de_mois_futur` (aujourd'hui 10/05 : mai calculé, juin à décembre None),
  `test_moyenne_des_mois_actifs`, `test_alerte_au_dela_de_15_pourcent` (écart 0,16 → alerte ; 0,15 → non),
  `test_cinquante_trente_vingt_exemple` (Besoin 500, Envie 300, Épargne 100, Non classé 100 € → parts 0,5 ; 0,3 ;
  0,1 ; 0,1 ; écart Épargne −0,10), `test_categorie_de_revenu_hors_50_30_20`, `test_tendances_annee_vide`.
- [ ] **Step 2:** `uv run --quiet pytest -q tests/test_tendances.py` → FAIL.
- [ ] **Step 3: Écrire.** **Step 4:** → PASS.
- [ ] **Step 5: Commit** `git commit -m "Tendances : Pareto, moyenne mobile, 50/30/20"`.

---

### Task 3: Explorateur

**Files:**
- Create: `pecule/explorateur.py`, `tests/test_explorateur.py`

**Interfaces:**
- Produces: `PERIODES: dict[str, tuple[int, int]]` dans cet ordre : « Année entière » (1, 12), « 1er trimestre »
  … « 4e trimestre », « 1er semestre » (1, 6), « 2e semestre » (7, 12), puis « Janvier » … « Décembre » ;
  `@dataclass Selection(annee: int, periode: str = "Année entière", type: str = "Tous", categorie: str | None = None,
  sous_categorie: str | None = None, compte: str | None = None, hors_budget: bool = False)` — None = « toutes /
  tous » = **aucun filtre** (une ligne au champ vide reste comptée) ; période ou type inconnus → `ValueError` ;
  `explorer(conn, s: Selection) -> dict` : `total`, `nombre`, `moyenne` (`diviser(total, nombre)`, None si 0),
  `plus_grosse` (None si aucune), `mois_couverts`, `moyenne_par_mois`, `part_annee` (total / Σ de l'année, même type,
  même filtre budget, sans les autres filtres ; None si 0), `annee_precedente` (même sélection, année − 1),
  `evolution` (`total / annee_precedente − 1`, None si 0), `par_mois` (12 entrées : `{mois, montant, nombre,
  moyenne, part}` dans la période, None hors période), `plus_grosses` (15 opérations `{id, date, libelle, categorie,
  sous_categorie, compte, type, montant}`, montant décroissant, à égalité l'`id` le plus grand d'abord).

- [ ] **Step 1: Tests** : `test_explorer_exemple` (Courses : janvier 50 + 30 €, février 20 €, « 1er trimestre » →
  total 10 000, nombre 3, moyenne 3 333, plus grosse 5 000, 3 mois, 3 333 par mois, mars à 0, avril None),
  `test_explorer_evolution` (année précédente 80 € → +25 %), `test_explorer_annee_precedente_nulle` (évolution
  None), `test_explorer_hors_budget`, `test_explorer_toutes_garde_les_champs_vides`,
  `test_plus_grosses_egalite_la_derniere_d_abord`, `test_explorer_selection_vide`, `test_periode_inconnue_refusee`.
- [ ] **Step 2:** `uv run --quiet pytest -q tests/test_explorateur.py` → FAIL.
- [ ] **Step 3: Écrire.** **Step 4:** → PASS.
- [ ] **Step 5: Commit** `git commit -m "Explorateur : sélection, résultat, mois par mois"`.

---

### Task 4: Budget — blocs forcés et schéma de flux

**Files:**
- Create: `pecule/migrations/0003_budget.sql`, `pecule/budget.py`, `tests/test_budget.py`
- Modify: `pecule/classement.py` (`TABLES_CATEGORIE`), `pecule/referentiels.py` (`supprimer_categorie`)

**Interfaces:**
- Consumes: `recurrent.synthese(conn, annee)["par_categorie"]` (coût récurrent annuel, échelonnés de l'année
  compris).
- Produces: table `budget_blocs (categorie TEXT PRIMARY KEY, bloc TEXT NOT NULL CHECK (bloc IN ('incompressible',
  'pilotable', 'epargne', 'mixte')), modifie_par INTEGER REFERENCES personnes(id) ON DELETE SET NULL, modifie_le
  TEXT)` ; `("budget_blocs", "categorie")` ajouté à `TABLES_CATEGORIE` (le renommage suit) ; supprimer une
  catégorie supprime sa ligne de bloc ;
  `BLOCS = ("incompressible", "pilotable", "epargne", "mixte")` ;
  `regler_bloc(conn, personne_id, categorie: str, bloc: str | None) -> None` (None = automatique : la ligne
  disparaît ; catégorie ou bloc inconnus → `ValueError` ; action « bloc du budget ») ;
  `flux(conn, annee, *, categories: list[str] | None = None) -> dict` :
  `categories: [{categorie, type, depense, revenu, recurrent, bloc_force, bloc, incompressible, pilotable, epargne,
  total}]` (référentiel par défaut) ; bloc retenu = le bloc forcé, sinon `epargne` si la catégorie est de nature
  Épargne, sinon `mixte` ; mixte : incompressible = `min(dépense, récurrent)`, pilotable = le reste ;
  `synthese: {revenus, depenses, solde, tresorerie_mobilisee, non_affecte, entrees, incompressible, pilotable,
  epargne, hors_liste_depense, hors_liste_revenu, parts: {incompressible, pilotable, epargne}}` — règles D5 à E13 de
  `budget-flux.md`, `pilotable` comprend `hors_liste_depense` ;
  `sankey: {noeuds: [{id, nom, colonne}], liens: [{source, cible, valeur}]}` — colonne 0 : revenus par catégorie,
  « Revenus hors liste », « Trésorerie mobilisée » ; 1 : « Total des entrées » ; 2 : « Socle incompressible »,
  « Dépenses pilotables », « Épargne », « Non affecté » ; 3 : catégories de dépense et « Hors liste » ; `id`
  uniques (`cat:Épargne` ≠ `bloc:epargne`), liens nuls omis.

- [ ] **Step 1: Tests** : `test_flux_exemple_du_document` (revenus 30 000 €, dépenses 31 000 € → trésorerie
  mobilisée 1 000 €, entrées 31 000 € ; Logement 9 000 € pour 8 400 € de récurrent → 8 400 / 600),
  `test_bloc_force_l_emporte`, `test_nature_epargne_va_en_epargne`, `test_mixte_depense_sous_le_recurrent`
  (500 € dépensés, 800 € de récurrent → 500 / 0), `test_hors_liste_range_en_pilotable`,
  `test_sankey_equilibre[deficit|excedent]` (Σ entrant = Σ sortant pour « Total des entrées » et chaque bloc ;
  aucune valeur ≤ 0 ; `id` uniques), `test_regler_bloc_puis_automatique`, `test_bloc_suit_le_renommage_et_la_suppression`,
  `test_flux_annee_vide` (parts None, aucun lien).
- [ ] **Step 2:** `uv run --quiet pytest -q tests/test_budget.py tests/test_referentiels.py` → FAIL.
- [ ] **Step 3: Écrire.** **Step 4:** → PASS (et `tests/test_db.py` vert : la migration 3 s'applique).
- [ ] **Step 5: Commit** `git commit -m "Budget : blocs forcés, flux par catégorie, schéma équilibré"`.

---

### Task 5: Graphiques

**Files:**
- Create: `pecule/graphiques.py`, `tests/test_graphiques.py`

**Interfaces:**
- Consumes: `tableau_de_bord.douze_mois`, `tableau_de_bord.compte_suivi`, `analyse.croise`, `tendances.pareto`,
  `tendances.depenses_par_nature`, `recurrent.synthese`.
- Produces: `vues(conn, annee) -> dict` :
  `rythme: [{mois, revenus, depenses, solde_compte}]` (solde du compte suivi, None sans compte) ;
  `cascade: [{nom, montant, debut, fin}]` — « Revenus » (0 → revenus), les **8** catégories de dépense les plus
  lourdes (décroissant, à égalité la plus basse du référentiel d'abord ; `fin = debut − montant`), « Autres
  dépenses » (dépenses de l'année − Σ des 8, hors liste compris), « Solde de l'année » (0 → revenus − dépenses) ;
  toujours sur les **dépenses** ;
  `postes: [{categorie, sous_categorie, montant}]` (les 12 premiers du Pareto) ;
  `socle: [{categorie, annuel}]` (les 8 catégories au coût récurrent le plus lourd) ;
  `fixe_variable: [{mois, depenses, socle}]` (`socle = diviser(charges fixes annuelles, 12)`) ;
  `part_identifiee: [{mois, depenses, non_identifiees, identifiees}]` (non identifiées = « Non classé » de
  `depenses_par_nature`).

- [ ] **Step 1: Tests** : `test_cascade_retombe_sur_le_solde` (dix catégories → 8 marches + « Autres dépenses » ;
  `fin` de la dernière marche = revenus − dépenses = montant du solde), `test_cascade_en_deficit` (solde < 0,
  `fin` < 0), `test_socle_huit_plus_lourdes`, `test_part_identifiee_par_nature`, `test_vues_annee_vide`.
- [ ] **Step 2:** `uv run --quiet pytest -q tests/test_graphiques.py` → FAIL.
- [ ] **Step 3: Écrire.** **Step 4:** → PASS.
- [ ] **Step 5: Commit** `git commit -m "Graphiques : les six vues"`.

---

### Task 6: API Comprendre

**Files:**
- Create: `pecule/web/api_comprendre.py`, `tests/web/test_api_comprendre.py`
- Modify: `pecule/web/app.py`

**Interfaces:**
- Consumes: tâches 1 à 5 ; `securite.conn`, `securite.personne`.
- Produces: `GET /api/analyse?annee=&type=` → `{types, croise, sous_categories}` ;
  `GET /api/analyse/categorie?annee=&type=&categorie=` → `detail_categorie` ;
  `GET /api/tendances?annee=` → `{pareto, moyenne_mobile, cinquante_trente_vingt}` (`aujourd_hui = date.today()`) ;
  `GET /api/explorateur?annee=&periode=&type=&categorie=&sous_categorie=&compte=&hors_budget=` → `{periodes,
  resultat}` (paramètre vide = tous) ; `GET /api/budget?annee=` → `flux` + `blocs: BLOCS` ;
  `PUT /api/budget/blocs` `{categorie, bloc | null}` ; `GET /api/graphiques?annee=` → `vues`.
  `ValueError` → 400 avec le message.

- [ ] **Step 1: Tests** : `test_api_analyse`, `test_api_type_inconnu_400`, `test_api_tendances`,
  `test_api_explorateur_filtres`, `test_api_budget_regler_bloc` (puis relu ; bloc inconnu → 400),
  `test_api_graphiques`.
- [ ] **Step 2:** `uv run --quiet pytest -q tests/web/test_api_comprendre.py` → FAIL.
- [ ] **Step 3: Écrire.** **Step 4:** → PASS.
- [ ] **Step 5: Commit** `git commit -m "API des pages Comprendre"`.

---

### Task 7: Reprise des blocs forcés et comparaison du lot 3

**Files:**
- Modify: `pecule/reprise/classeur.py`, `pecule/reprise/appliquer.py`, `pecule/reprise/comparaison.py`,
  `pecule/demo/classeur.py`, `pecule/demo/foyer.py`, `tests/reprise/test_classeur.py`,
  `tests/reprise/test_appliquer.py`, `tests/reprise/test_comparaison.py`

**Interfaces:**
- Produces: `DonneesClasseur.blocs_budget: list[dict]` (`{categorie, bloc}`, lus en *Flux budget* A18:A42 / F18:F42,
  libellé comparé sans accents ni casse : « Depenses incompressibles » → `incompressible`, « Depenses
  compressibles » → `pilotable`, « Epargne » → `epargne`, « Mixte » → `mixte` ; autre → anomalie, ignoré) ;
  `"budget_blocs"` dans `TABLES_REMPLACEES`, `"blocs_budget"` dans `ENTITES`, écrits par `_ecrire_lot3` ;
  `Bloc.parametres: Callable[[wb], dict] | None` (réglages lus dans le classeur, passés à `calculer` en mots-clés) ;
  `Bloc.vers_excel: Callable[[conn, int, date], dict[str, object]] | None` (cellule → valeur Excel, pour les blocs
  lus par `lire_excel` ; `demo.classeur.valeurs_pecule` s'en sert, Charges y passe aussi) ;
  `parametres_analyse(wb) -> {"type", "categories"}` (E3 : « Dépense », « Revenu », « (Tous) » → « Tous » ;
  A6:A35 non vides) ; blocs ajoutés :
  **Analyse** (`lire_excel` : « Total — {catégorie} » = N de chaque ligne de A6:A35, « Total {mois} » = B36:M36,
  « Total de l'année » = N36 ; calcul `croise(type, categories)`) ;
  **Tendances** (`lire_excel` : « Rang r : {sous-catégorie} » = C7:C36 quand C est un nombre, « Somme des 30 » C37,
  « Postes en zone A » C39 et « Postes de montant positif » C40 en nombre, « Moyenne mobile — {mois} » C49:C58,
  « Dépenses moyennes des mois actifs » B59, « Revenus moyens des mois actifs » E59, « 50/30/20 — Besoin / Envie /
  Épargne / Non classé / Total » B65:B69 ; calcul `pareto(type, par_nom=True, categories)`, `moyenne_mobile`,
  `cinquante_trente_vingt(categories)` ; un mois futur, que Pécule n'affiche pas, est recalculé comme le classeur
  avec des zéros) ;
  **Budget** (cellules D5:D15 de *Flux budget*, libellés de `budget-flux.md` § 2 ; `parametres` = catégories
  A18:A42).
  Le classeur inventé écrit *Analyse* E3 « Dépense » et A6:A35, *Flux budget* A18:A42 et F (le foyer a un bloc
  forcé : Courses en « Depenses compressibles ») ; la démo garde donc un bloc forcé.

- [ ] **Step 1: Tests** : `test_blocs_forces_lus` (libellé inconnu → anomalie), `test_reprise_remplace_les_blocs`,
  `test_parametres_lus_dans_le_classeur` (E3 « Revenu » → `calculer` reçoit `type="Revenu"`),
  `test_comparaison_sur_les_categories_du_classeur` (classeur avec `abimer={"categorie_inconnue": …}` : la reprise
  ajoute la catégorie, Analyse, 50/30/20 et Budget restent verts, D14 non nul),
  `test_moyenne_mobile_mois_futur_comparee_comme_le_classeur`, `test_un_centime_d_ecart_en_rouge` (Tendances) ;
  `test_demo_remplit_une_base_temporaire` reste vert sur **tous** les blocs.
- [ ] **Step 2:** `uv run --quiet pytest -q tests/reprise tests/test_cli.py` → FAIL.
- [ ] **Step 3: Écrire.** **Step 4:** → PASS.
- [ ] **Step 5: Vérifier sur le vrai classeur** (base d'essai dans le scratchpad, effacée ensuite ; n'afficher que
  bloc, libellé générique et vrai/faux) : reprise puis `comparer` → Analyse, Tendances et Budget verts. Chaque
  rouge : corriger le calcul ou la lecture et ajouter le cas aux tests ; une erreur connue du classeur est notée en
  ruling et expliquée dans la page de comparaison.
- [ ] **Step 6: Commit** `git commit -m "Reprise des blocs forcés ; comparaison : analyse, tendances, budget"`.

---

### Task 8: Page Analyse

**Files:**
- Create: `pecule/static/js/pages/analyse.js`, `tests/e2e/test_pages_lot3.py`, `tests/e2e/outils.py`
- Modify: `pecule/static/css/app.css`, `tests/e2e/conftest.py` (`LOT_LIVRE` au moins 3 ; la fixture `ouvrir`
  quitte `test_pages_lot2.py` pour `conftest.py`, `_attendre` et `_dessine` pour `outils.py`),
  `tests/e2e/test_pages_lot2.py`

**Interfaces:**
- Consumes: `GET /api/analyse`, `GET /api/analyse/categorie` ; `graphiques.js` (`palette`, `monter`, `axeEuros`,
  `bulleEuros`, `barres`).
- Page : choix du type (Dépense, Revenu, Tous) ; tableau catégories × mois (lignes à zéro masquées, « N catégories
  sans montant ») avec total, moyenne, part et la colonne **allure** (petite courbe SVG par ligne) ; carte de
  chaleur ECharts (une teinte, `--serie-1`, du clair au foncé) ; ligne « Hors liste » sous le tableau si non nulle ; classement des sous-catégories (lien vers
  `#/explorateur?categorie=…&sous_categorie=…`) ; un clic sur une catégorie ouvre son **détail**
  (`#/analyse?categorie=…`) : tableau mois par mois et barres empilées des **5** sous-catégories les plus lourdes,
  le reste en « Autres » (gris).

- [ ] **Step 1: Test e2e** `test_analyse_s_affiche` (démo 2026 : lignes du tableau, carte de chaleur dessinée, type
  « Revenu » recharge, détail d'une catégorie avec ses barres empilées et au plus 6 séries, aucune erreur JS, pas de
  débordement à 375 px).
- [ ] **Step 2:** `uv run --quiet pytest -q tests/e2e/test_pages_lot3.py -k analyse` → FAIL.
- [ ] **Step 3: Écrire.** **Step 4:** → PASS ; captures claire et sombre regardées ; `tests/e2e/test_pages_lot2.py`
  toujours vert.
- [ ] **Step 5: Commit** `git commit -m "Page Analyse"`.

---

### Task 9: Page Tendances

**Files:**
- Create: `pecule/static/js/pages/tendances.js`
- Modify: `pecule/static/css/app.css`, `tests/e2e/test_pages_lot3.py`

**Interfaces:**
- Consumes: `GET /api/tendances`.
- Page : tuile « N postes font 80 % des dépenses » ; Pareto (barres des parts et courbe de la part cumulée sur le
  **même axe en %**, bandes A / B / C en gris neutres) et son tableau des 30 rangs ; moyenne mobile (dépenses en
  barres, moyenne mobile en courbe, même axe en euros ; un mois en alerte porte une icône et le mot « au-dessus »,
  pas la couleur seule) ; 50/30/20 (une barre à 100 % en quatre parts, « Non classé » en gris, et un tableau part /
  cible / écart).

- [ ] **Step 1: Test e2e** `test_tendances_s_affiche` (trois graphiques dessinés, 30 rangs au plus, quatre parts,
  aucune erreur JS, pas de débordement à 375 px).
- [ ] **Step 2:** → FAIL. **Step 3: Écrire.** **Step 4:** → PASS ; captures regardées.
- [ ] **Step 5: Commit** `git commit -m "Page Tendances"`.

---

### Task 10: Page Explorateur

**Files:**
- Create: `pecule/static/js/pages/explorateur.js`
- Modify: `pecule/static/css/app.css`, `tests/e2e/test_pages_lot3.py`

**Interfaces:**
- Consumes: `GET /api/explorateur`, `GET /api/categories`, `GET /api/comptes`.
- Page : les filtres sur une ligne au-dessus des résultats (année = sélecteur global ; période ; type ; catégorie ;
  sous-catégorie **en cascade** ; compte ; « inclure le hors budget ») gardés dans l'adresse
  (`#/explorateur?categorie=…`) ; tuiles du résultat ; **deux graphiques séparés** (montants par mois, nombre
  d'opérations par mois) ; les 15 plus grosses opérations, chacune menant au Journal.

- [ ] **Step 1: Test e2e** `test_explorateur_filtre` (choisir une catégorie remplit les sous-catégories ; le total
  change ; l'adresse garde les filtres et les rejoue au rechargement ; deux graphiques ; aucune erreur JS ; pas de
  débordement à 375 px).
- [ ] **Step 2:** → FAIL. **Step 3: Écrire.** **Step 4:** → PASS ; captures regardées.
- [ ] **Step 5: Commit** `git commit -m "Page Explorateur"`.

---

### Task 11: Page Budget

**Files:**
- Create: `pecule/static/js/pages/budget.js`
- Modify: `pecule/static/css/app.css`, `tests/e2e/test_pages_lot3.py`

**Interfaces:**
- Consumes: `GET /api/budget`, `PUT /api/budget/blocs`.
- Page : tuiles de la synthèse (revenus, dépenses, solde ; « trésorerie mobilisée » ou « non affecté » selon le
  signe ; trois blocs avec leur part) ; schéma de flux ECharts `sankey` (nœuds par `id`, libellés `nom`, à 375 px
  le schéma défile dans `.cp-defile`) ; tableau par catégorie avec, sur chaque ligne, un choix du bloc
  (« Automatique (mixte) » ou « Automatique (épargne) », puis les quatre blocs) qui enregistre et recharge ; ligne
  « Hors liste » si non nulle ; encart replié « Comment lire ».

- [ ] **Step 1: Test e2e** `test_budget_bloc_force` (schéma dessiné ; forcer une catégorie en « Socle
  incompressible » change la tuile et reste après rechargement ; revenir en automatique ; aucune erreur JS ; pas de
  débordement à 375 px).
- [ ] **Step 2:** → FAIL. **Step 3: Écrire.** **Step 4:** → PASS ; captures regardées.
- [ ] **Step 5: Commit** `git commit -m "Page Budget"`.

---

### Task 12: Page Graphiques

**Files:**
- Create: `pecule/static/js/pages/graphiques.js`
- Modify: `pecule/static/js/graphiques.js` (si une aide manque), `pecule/static/css/app.css`,
  `tests/e2e/test_pages_lot3.py`

**Interfaces:**
- Consumes: `GET /api/graphiques`.
- Page : six cartes. ① le rythme : revenus (bleu) et dépenses (orange) en barres, et **un second panneau** pour le
  solde du compte en fin de mois (pas de second axe) ; ② la cascade en série `custom` (rectangle de `debut` à
  `fin`, un solde négatif descend sous zéro) ; ③ les 12 postes en barres horizontales ; ④ le socle par catégorie
  (8) ; ⑤ dépenses en barres et socle fixe en ligne, même axe ; ⑥ identifiées et non identifiées empilées.

- [ ] **Step 1: Test e2e** `test_graphiques_s_affichent` (sept graphiques dessinés, aucune erreur JS, pas de
  débordement à 375 px).
- [ ] **Step 2:** → FAIL. **Step 3: Écrire.** **Step 4:** → PASS ; captures regardées.
- [ ] **Step 5: Commit** `git commit -m "Page Graphiques"`.

---

### Task 13: Le connecteur Claude, en lecture seule

**Files:**
- Create: `pecule/mcp_serveur.py`, `tests/test_mcp_serveur.py`, `packaging/mcp_check.py`
- Modify: `pyproject.toml` et `uv.lock` (`uv add "mcp>=2.3"`), `pecule/db.py`, `pecule/journal.py`,
  `pecule/cli.py`, `tests/test_db.py`, `tests/test_journal.py`, `tests/test_cli.py`

**Interfaces:**
- Produces: `db.connecter_lecture(chemin: Path) -> sqlite3.Connection` — `FileNotFoundError` si la base n'existe
  pas (rien n'est créé) ; URI `file:<chemin encodé>?mode=ro` (`urllib.request.pathname2url` : espaces et accents),
  `timeout=15`, `row_factory = Row`, fonction `sans_accents`, `PRAGMA query_only = ON` ;
  `journal.Filtre.du`, `journal.Filtre.au` (dates ISO incluses) ;
  `mcp_serveur.creer(chemin: Path) -> MCPServer` (nom « Pécule », version, instructions en français : lecture
  seule, montants en centimes, dates ISO, vision budget) ; chaque outil ouvre une connexion de lecture, la ferme,
  et rend un dict JSON avec `"montants": "centimes"` ; base absente → `{"erreur": "Pécule n'a pas encore de base :
  ouvre Pécule une première fois."}` ; outils, tous `ToolAnnotations(readOnlyHint=True, openWorldHint=False)` :
  `statut`, `operations(du, au, texte, categorie, sous_categorie, compte, type, limite=200)`,
  `resume_periode(du, au)` (revenus, dépenses, solde, par catégorie, vision budget), `tableau_de_bord(annee)`,
  `prevision(annee)`, `charges()`, `revenus()`, `echelonnes()`, `analyse(annee, type)`,
  `detail_categorie(annee, type, categorie)`, `tendances(annee)`, `explorer(...)` (champs de `Selection`),
  `budget(annee)`, `categories()` — l'épargne, les factures et les impôts viennent avec leurs lots ;
  CLI `--mcp` : `mcp_serveur.creer(config.chemin_base()).run()` sur stdio, rien d'autre sur la sortie standard ;
  `packaging/mcp_check.py` : `verifier(python: str, env: dict) -> dict` (client stdio : initialise, liste les outils
  — tous en lecture seule —, appelle `statut`) et un `__main__` qui sort en erreur sinon.

- [ ] **Step 1: Tests** : `test_base_absente_jamais_creee`, `test_connexion_lecture_refuse_l_ecriture`
  (`INSERT` → `sqlite3.OperationalError`), `test_lecture_pendant_une_ecriture` (une transaction d'écriture ouverte
  par l'application n'empêche pas de lire), `test_chemin_avec_espace_et_accent`, `test_filtre_du_au`,
  `test_outils_tous_en_lecture_seule`, `test_operations_filtrees`, `test_resume_periode_exemple`,
  `test_statut_base_absente`, `test_serveur_mcp_par_stdio` (via `mcp_check.verifier` avec `sys.executable` et une
  base d'essai), `test_cli_mcp`.
- [ ] **Step 2:** `uv run --quiet pytest -q tests/test_mcp_serveur.py tests/test_db.py tests/test_journal.py` → FAIL.
- [ ] **Step 3: Écrire.** **Step 4:** → PASS.
- [ ] **Step 5: Commit** `git commit -m "Connecteur Claude : serveur MCP en lecture seule"`.

---

### Task 14: Relier Pécule à Claude Desktop

**Files:**
- Create: `pecule/claude_desktop.py`, `pecule/web/api_claude.py`, `pecule/static/js/pages/reglages-claude.js`,
  `tests/test_claude_desktop.py`, `tests/web/test_api_claude.py`
- Modify: `pecule/web/app.py`, `pecule/static/js/pages/reglages.js`, `pecule/cli.py`, `packaging/pecule.iss`,
  `packaging/smoke-test.ps1`, `tests/test_packaging.py`, `tests/e2e/test_pages_lot3.py`

**Interfaces:**
- Produces (adapté de `foulee/claude_desktop.py`) : `SERVEUR = "pecule"` ; `chemins_config() -> list[Path]`
  (`%APPDATA%\Claude\claude_desktop_config.json` et les variantes MSIX de Foulée) ; `est_installe() -> bool` ;
  `python_pour_mcp() -> str` (`python.exe` à côté de l'exécutable, jamais `pythonw.exe` ni `Pecule.exe`) ;
  `entree() -> dict` (`{"command": python, "args": ["-m", "pecule", "--mcp"], "env": {"PYTHONUTF8": "1"}}`, plus
  `PECULE_DATA` s'il est posé) ; `est_ouvert() -> bool`, `fermer() -> None` (tasklist / taskkill `claude.exe`) ;
  `lire(chemin) -> dict | None` (BOM toléré, None si invalide) ; `etat() -> dict` (`installe`, `ouvert`, `relie`,
  `config_invalide`, `chemin`) ; `ecrire(*, retirer: bool = False, seulement_le_mien: bool = False) -> dict` (copie
  horodatée `….json.<AAAAMMJJ-HHMMSS>.bak` avant d'écrire, UTF-8 sans BOM, autres serveurs gardés ; JSON invalide →
  `ValueError` sans rien toucher ; `seulement_le_mien` ne retire que l'entrée qui pointe vers cette installation) ;
  refusé en démonstration ;
  `GET /api/claude` → `etat` + `local` + `demo` ; `POST /api/claude` `{action: "relier" | "retirer", fermer: bool}` :
  403 hors de ce PC, 400 en démonstration ou JSON invalide, **409** si Claude Desktop est ouvert sans `fermer`,
  sinon le fermer, attendre 2 s, écrire ;
  Réglages → section **Claude** : état, « Relier à Claude Desktop » / « Retirer » ; sur 409, « Claude Desktop est
  ouvert : le fermer et continuer ? » ; depuis le téléphone, « à faire depuis le PC » ; rappel « Claude lit tes
  données pour répondre : ce qu'il lit part dans la conversation » ;
  CLI `--retirer-claude` (`seulement_le_mien=True`, silencieux, code 0) appelé par la désinstallation (`usUninstall`,
  après `CloseApp`) ; le test de fumée lance `packaging/mcp_check.py` avec le `python.exe` installé.

- [ ] **Step 1: Tests** : `test_relier_cree_la_config`, `test_garde_les_autres_serveurs`,
  `test_json_invalide_non_touche`, `test_copie_avant_ecriture`, `test_retirer_seulement_le_mien`,
  `test_python_jamais_pythonw`, `test_refuse_en_demo`, `test_api_claude_ouvert_409`, `test_api_claude_hors_pc_403`,
  `test_desinstallation_retire_claude` et `test_fumee_verifie_le_connecteur` (`tests/test_packaging.py`), e2e
  `test_reglages_claude` (section affichée, bouton présent, aucune erreur JS).
- [ ] **Step 2:** `uv run --quiet pytest -q tests/test_claude_desktop.py tests/web/test_api_claude.py
  tests/test_packaging.py` → FAIL.
- [ ] **Step 3: Écrire.** **Step 4:** → PASS.
- [ ] **Step 5: Commit** `git commit -m "Réglages : relier Pécule à Claude Desktop"`.

---

### Task 15: Menu, recherche, Aide, parcours complet et version 0.3.0

**Files:**
- Modify: `pecule/web/navigation.py` (`LOT_LIVRE = 3`), `pecule/static/js/pages/aide.js` (cartes Analyse,
  Tendances, Explorateur, Budget, Graphiques et « Poser tes questions à Claude » ; « à venir » se met à jour
  seul), `tests/e2e/test_parcours.py`, `tests/web/test_coquille.py`, `pecule/__init__.py` et `pyproject.toml`
  (`0.3.0`), `CHANGELOG.md` (une nouveauté par ligne), `README.md`, `uv.lock`

**Interfaces:**
- Consumes: toutes les pages du lot.
- La carte Claude dit : relier depuis Réglages → Claude, Claude Desktop installé sur ce PC ; Claude ne peut rien
  modifier ; **ce qu'il lit pour répondre part dans la conversation**.

- [ ] **Step 1: Tests** : `test_menu_lot3_pret` (les pages des lots 1 à 3 `pret`, celles des lots 4 et 5 non),
  parcours complet étendu aux cinq pages (aucune erreur JS, pas de débordement à 375 px, captures).
- [ ] **Step 2:** → FAIL. **Step 3: Écrire.** **Step 4:** `uv run --quiet pytest -q` → tout vert.
- [ ] **Step 5: Démo regardée** : `uv run python -m pecule --demo --serve --port 8772`, chaque page en clair et en
  sombre, à 375 px et en grand ; puis arrêter et `rm -rf /tmp/pecule-demo-*`.
- [ ] **Step 6: Commit** `git commit -m "Lot 3 : menu, Aide, version 0.3.0"`. Après la relecture finale : fusion
  dans `main`, `git push -u origin main`, lancer le workflow Windows
  (`gh api -X POST repos/willyl02/pecule/actions/workflows/windows.yml/dispatches -f ref=main`) et vérifier la
  publication 0.3.0 (installateur, `SHA256SUMS.txt`, test de fumée avec le connecteur vert).
