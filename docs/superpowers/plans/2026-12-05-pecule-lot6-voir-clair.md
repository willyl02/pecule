# Pécule — lot 6 (Voir clair : reste à vivre, calendrier, patrimoine, bilan du mois) : plan de construction

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** livrer la version 0.6.0 de Pécule : le reste à vivre du mois en tête du Tableau de bord, le calendrier des
prélèvements dans Charges, la règle 50/30/20 mois par mois dans Tendances, le patrimoine (comptes, livrets, biens et
dettes) dans Épargne, la page Bilan du mois avec l'analyse écrite par Claude et rangée dans Pécule ; le solde d'un livret à une date (reprise en cours
d'année) ; trois outils et une commande de plus pour Claude, dont **la seule écriture** du connecteur.

**Architecture:** trois modules de calcul nouveaux (`calendrier`, `patrimoine`, `bilan`) et deux extensions
(`projection.reste_a_vivre`, `tendances` par mois), testés seuls sur des exemples inventés. La base ne garde que ce
qui se saisit (biens et dettes et leurs valeurs datées, analyses du mois) ; tout le reste se recalcule à chaque
lecture à partir du journal, des charges et des livrets. Aucune page nouvelle sauf Bilan ; le reste s'ajoute aux
pages Tableau de bord, Charges, Tendances et Épargne.

**Tech Stack:** inchangée (Python ≥ 3.12, FastAPI, SQLite, JavaScript sans framework, ECharts embarqué, pytest,
Playwright, `mcp>=2.3`). Aucune dépendance nouvelle.

**Spec:** `docs/superpowers/specs/2026-12-05-pecule-lot6-design.md` (§ 6 la conception, § 8 les choix à vérifier) ;
le design général `docs/superpowers/specs/2026-12-04-pecule-design.md` pour tout ce qui ne change pas.

## Global Constraints

- **Montants en centimes entiers** partout (API et connecteur compris) ; rapports en fractions, `None` quand le
  dénominateur est nul ; divisions de montants par `argent.diviser` (la moitié s'éloigne de zéro).
- Interface **en français**, tutoiement ; aucune ressource chargée depuis internet ; chaque page lisible à **375 px**
  sans débordement horizontal (grands tableaux dans `.cp-defile`).
- **Graphiques** (règles dataviz) : un seul axe des valeurs ; teintes `--serie-1` à `--serie-5` dans l'ordre fixe,
  attachées à l'entité (nature, composante), jamais au rang ; légende HTML (`lg-legende`) dès deux séries, la légende
  du canevas cachée ; info-bulle ; clair et sombre. Un état (hausse, alerte, point bas) se dit par une icône et un mot,
  jamais par la couleur seule.
- **Écouteurs** : chaque page pose ses écouteurs sur une enveloppe propre à l'affichage (`<div class="xx-page">`),
  jamais sur le conteneur `#page` partagé (correctif du lot 5).
- **Le connecteur Claude n'écrit qu'une chose** : l'analyse du mois (`enregistrer_analyse`). Tout autre outil ouvre
  la base par `db.connecter_lecture`.
- **Aucune donnée personnelle dans le dépôt** : jeux d'essai inventés (Personne A / B, « … Exemple », montants
  plausibles), `uv run --quiet python scripts/verifier_donnees.py` avant **chaque** commit, messages de commit relus
  contre `.pecule-interdits.txt`.
- Toute écriture passe par `db.transaction` et note une action (`actions.noter`) ; deux personnes, mêmes droits
  (écritures permises depuis le téléphone). Une erreur de saisie lève `ValueError` (message en français), que l'API
  rend en 400.
- Ce lot ne touche ni à la reprise (sauf § tâche 1 et tâche 4 : ce qu'elle doit laisser en place) ni à la
  comparaison.
- Commits en français, terminés par les lignes d'attribution de la session.

## Décisions de ce plan

Celles de la conception (§ 6 et § 8), plus :
1. Le solde à garder (`solde_plancher`, en euros) **survit à une reprise** : le classeur ne le connaît pas, la
   reprise le remet après avoir remplacé les hypothèses.
2. Le bandeau du reste à vivre permet de **modifier le solde à garder sur place** (comme le taux de la TEOM en
   Fiscalité), sans passer par Réglages.
3. « D'habitude » (bilan) : moyenne sur les mois **précédents** qui ont au moins une opération, douze au plus ; une
   sous-catégorie absente d'un de ces mois y compte 0.
4. Le bilan et le patrimoine ne dépendent pas de la date du jour : ils s'arrêtent au **dernier relevé**
   (`journal.derniere_date`). Le reste à vivre et le calendrier, eux, partent du mois du jour.
5. Claude : `bilan_du_mois`, `patrimoine` (lecture), `enregistrer_analyse` (écriture) → **24 outils** ; une commande
   (prompt) `bilan_du_mois`.

## Review Focus

1. **Le reste à vivre aux bords du mois** : pas de compte suivi (pas de bandeau), dernier relevé d'un mois précédent
   (tous les jours du mois), mois entièrement relevé (pas de « par jour »), solde projeté sous le solde à garder
   (négatif, pas de « par jour »), hypothèse absente (0). → `test_reste_a_vivre_releve_du_mois_precedent`,
   `test_reste_a_vivre_mois_entierement_releve`, `test_reste_a_vivre_negatif`, `test_plancher_absent_vaut_zero`
   (tâche 1).
2. **Un calendrier de février, un jour 31, un échelonné qui finit, une charge sans jour** : le 31 tombe le 28 (ou
   29), l'échelonné n'apparaît que sur ses mois, la charge sans jour est listée à part, un mois sans échéance
   s'affiche vide sans erreur. → `test_jour_31_en_fevrier`, `test_echelonne_seulement_sur_ses_mois`,
   `test_charge_sans_jour_a_part`, `test_mois_sans_echeance` (tâche 2).
3. **Un patrimoine sans livret, un livret sans solde saisi, un bien à une seule valeur, un compte sans solde de
   départ, un journal vide** : pas d'erreur ; le bien compte à partir de sa date ; la note du compte sans départ ;
   journal vide → aucun mois. → `test_bien_a_une_seule_valeur`, `test_valeur_au_interpole`,
   `test_compte_sans_solde_de_depart_signale`, `test_journal_vide`, `test_livret_reporte` (tâche 4).
4. **Le premier mois du journal, un mois sans opération, une sous-catégorie nouvelle, des revenus nuls** : pas
   d'« habitude » le premier mois (ni hausse ni baisse), mois invalide refusé, une sous-catégorie nouvelle est une
   hausse, taux d'épargne `None`. → `test_premier_mois_sans_habitude`, `test_mois_invalide_refuse`,
   `test_sous_categorie_nouvelle_en_hausse`, `test_revenus_nuls_taux_none` (tâche 5).
5. **L'écriture de Claude** : base absente, base pas encore migrée (pas de table `analyses`), texte vide ou trop
   long, mois sans opération, texte contenant du HTML (échappé à l'affichage). → `test_analyse_base_absente`,
   `test_analyse_base_non_migree`, `test_analyse_refusee` (tâche 7), `test_analyse_html_echappee` (tâche 11).

## Structure des fichiers

```
pecule/projection.py                + reste_a_vivre, solde à garder
pecule/calendrier.py                le mois en échéances, jour par jour
pecule/tendances.py                 + 50/30/20 par mois
pecule/patrimoine.py                biens et dettes, valeurs datées, patrimoine mois par mois
pecule/epargne.py                   + solde d'un livret à une date
pecule/bilan.py                     bilan du mois, analyses de Claude
pecule/migrations/0008_voir_clair.sql
pecule/web/api_bilan.py             bilan ; + routes du patrimoine (api_epargne), du calendrier (api_recurrent)
pecule/static/js/pages/bilan.js     nouvelle page ; + tableau-de-bord.js, charges.js, tendances.js, epargne.js
tests/test_{calendrier,patrimoine,bilan}.py, tests/web/test_api_voir_clair.py, tests/e2e/test_pages_lot6.py
```

---

### Task 1: Reste à vivre du mois — calcul

**Files:**
- Modify: `pecule/projection.py`, `pecule/reprise/appliquer.py`, `tests/test_projection.py`,
  `tests/reprise/test_appliquer.py`

**Interfaces:**
- Produces: `HYPOTHESE_PLANCHER = "solde_plancher"`, `LIBELLE_PLANCHER = "Solde à garder en fin de mois (€)"` ;
  `plancher(conn) -> int` (l'hypothèse en euros → centimes par `argent.en_centimes` ; absente, vide ou négative → 0).
- Produces: `reste_a_vivre(pr: dict, plancher: int) -> dict` →
  `{"montant": fin_de_mois − plancher, "plancher", "fin_de_mois", "jours", "par_jour", "au": pr["frontiere"],
  "jusqu_au": dernier jour du mois (ISO)}`. `jours` = jours du lendemain de la frontière à la fin du mois inclus ;
  frontière absente ou d'un mois précédent → tous les jours du mois ; frontière ≥ fin du mois → 0. `par_jour` =
  `argent.diviser(montant, jours)` si `montant > 0` et `jours > 0`, sinon `None`.
- Produces: `projeter(...)` ajoute la clé `"reste_a_vivre": reste_a_vivre(pr, plancher(conn))` (API du Tableau de
  bord et outil `tableau_de_bord` de Claude l'ont donc sans autre changement).
- Produces (reprise) : les hypothèses de `appliquer.HYPOTHESES_DE_PECULE = (projection.HYPOTHESE_PLANCHER,)` sont
  relues avant le remplacement et remises si le classeur ne les fournit pas.

- [ ] **Step 1: Tests** (`tests/test_projection.py`) : `test_reste_a_vivre_au_milieu_du_mois` (mars 2026, frontière
  2026-03-10, fin de mois 84 000, plancher 20 000 → montant 64 000, jours 21, par jour 3 048, jusqu'au
  2026-03-31) ; `test_reste_a_vivre_releve_du_mois_precedent` (frontière 2026-02-27 → jours 31) ;
  `test_reste_a_vivre_mois_entierement_releve` (frontière 2026-03-31 → jours 0, par jour None) ;
  `test_reste_a_vivre_negatif` (fin de mois 10 000, plancher 20 000 → −10 000, par jour None) ;
  `test_plancher_absent_vaut_zero` ; `test_plancher_lu_en_euros` (valeur 150.5 → 15 050) ;
  `test_projeter_porte_le_reste_a_vivre` (sur la base d'exemple existante : clé présente, montant = fin_de_mois).
  (`tests/reprise/test_appliquer.py`) `test_reprise_garde_le_solde_a_garder` (hypothèse posée, reprise relancée :
  toujours là, même libellé et valeur).
- [ ] **Step 2:** `uv run --quiet pytest -q tests/test_projection.py tests/reprise/test_appliquer.py` → FAIL
  (`reste_a_vivre` absent).
- [ ] **Step 3: Écrire** `plancher`, `reste_a_vivre`, la clé dans `projeter`, la conservation dans `appliquer`.
- [ ] **Step 4:** même commande → PASS.
- [ ] **Step 5: Commit** `git commit -m "Reste à vivre du mois : calcul et solde à garder"`.

---

### Task 2: Calendrier des prélèvements — calcul et API

**Files:**
- Create: `pecule/calendrier.py`, `tests/test_calendrier.py`
- Modify: `pecule/web/api_recurrent.py`, `tests/web/test_api_recurrent.py`

**Interfaces:**
- Consumes: `echeancier.du_au_mois(conn, annee, mois, quoi=…, pour="projection")`, `tableau_de_bord.compte_suivi`,
  `journal.derniere_date`, `projection.projeter`.
- Produces: `mois(conn, annee: int, mois: int, aujourd_hui: date) -> dict` →
  `{"mois": "AAAA-MM", "precedent": "AAAA-MM", "suivant": "AAAA-MM", "premier_jour": 0–6 (lundi = 0, jour de la
  semaine du 1er), "jours": [{"jour", "date", "echeances": [{"libelle", "montant", "genre", "categorie",
  "sous_categorie"}], "sorties", "entrees", "releve": bool, "point_bas": bool}], "sorties", "entrees",
  "plus_charge": {"jour", "date", "sorties"} | None, "sans_jour": [libellés], "frontiere", "en_cours": bool}`.
  - `genre` ∈ `revenu`, `charge`, `echelonne`, `debit_differe` ; dans un jour, échéances dans cet ordre puis par
    libellé. Sorties = charges + échelonnés + débits différés ; entrées = revenus.
  - Charges et revenus : `du_au_mois(…, pour="projection")` ; un jour absent du mois tombe le dernier jour ; une
    échéance sans jour va dans `sans_jour` (libellés, sans doublon).
  - Débits différés : opérations des comptes autres que le compte suivi dont `date_reglement` est dans le mois, somme
    par (jour, compte), libellé « Débit différé : {compte} » (sans compte suivi : aucun).
  - `releve` : date ≤ frontière. `point_bas` : seulement le mois du jour (`en_cours`), le jour
    `projeter(...)["point_bas_le"]`.
  - `plus_charge` : le jour aux sorties les plus fortes (le premier en cas d'égalité) ; None si aucune sortie.
- Produces: `GET /api/charges/calendrier?mois=AAAA-MM` (défaut : mois du jour) → `mois(...)` ; `mois` mal formé →
  400 « Mois invalide : AAAA-MM. ».

- [ ] **Step 1: Tests** (`tests/test_calendrier.py`, base d'essai inventée : compte « Compte Exemple » suivi, une
  carte « Carte Exemple », charges « Loyer Exemple » 70 000 le 5, « Assurance Exemple » 3 000 le 31, « Box Exemple »
  2 999 sans jour, revenu « Salaire Exemple » 250 000 le 28, un échelonné de 3 × 10 000 à partir du 2026-01-15) :
  `test_echeances_d_un_mois` (janvier 2026 : genres, montants, sorties 83 000, entrées 250 000, ordre dans un jour,
  `plus_charge` le 5) ; `test_jour_31_en_fevrier` (l'assurance le 28 février 2026) ;
  `test_echelonne_seulement_sur_ses_mois` (janvier à mars, pas en avril) ; `test_charge_sans_jour_a_part` ;
  `test_debits_differes_par_jour_de_reglement` ; `test_jours_releves_et_point_bas` (frontière au 10, mois en
  cours : `releve` jusqu'au 10, un seul `point_bas`, le jour de la projection) ; `test_mois_sans_echeance` (jours
  vides, `plus_charge` None) ; `test_premier_jour_et_voisins` (2026-03 : premier jour 6, précédent 2026-02, suivant
  2026-04 ; 2026-12 → suivant 2027-01). (`tests/web/test_api_recurrent.py`) `test_calendrier_api` (200, clés) et
  `test_calendrier_mois_invalide_400`.
- [ ] **Step 2:** `uv run --quiet pytest -q tests/test_calendrier.py tests/web/test_api_recurrent.py` → FAIL.
- [ ] **Step 3: Écrire** `pecule/calendrier.py` et la route.
- [ ] **Step 4:** même commande → PASS.
- [ ] **Step 5: Commit** `git commit -m "Calendrier des prélèvements : le mois jour par jour"`.

---

### Task 3: La règle 50/30/20 mois par mois — calcul

**Files:**
- Modify: `pecule/tendances.py`, `tests/test_tendances.py`

**Interfaces:**
- Consumes: `depenses_par_nature(conn, annee, categories=…)` (existe : nature → 12 montants).
- Produces: `cinquante_trente_vingt(...)` ajoute `"par_mois": [{"mois": 1–12, "total": int, "parts": [{"nature",
  "montant", "part"}]}]` — mêmes natures et même ordre que `parts` (`CIBLES`), `part` None quand le total du mois
  est nul. L'API Tendances et l'outil `tendances` de Claude le portent sans autre changement.

- [ ] **Step 1: Tests** : `test_5030_par_mois` (un mois à 600 Besoin / 300 Envie / 100 Épargne → parts 0,6 / 0,3 /
  0,1 ; Non classé 0) ; `test_5030_mois_vide` (total 0, parts None) ; `test_5030_par_mois_suit_le_filtre` (même
  filtre de catégories que l'année) ; la somme des `par_mois` égale les montants de l'année.
- [ ] **Step 2:** `uv run --quiet pytest -q tests/test_tendances.py` → FAIL.
- [ ] **Step 3: Écrire** `par_mois`.
- [ ] **Step 4:** même commande → PASS.
- [ ] **Step 5: Commit** `git commit -m "Tendances : la règle 50/30/20 mois par mois"`.

---

### Task 4: Patrimoine — schéma et calcul

**Files:**
- Create: `pecule/migrations/0008_voir_clair.sql`, `pecule/patrimoine.py`, `tests/test_patrimoine.py`
- Modify: `pecule/epargne.py`, `pecule/reprise/appliquer.py`, `tests/test_db.py` (version 8),
  `tests/test_epargne.py`

**Interfaces:**
- Produces (migration, version 8 du schéma, commentaire d'en-tête comme les autres) :
  - `patrimoine_elements` (`id`, `nom TEXT NOT NULL UNIQUE CHECK (nom <> '')`, `genre TEXT NOT NULL CHECK (genre IN
    ('bien', 'dette'))`, `ordre INTEGER NOT NULL DEFAULT 0`, `cree_par`, `cree_le`, `modifie_par`, `modifie_le` comme
    `livrets`) ;
  - `patrimoine_valeurs` (`element_id INTEGER NOT NULL REFERENCES patrimoine_elements(id) ON DELETE CASCADE`,
    `date TEXT NOT NULL`, `valeur INTEGER NOT NULL CHECK (valeur >= 0)`, `PRIMARY KEY (element_id, date)`) ;
  - `analyses` (`mois TEXT PRIMARY KEY`, `texte TEXT NOT NULL`, `ecrit_le TEXT NOT NULL`) — utilisée tâche 5.
- Produces (`patrimoine.py`) : `enregistrer_element(conn, personne_id, *, id: int | None, nom: str, genre: str) ->
  int` (action « élément du patrimoine ») ; `supprimer_element(conn, personne_id, id)` (« élément du patrimoine
  supprimé ») ; `enregistrer_valeur(conn, personne_id, element_id: int, *, date: str, valeur: int) -> None`
  (remplace la valeur du jour ; « valeur du patrimoine ») ; `supprimer_valeur(conn, personne_id, element_id, date)`
  (« valeur du patrimoine supprimée ») ; `ACTIONS` = ces quatre libellés.
- Produces: `valeur_au(points: list[tuple[date, int]], jour: date) -> int | None` — avant le premier point None ;
  après le dernier, le dernier ; entre deux, en ligne droite au jour près, arrondie par `argent.arrondir`.
- Produces: `calculer(conn) -> dict` → `{"mois": [{"mois": "AAAA-MM", "date", "comptes", "livrets", "biens",
  "dettes", "net"}], "actuel": dernier point | None, "evolution": {"depuis": "AAAA-MM", "ecart": int} | None,
  "elements": [{"id", "nom", "genre", "valeurs": [{"date", "valeur"}], "derniere": {"date", "valeur"} | None}],
  "comptes_sans_depart": [noms], "au": frontière}`.
  - Points : un par mois, du mois de la première opération au mois de `journal.derniere_date` ; date = dernier jour
    du mois, sauf le dernier point (la frontière). Journal vide → `mois` vide, `actuel` et `evolution` None.
  - Comptes : Σ `tableau_de_bord.solde_au(conn, nom, date + 1 jour)` des comptes de nature `courant` ; un compte
    courant sans ligne dans `rapprochements` va dans `comptes_sans_depart`.
  - Livrets : Σ `epargne.solde_livret_au(conn, livret, date, taux)`. Biens / dettes : Σ `valeur_au` (None → 0).
  - Évolution : dernier point face au point de douze mois avant, à défaut le premier ; None s'il n'y a qu'un point.
- Produces (`epargne.py`) : `solde_livret_au(conn, livret: dict, jour: date, taux: float | None) -> int` = solde au
  1er janvier de l'année (`_debut`) + versements − retraits du 1er janvier à `jour` inclus ; le 31 décembre : le
  solde relevé s'il est saisi, sinon le solde de fin (avec les intérêts).
- Produces (reprise) : `appliquer.SANS_EFFET` reçoit `patrimoine.ACTIONS` et les deux actions des analyses
  (tâche 5 : « analyse du mois écrite par Claude », « analyse du mois supprimée ») ; aucune des trois tables n'est
  dans `TABLES_REMPLACEES`.

- [ ] **Step 1: Tests** (`tests/test_patrimoine.py`, base d'essai inventée : un compte courant « Compte Exemple »
  avec solde de départ 100 000 au 2026-01-01, des opérations de janvier à mars 2026, un livret « Livret Exemple »
  saisi 500 000 au 1er janvier 2026 et des versements de 10 000 le 2 de chaque mois) :
  `test_valeur_au_interpole` (0 € au 2026-01-01, 31 000 au 2026-02-01 → 15 000 au 2026-01-16 ; avant → None ; après
  → 31 000) ; `test_bien_a_une_seule_valeur` (compte à partir de sa date seulement) ;
  `test_patrimoine_mois_par_mois` (trois points, comptes et livrets attendus, net = comptes + livrets + biens −
  dettes) ; `test_dette_en_negatif_dans_le_net` ; `test_dernier_point_a_la_frontiere` ;
  `test_compte_sans_solde_de_depart_signale` ; `test_journal_vide` ; `test_evolution_sur_un_an_ou_depuis_le_debut` ;
  `test_element_nom_unique_et_genre` (doublon, genre inconnu, nom vide → ValueError) ;
  `test_valeur_negative_refusee` ; `test_supprimer_un_element_supprime_ses_valeurs` ;
  `test_actions_du_patrimoine_sans_effet_sur_la_reprise` (`appliquer.modifie_depuis` ne les liste pas). (`tests/test_epargne.py`)
  `test_solde_livret_au_en_cours_d_annee`, `test_solde_livret_au_31_decembre_releve`, `test_livret_reporte` (année
  sans solde saisi : reporté de l'année précédente). `tests/test_db.py` attend la version 8.
- [ ] **Step 2:** `uv run --quiet pytest -q tests/test_patrimoine.py tests/test_epargne.py tests/test_db.py` → FAIL.
- [ ] **Step 3: Écrire** la migration, `patrimoine.py`, `solde_livret_au`, `SANS_EFFET`.
- [ ] **Step 4:** même commande, puis `uv run --quiet pytest -q tests/reprise` → PASS.
- [ ] **Step 5: Commit** `git commit -m "Patrimoine : biens et dettes, comptes et livrets mois par mois"`.

---

### Task 5: Bilan du mois — calcul et analyses

**Files:**
- Create: `pecule/bilan.py`, `tests/test_bilan.py`

**Interfaces:**
- Consumes: `journal.derniere_date`, `tendances.depenses_par_nature`, `tendances.CIBLES`, `patrimoine.calculer`.
- Produces: `LONGUEUR_MAX = 4000` ; `mois_disponibles(conn) -> list[str]` (mois des opérations, croissants) ;
  `mois_par_defaut(conn) -> str | None` (mois de la frontière si elle est le dernier jour du mois, sinon le mois
  d'avant ; None sans opération).
- Produces: `calculer(conn, mois: str) -> dict` (`mois` « AAAA-MM » d'un mois disponible, sinon `ValueError`
  « Mois invalide : AAAA-MM. » / « Aucune opération en … ») →
  `{"mois", "libelle": "novembre 2026", "complet": bool (frontière ≥ dernier jour du mois), "au": frontière,
  "precedent", "suivant" (mois disponibles voisins ou None), "disponibles",
  "chiffres": {"revenus", "depenses", "solde", "taux_epargne"},
  "habitude": {"revenus", "depenses", "solde", "taux_epargne", "mois": n} | None,
  "ecarts": {"hausses": [...], "baisses": [...]} (éléments {"categorie", "sous_categorie", "montant", "habitude",
  "ecart"}),
  "natures": {"parts": [{"nature", "cible", "montant", "part"}], "total"},
  "plus_grosses": [{"date", "libelle", "categorie", "sous_categorie", "montant"}],
  "patrimoine": {"net", "variation"} | None,
  "analyse": {"texte", "ecrit_le"} | None}`.
  - Vision budget (`budget = 1`) ; taux d'épargne = solde ÷ revenus (None si revenus nuls), comme le Tableau de bord.
  - Habitude : les mois disponibles **avant** `mois`, douze au plus (les plus proches) ; moyennes par
    `argent.diviser` ; taux = solde moyen ÷ revenus moyens.
  - Écarts : dépenses par (catégorie, sous-catégorie) du mois face à leur moyenne sur les mois d'habitude (0 les mois
    où elles manquent) ; `|écart| ≥ 1000` ; trois hausses (écart décroissant), trois baisses (écart croissant) ; pas
    d'habitude → listes vides.
  - Plus grosses : cinq dépenses du mois, montant décroissant puis date, id.
  - Patrimoine : le point du mois dans `patrimoine.calculer` et l'écart avec le point du mois d'avant (None sans
    point d'avant).
- Produces: `enregistrer_analyse(conn, mois: str, texte: str) -> int` (personne None ; texte `strip()` ; vide ou plus
  de `LONGUEUR_MAX` caractères → ValueError ; mois disponible exigé ; remplace ; `ecrit_le` = maintenant, heure
  locale ; action « analyse du mois écrite par Claude » ; rend le nombre de caractères) ;
  `supprimer_analyse(conn, personne_id, mois)` (action « analyse du mois supprimée »).

- [ ] **Step 1: Tests** (base d'essai inventée, janvier à mars 2026, opérations « … Exemple ») :
  `test_mois_par_defaut` (frontière 2026-03-31 → 2026-03 ; 2026-03-15 → 2026-02) ; `test_chiffres_du_mois` ;
  `test_habitude_douze_mois_au_plus` ; `test_premier_mois_sans_habitude` (habitude None, écarts vides) ;
  `test_ecarts_hausses_et_baisses` (seuil de 10 € : 999 exclu, 1 000 retenu ; trois au plus, ordre) ;
  `test_sous_categorie_nouvelle_en_hausse` ; `test_revenus_nuls_taux_none` ; `test_plus_grosses_depenses` (hors
  budget exclues) ; `test_natures_du_mois` ; `test_mois_invalide_refuse` (« 2026-13 », « mars », mois sans
  opération) ; `test_mois_en_cours_pas_complet` ; `test_enregistrer_analyse` (remplace, action notée avec personne
  None, visible dans `calculer`) ; `test_analyse_trop_longue_ou_vide_refusee` ; `test_supprimer_analyse`.
- [ ] **Step 2:** `uv run --quiet pytest -q tests/test_bilan.py` → FAIL (module absent).
- [ ] **Step 3: Écrire** `pecule/bilan.py`.
- [ ] **Step 4:** même commande → PASS.
- [ ] **Step 5: Commit** `git commit -m "Bilan du mois : chiffres, écarts et analyses"`.

---

### Task 6: API — bilan et patrimoine

**Files:**
- Create: `pecule/web/api_bilan.py`, `tests/web/test_api_voir_clair.py`
- Modify: `pecule/web/api_epargne.py`, `pecule/web/app.py`

**Interfaces:**
- Produces (sous `/api`, routeurs protégés par `personne`, `ValueError` → 400) :
  - `GET /bilan?mois=AAAA-MM` → `bilan.calculer` ; sans `mois` : `mois_par_defaut` ; base sans opération →
    `{"mois": None, "disponibles": []}`.
  - `DELETE /bilan/{mois}/analyse` → `{"ok": true}`. (Aucune route n'écrit une analyse : seul Claude l'écrit.)
  - `GET /patrimoine` → `patrimoine.calculer`.
  - `POST /patrimoine/elements` (`nom`, `genre`, et facultatifs `date`, `valeur` : la première valeur) → `{"id"}` ;
    `PUT /patrimoine/elements/{id}` (`nom`, `genre`) ; `DELETE /patrimoine/elements/{id}` ;
    `PUT /patrimoine/elements/{id}/valeurs/{date}` (`valeur`) ; `DELETE /patrimoine/elements/{id}/valeurs/{date}`.

- [ ] **Step 1: Tests** : `test_bilan_par_defaut`, `test_bilan_d_un_mois`, `test_bilan_base_vide`,
  `test_bilan_mois_invalide_400`, `test_supprimer_l_analyse` (écrite par `bilan.enregistrer_analyse`, supprimée,
  action notée avec la personne), `test_pas_d_ecriture_d_analyse_par_l_api` (POST/PUT sur `/api/bilan/…` → 405),
  `test_patrimoine_lecture`, `test_element_avec_premiere_valeur`, `test_modifier_et_supprimer_element`,
  `test_valeur_saisie_et_supprimee`, `test_element_refuse_400`, `test_ecriture_depuis_le_telephone`.
- [ ] **Step 2:** `uv run --quiet pytest -q tests/web/test_api_voir_clair.py` → FAIL (404).
- [ ] **Step 3: Écrire** les routes et inclure `api_bilan` dans `app.py`.
- [ ] **Step 4:** `uv run --quiet pytest -q tests/web` → PASS.
- [ ] **Step 5: Commit** `git commit -m "API du bilan du mois et du patrimoine"`.

---

### Task 7: Claude — bilan, patrimoine et la seule écriture : l'analyse du mois

**Files:**
- Modify: `pecule/mcp_serveur.py`, `packaging/mcp_check.py`, `tests/test_mcp_serveur.py`

**Interfaces:**
- Consumes: `bilan.calculer`, `bilan.mois_par_defaut`, `bilan.enregistrer_analyse`, `patrimoine.calculer`.
- Produces: outils de lecture `bilan_du_mois(mois: str | None = None)` (sans mois : le dernier mois complet) et
  `patrimoine()` ; outil d'écriture `enregistrer_analyse(mois: str, texte: str)` avec
  `ECRITURE_ANALYSE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=True,
  openWorldHint=False)` :
  - base absente → `{"erreur": BASE_ABSENTE}` (rien n'est créé : vérifier le fichier avant `db.connecter`) ;
  - pas de table `analyses` → `{"erreur": "Ouvre Pécule une fois après sa mise à jour, puis recommence."}` ;
  - `ValueError` → `{"erreur": message}` ; sinon `{"ok": True, "mois", "caracteres"}`.
- Produces: une commande (prompt) `bilan_du_mois` (titre « Bilan du mois », argument facultatif `mois`) : un message
  qui demande à Claude d'appeler `bilan_du_mois`, d'écrire en français, pour le foyer (« vous »), une analyse de 150 à
  300 mots (ce qui va bien, ce qui a bougé et pourquoi — en lisant les opérations si besoin —, une ou deux pistes
  concrètes, sans jugement, montants en euros, texte simple : paragraphes et listes « - »), puis de l'enregistrer
  avec `enregistrer_analyse` et de le dire.
- Produces: `INSTRUCTIONS` : « Lecture seule » devient « Lecture seule, avec une exception : enregistrer_analyse,
  qui range dans Pécule ton analyse du bilan d'un mois ; ne l'appelle que si on te demande le bilan du mois ou
  d'enregistrer une analyse » ; un paragraphe sur `bilan_du_mois`, `patrimoine` et le reste à vivre (dans
  `tableau_de_bord`, projection). La docstring du module ne dit plus que les factures et impôts « viendront ».
- Produces: `mcp_check.OUTILS_ATTENDUS = 24`, `ECRITURES = {"enregistrer_analyse"}` : contrôle « tous en lecture
  seule sauf `ECRITURES`, qui ne le sont pas » ; message « connecteur Claude : 24 outils, tous en lecture seule sauf
  l'analyse du mois ; « statut » répond ».

- [ ] **Step 1: Tests** : `OUTILS` (24 noms) ; `test_outils_tous_en_lecture_seule` devient
  `test_outils_en_lecture_seule_sauf_l_analyse` ; `test_bilan_par_claude` (démo : mois par défaut, clés) ;
  `test_patrimoine_par_claude` ; `test_enregistrer_analyse_par_claude` (écrite, relue par `bilan_du_mois`, action
  notée sans personne) ; `test_analyse_base_absente` (aucun fichier créé) ; `test_analyse_base_non_migree` (table
  `analyses` supprimée → l'erreur dite) ; `test_analyse_refusee` (texte vide, 4 001 caractères, mois « 2026-13 » :
  erreur, rien d'écrit) ; `test_commande_bilan_du_mois` (`list_prompts` la contient ; `get_prompt` avec
  `mois="2026-11"` rend un texte qui cite le mois et `enregistrer_analyse`) ; le test de `mcp_check` attend 24.
- [ ] **Step 2:** `uv run --quiet pytest -q tests/test_mcp_serveur.py` → FAIL.
- [ ] **Step 3: Écrire** les outils, la commande, les consignes ; `mcp_check`.
- [ ] **Step 4:** `uv run --quiet pytest -q tests/test_mcp_serveur.py` et `PECULE_DATA=<dossier vide du scratchpad>
  uv run --quiet python packaging/mcp_check.py` → PASS, « 24 outils, tous en lecture seule sauf l'analyse du mois ».
- [ ] **Step 5: Commit** `git commit -m "Claude lit le bilan et le patrimoine, et range son analyse du mois"`.

---

### Task 8: Pages — reste à vivre (Tableau de bord) et 50/30/20 mois par mois (Tendances)

**Files:**
- Create: `tests/e2e/test_pages_lot6.py`
- Modify: `pecule/static/js/pages/tableau-de-bord.js`, `pecule/static/js/pages/tendances.js`,
  `pecule/static/css/app.css`, `tests/e2e/conftest.py` (`max(navigation.LOT_LIVRE, 6)`)

**Interfaces:**
- Consumes: `projection.reste_a_vivre` (dans `GET /api/tableau-de-bord`), `par_mois` (dans `GET /api/tendances`),
  `GET/POST /api/hypotheses`.
- Produces: **bandeau** `#tb-reste` avant les tuiles de l'année (§ 6.1 de la conception : titre « Reste à vivre ce
  mois-ci », montant, « à dépenser d'ici le {jour mois} · soit {par jour} par jour », la phrase « Au relevé du … » ;
  négatif : icône `warning` et « Le mois finirait à … sous ce que tu veux garder. » ; mois relevé : « Le mois est
  entièrement relevé : il finit à … » ; pas de projection : pas de bandeau). Lien « Modifier » → petit formulaire
  `#tb-plancher` (montant en euros) qui enregistre `solde_plancher` (libellé `LIBELLE_PLANCHER`, commentaire gardé)
  par `POST /api/hypotheses`, puis redessine. Le « Comment lire » de la projection le mentionne.
- Produces: dans la carte « Règle 50/30/20 » de Tendances, sous le graphique de l'année : `#td-g-5030-mois` (douze
  barres empilées à 100 %, mêmes teintes `couleursNatures`, repères en pointillé à 50 % et 80 %, info-bulle parts et
  montants, mois sans dépense vides), sa légende HTML et une phrase « Comment lire ».

- [ ] **Step 1: Tests** (`tests/e2e/test_pages_lot6.py`, sur la démo) : `test_reste_a_vivre_s_affiche` (le bandeau
  montre le montant et la date de l'API ; 375 px sans débordement) ; `test_modifier_le_solde_a_garder` (200 € → le
  montant baisse de 200,00 € ; l'hypothèse relue par l'API a le bon libellé) ; `test_5030_mois_par_mois` (douze
  mois sur l'axe, séries Besoin, Envie, Épargne, Non classé, graphique dessiné, légende HTML).
- [ ] **Step 2:** `uv run --quiet pytest -q tests/e2e/test_pages_lot6.py` → FAIL.
- [ ] **Step 3: Écrire** le bandeau et le graphique.
- [ ] **Step 4:** même commande → PASS ; captures regardées (clair, sombre, 375 px).
- [ ] **Step 5: Commit** `git commit -m "Tableau de bord : reste à vivre du mois ; Tendances : 50/30/20 mois par mois"`.

---

### Task 9: Page Charges — le calendrier du mois

**Files:**
- Modify: `pecule/static/js/pages/charges.js`, `pecule/static/css/app.css`, `tests/e2e/test_pages_lot6.py`

**Interfaces:**
- Consumes: `GET /api/charges/calendrier?mois=` (tâche 2) ; `parametres.query.get("mois")`.
- Produces: carte `#rc-calendrier` entre `#rc-synthese-haut` et `#rc-tableau` (§ 6.2) : en-tête « Le calendrier du
  mois — {mois année} », boutons `[data-mois]` ‹ › (redessinent la carte seule et mettent `?mois=` dans l'adresse
  sans recharger la page), résumé (sorties, entrées, jour le plus chargé), grille `.rc-cal-grille` (en-têtes lun. →
  dim., cases `.rc-cal-jour[data-jour]`, décalage du premier jour, jusqu'à trois échéances puis « + N », fond en
  quatre paliers `data-palier="0…4"` d'une seule teinte, jours relevés `.rc-cal-releve`, point bas avec icône et
  mot), légende des paliers, détail `#rc-cal-detail` d'un jour touché, charges sans jour ; à 375 px la grille est
  cachée et la liste `.rc-cal-liste` (jours qui ont des échéances) est montrée. Écouteurs sur l'enveloppe de la
  carte.

- [ ] **Step 1: Tests** : `test_calendrier_s_affiche` (`#/charges?mois=2026-11` : autant d'échéances que l'API, le
  jour le plus chargé, les charges sans jour) ; `test_calendrier_navigation` (‹ → octobre 2026, adresse
  `mois=2026-10`, › revient) ; `test_calendrier_detail_d_un_jour` ; `test_calendrier_telephone` (375 px : liste
  visible, grille cachée, aucun débordement).
- [ ] **Step 2:** `uv run --quiet pytest -q tests/e2e/test_pages_lot6.py` → FAIL.
- [ ] **Step 3: Écrire** la carte.
- [ ] **Step 4:** même commande → PASS ; captures regardées.
- [ ] **Step 5: Commit** `git commit -m "Charges : le calendrier du mois"`.

---

### Task 10: Page Épargne — le patrimoine

**Files:**
- Modify: `pecule/static/js/pages/epargne.js`, `pecule/static/css/app.css`, `tests/e2e/test_pages_lot6.py`

**Interfaces:**
- Consumes: `GET /api/patrimoine`, routes des éléments (tâche 6).
- Produces: carte `#ep-patrimoine`, la première de la page (§ 6.4) : tuiles `#pa-tuiles` (patrimoine net au relevé
  du …, évolution sur un an ou « depuis {mois} », comptes et livrets, biens moins dettes), graphique `#pa-graphique`
  (barres empilées Comptes, Livrets, Biens au-dessus de zéro, Dettes en dessous, courbe Net ; un axe ; légende HTML),
  note du compte sans solde de départ (lien vers le rapprochement du Tableau de bord), tableau `#pa-elements` (nom,
  bien / dette, dernière valeur et sa date ; actions `nouvelle-valeur`, `modifier`, `supprimer` avec confirmation),
  bouton « Ajouter un bien ou une dette » → `<dialog id="pa-dialogue">` / `#pa-form` (nom, bien ou dette, date,
  valeur en euros ; en « nouvelle valeur » seuls date et valeur). « Comment lire » : composantes, ligne droite entre
  deux valeurs, cartes non comptées.

- [ ] **Step 1: Tests** : `test_patrimoine_s_affiche` (onze mois de 2026 sur l'axe, séries Comptes, Livrets, Biens,
  Dettes, Net ; tuiles ; 375 px) ; `test_ajouter_un_bien_et_une_dette` (« Maison Exemple », bien, 2026-01-01,
  200 000 € ; « Prêt Exemple », dette, 2026-01-01, 120 000 € puis nouvelle valeur 115 000 € au 2026-11-30 : la tuile
  « biens moins dettes » vaut 85 000,00 €, deux lignes au tableau) ; `test_supprimer_un_element`.
- [ ] **Step 2:** `uv run --quiet pytest -q tests/e2e/test_pages_lot6.py` → FAIL.
- [ ] **Step 3: Écrire** la carte et la boîte de saisie.
- [ ] **Step 4:** même commande → PASS ; captures regardées.
- [ ] **Step 5: Commit** `git commit -m "Épargne : le patrimoine, avec biens et dettes"`.

---

### Task 11: Page Bilan du mois

**Files:**
- Create: `pecule/static/js/pages/bilan.js`
- Modify: `pecule/web/navigation.py` (`_p("bilan", "Bilan", 6, "calendar")`, en tête de « Comprendre »),
  `pecule/static/css/app.css`, `tests/e2e/test_pages_lot6.py`

**Interfaces:**
- Consumes: `GET /api/bilan?mois=`, `DELETE /api/bilan/{mois}/analyse`.
- Produces: page `bilan` (enveloppe `.bi-page`) (§ 6.5) : en-tête « Bilan du mois », sous-titre « {mois année} »,
  outils `#bi-mois` (liste des mois disponibles) et flèches `[data-mois]` (mettent `?mois=` dans l'adresse) ; note
  « Mois en cours : chiffres au relevé du … » si pas complet ; base vide : un message et un lien vers Importer.
  Cartes dans l'ordre : `#bi-analyse` (texte rendu en paragraphes et listes, tout échappé ; « Écrite par Claude le
  … » ; bouton `[data-action='supprimer-analyse']` avec confirmation ; sans analyse : comment la demander — Claude
  Desktop, bouton + → Pécule → « Bilan du mois », ou « Fais le bilan de {mois} avec Pécule et enregistre-le »),
  `#bi-tuiles` (revenus, dépenses, solde signé, taux d'épargne, chacune avec « d'habitude : … »), `#bi-ecarts`
  (hausses et baisses : icône et mot, montant, d'habitude, écart signé), `#bi-g-natures` (réel face à la cible,
  comme Tendances, légende HTML), `#bi-grosses` (tableau), `#bi-patrimoine` (net et variation, lien vers Épargne).

- [ ] **Step 1: Tests** : `test_bilan_s_affiche` (démo : novembre 2026 par défaut, tuiles = API, sans analyse : le
  mode d'emploi cite « Bilan du mois » ; 375 px) ; `test_bilan_autre_mois` (‹ → octobre, adresse `mois=2026-10`) ;
  `test_bilan_avec_analyse` (écrite dans la base de la démo par `bilan.enregistrer_analyse` —
  `config.chemin_base()` — : deux paragraphes et une liste affichés) ; `test_analyse_html_echappee` (« <b>x</b> »
  affiché tel quel) ; `test_supprimer_l_analyse` ; `test_menu_bilan` (l'entrée est la première de « Comprendre »).
- [ ] **Step 2:** `uv run --quiet pytest -q tests/e2e/test_pages_lot6.py` → FAIL.
- [ ] **Step 3: Écrire** la page et l'entrée de menu.
- [ ] **Step 4:** même commande → PASS ; captures regardées.
- [ ] **Step 5: Commit** `git commit -m "Page Bilan du mois, avec l'analyse de Claude"`.

---

### Task 12: Livrets — un solde à une date

**Files:**
- Modify: `pecule/migrations/0008_voir_clair.sql`, `pecule/epargne.py`, `pecule/web/api_epargne.py`,
  `pecule/static/js/pages/epargne.js`, `tests/test_epargne.py`, `tests/web/test_api_epargne.py`,
  `tests/e2e/test_pages_lot6.py`

**Interfaces:**
- Produces (migration 0008) : `livrets_soldes_dates` (`livret_id INTEGER NOT NULL REFERENCES livrets(id) ON DELETE
  CASCADE`, `date TEXT NOT NULL`, `solde INTEGER NOT NULL CHECK (solde >= 0)`, `PRIMARY KEY (livret_id, date)`).
  Elle suit les livrets : une reprise, qui remplace les livrets, la vide aussi.
- Produces: `epargne.regler_solde_a_date(conn, personne_id, livret_id: int, *, date: str, solde: int | None) ->
  None` (None supprime ; action « solde d'un livret à une date »).
- Produces: `_debut(conn, livret, annee, taux)` : si l'année a un solde à une date (le plus récent de l'année), il
  l'emporte sur le solde saisi au 1er janvier : solde au 1er janvier **déduit** = solde à la date − (versements −
  retraits du 1er janvier à la date incluse), origine `"déduit du {JJ/MM}"`. Tout le reste (estimé, intérêts, fin,
  patrimoine par `solde_livret_au`, outil `epargne` de Claude) suit sans autre changement. L'année suivante repart
  « reportée » de ce calcul, comme aujourd'hui.
- Produces: `PUT /api/epargne/livrets/{id}/solde-a-date` (`date`, `solde` ; `solde` null → supprime) ; dans la page
  Épargne, la boîte d'un livret gagne « Solde à une date » (date, montant) et le tableau dit l'origine du solde au
  1er janvier. « Comment lire » rappelle qu'un virement va au livret dont il porte la sous-catégorie.

- [ ] **Step 1: Tests** : `test_solde_a_date_deduit_le_debut` (5 000 000 au 2026-12-10, versements de 10 000 en
  février et en novembre → début 4 980 000, origine « déduit du 10/12 ») ; `test_solde_a_date_le_plus_recent` ;
  `test_solde_a_date_supprime` (retour au solde saisi) ; `test_annee_suivante_reportee_du_solde_a_date` ;
  `test_solde_a_date_negatif_refuse` ; API : `test_solde_a_date_api` ; e2e : `test_saisir_un_solde_a_date`.
- [ ] **Step 2:** `uv run --quiet pytest -q tests/test_epargne.py tests/web/test_api_epargne.py` → FAIL.
- [ ] **Step 3: Écrire** la table, le calcul, la route, le champ.
- [ ] **Step 4:** même commande, puis `uv run --quiet pytest -q tests/e2e/test_pages_lot6.py` → PASS.
- [ ] **Step 5: Commit** `git commit -m "Livrets : reprendre en cours d'année avec un solde à une date"`.

---

### Task 13: Aide, Réglages → Claude, version 0.6.0

**Files:**
- Modify: `pecule/web/navigation.py` (`LOT_LIVRE = 6`), `tests/web/test_coquille.py` (`p["lot"] <= 6`),
  `pecule/static/js/pages/aide.js`, `pecule/static/js/pages/reglages-claude.js`, `pecule/cli.py` (aide de `--mcp`),
  `tests/e2e/test_parcours.py`, `pyproject.toml`, `pecule/__init__.py`, `uv.lock`, `CHANGELOG.md`, `README.md`

**Interfaces:**
- Produces: Aide : quatre fiches et la fiche Épargne complétée (solde à une date) (« Le reste à vivre du mois », « Le calendrier des prélèvements », « Le patrimoine »,
  « Le bilan du mois et l'analyse de Claude » : comment demander l'analyse, que Claude n'écrit que ce texte, qu'on
  peut la supprimer) avant « Poser tes questions à Claude » ; la fiche Claude, l'introduction de l'Aide, Réglages →
  Claude, l'aide de `--mcp` et le README disent « rien modifier, sauf écrire l'analyse du bilan du mois » ; README :
  « (24 outils) » et le lot 6 dans la liste « livré ». CHANGELOG 0.6.0 (date du jour).

- [ ] **Step 1: Tests** : `test_api_navigation` (`p["lot"] <= 6`) ; parcours : étape « voir clair » (Tableau de
  bord → bandeau ; Charges → calendrier ; Épargne → patrimoine ; Bilan → tuiles ; Aide → les quatre fiches, et
  « sauf » dans la fiche Claude).
- [ ] **Step 2:** `uv run --quiet pytest -q tests/web/test_coquille.py tests/e2e/test_parcours.py` → FAIL.
- [ ] **Step 3: Écrire** l'Aide, les textes, la version, le CHANGELOG, le README.
- [ ] **Step 4:** suite complète `uv run --quiet pytest -q` → PASS ; `uv run --quiet ruff check` (aucun nouveau
  constat) ; `uv run --quiet python scripts/verifier_donnees.py` → OK.
- [ ] **Step 5: Commit** `git commit -m "Lot 6 : Aide, Claude et version 0.6.0"`.
