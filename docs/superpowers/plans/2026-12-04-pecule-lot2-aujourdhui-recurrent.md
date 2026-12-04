# Pécule — lot 2 (Aujourd'hui et récurrent) : plan de construction

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** livrer la version 0.2.0 de Pécule : Tableau de bord (indicateurs, douze mois, rapprochement, projection du
mois), Prévision, Charges (contrôle doublon, récurrences détectées), Revenus, Échelonnés ; leur reprise depuis le
classeur et leurs chiffres dans la comparaison.

**Architecture:** un module Python par calcul (`echeancier`, `recurrent`, `doublons`, `recurrences`, `echelonnes`,
`tableau_de_bord`, `projection`, `prevision`), chacun testé seul sur les exemples inventés de `docs/reference/`, puis
trois routeurs d'API et cinq pages. Tous les calculs prennent la date du jour en paramètre (`aujourd_hui`) : l'API
passe `date.today()`, la comparaison passe la date d'enregistrement du classeur. Les échelonnés ne sont plus des
lignes de charges : ils ont leurs dates et sortent seuls de l'échéancier.

**Tech Stack:** inchangée (Python ≥ 3.12, FastAPI, SQLite, openpyxl, JavaScript sans framework, ECharts déjà
embarqué dans `pecule/static/vendor/echarts.min.js`, pytest, Playwright). Aucune nouvelle dépendance.

**Spec:** `docs/superpowers/specs/2026-12-04-pecule-design.md` (§ 7, § 8 Tableau de bord, Prévision, Charges, Revenus,
Échelonnés, § 9, § 10, § 15). Règles de calcul : `docs/reference/tableau-de-bord.md`, `prevision.md`, `recurrent.md`,
`echeancier.md`, `reprise.md`, `epargne.md` (C18 seulement).

## Global Constraints

- **Montants en centimes entiers** partout (API comprise) ; soldes et écarts signés, montants d'opération positifs.
  Dates ISO `AAAA-MM-JJ`. Arrondi au centime « à l'Excel » : la moitié s'éloigne de zéro (`ROUND_HALF_UP`).
- Interface **en français**, tutoiement ; aucune ressource chargée depuis internet ; page lisible à **375 px** sans
  débordement horizontal (les grands tableaux défilent dans `.cp-defile`).
- **Aucune donnée personnelle dans le dépôt** : jeux d'essai inventés (Personne A / B, « … Exemple »), lancer
  `uv run --quiet python scripts/verifier_donnees.py` avant **chaque** commit. Le vrai classeur ne sert qu'aux
  vérifications de structure et de comparaison : n'afficher que des nombres de lignes, des types, des vrai/faux ;
  ne rien committer qui en vienne ; effacer les bases d'essai construites avec lui.
- Les catégories, sous-catégories, comptes et périodicités sont désignés **par leur nom** (comme au lot 1) : tout
  renommage se propage, toute suppression d'une valeur utilisée est refusée (`EnUsage`).
- Toute écriture passe par `db.transaction` et note une action (`actions.noter`) ; auteur et date sur chaque ligne.
- Les pages se rechargent sur le sélecteur d'année global (`parametres.annee`).
- Commits en français, terminés par les lignes d'attribution de la session.

## Review Focus

1. **Jour de prélèvement 29, 30 ou 31 dans un mois court**, et échelonné commencé un 31 : la charge tombe le dernier
   jour du mois, l'échéance du 31/01 tombe le 28/02 — ni perdue ni décalée au mois suivant.
   → `test_jour_31_tombe_le_dernier_jour_de_fevrier` (tâche 7), `test_echeance_du_31_en_fevrier` (tâche 5).
2. **Journal pas encore importé ce mois-ci, journal vide, aucun compte courant** : la projection projette tout le mois
   (frontière avant le 1er), le tableau de bord s'affiche avec des zéros et dit quoi faire — jamais d'erreur 500.
   → `test_projection_journal_en_retard`, `test_tableau_de_bord_sans_operations_ni_compte` (tâches 7 et 6).
3. **Une catégorie, un compte ou une périodicité renommés ou supprimés alors qu'une charge, un échelonné, un réglage
   de prévision ou le rapprochement s'en servent** : le renommage suit partout, la suppression est refusée.
   → `test_renommages_suivis_par_le_recurrent`, `test_suppressions_refusees_si_utilise` (tâche 1).
4. **Un total qui ne se divise pas** (100 € en 3 fois) : 33,33 par échéance, reste 33,34 après deux échéances, 0
   une fois soldé ; jamais de reste négatif. → `test_reste_a_payer_garde_les_centimes` (tâche 5).
5. **Une année choisie qui n'est pas l'année en cours** (passée ou future) : la prévision est toute « Réalisé » ou
   toute « À venir », le solde cumulé part du bon solde ; la projection, elle, reste sur le mois réel.
   → `test_prevision_annee_passee_tout_realise`, `test_prevision_annee_future` (tâche 8).

---

## Structure des fichiers

```
pecule/
  migrations/0002_recurrent.sql   charges, revenus, échelonnés, prévision, rapprochements
  echeancier.py        « dû au mois m », échéances des échelonnés, échéancier d'un mois
  recurrent.py         charges et revenus : liste, saisie, coût annuel, synthèse
  doublons.py          contrôle doublon des charges
  recurrences.py       récurrences détectées : plan, puis application
  echelonnes.py        paiements en plusieurs fois
  tableau_de_bord.py   indicateurs, douze mois, solde du compte, rapprochement
  projection.py        projection du mois en cours, jour par jour
  prevision.py         prévision annuelle
  web/api_recurrent.py, web/api_tableau_de_bord.py, web/api_prevision.py
  static/js/graphiques.js           habillage ECharts (adapté de foulee:foulee/static/js/charts.js)
  static/js/pages/tableau-de-bord.js, prevision.js, charges.js, revenus.js, echelonnes.js
  static/js/pages/recurrent-table.js   tableau éditable commun aux charges et aux revenus
```

---

### Task 1: Schéma 0002, échéancier et références par nom

**Files:**
- Create: `pecule/migrations/0002_recurrent.sql`, `pecule/echeancier.py`, `tests/test_echeancier.py`
- Modify: `pecule/argent.py`, `pecule/classement.py:22-27`, `pecule/referentiels.py`
- Test: `tests/test_argent.py`, `tests/test_referentiels.py`, `tests/test_db.py`

**Interfaces:**
- Produces (schéma, montants en centimes, audit `cree_par/cree_le/modifie_par/modifie_le` comme `operations`) :
  - `charges` : `id, libelle NOT NULL <> '', categorie, sous_categorie, montant INTEGER NULL >= 0, periodicite TEXT
    NOT NULL DEFAULT '', jour INTEGER NULL 1..31, commentaire, projection 0/1 DEFAULT 1, prevision 0/1 DEFAULT 1,
    libelle_bancaire DEFAULT '', premier_mois INTEGER NULL 1..12, doublon_verifie 0/1 DEFAULT 0, ordre` ;
  - `revenus` : `id, libelle, categorie, sous_categorie, montant, periodicite, jour, commentaire, projection, ordre` ;
  - `echelonnes` : `id, marchand NOT NULL <> '', montant_total INTEGER > 0, echeances INTEGER 2..24,
    premiere_echeance TEXT NOT NULL, categorie, sous_categorie, paye_via TEXT DEFAULT ''` ;
  - `prevision_modes (annee, mois 1..12, mode IN ('Auto','Réel','Simulation'), PK (annee, mois))` ;
  - `prevision_reglages (annee, poste, categorie DEFAULT '', valeur INTEGER NOT NULL, PK (annee, poste, categorie))` ;
  - `prevision_saisies (annee, poste, categorie DEFAULT '', mois 1..12, valeur INTEGER NOT NULL, PK (annee, poste,
    categorie, mois))` — `poste` ∈ `revenu`, `autres_revenus`, `charges`, `budget`, `debits_differes` ;
    `categorie` renseignée pour `revenu` et `budget` seulement ;
  - `rapprochements (compte TEXT PRIMARY KEY, solde_depart INTEGER NOT NULL DEFAULT 0, solde_releve INTEGER NULL,
    modifie_par, modifie_le)` ; le compte suivi est `meta.compte_rapproche`.
- Produces: `argent.diviser(total: int, n: int) -> int` (centimes, moitié vers le haut, comme `ARRONDI(total/n; 2)`).
- Produces: `classement.TABLES_NOMMEES` += `("charges", …)`, `("revenus", …)`, `("echelonnes", …)` ;
  `classement.TABLES_CATEGORIE: list[tuple[str, str]] = [("prevision_reglages", "categorie"),
  ("prevision_saisies", "categorie")]`, renommées avec la catégorie partout où `TABLES_NOMMEES` l'est
  (`referentiels.enregistrer_categorie`, le reclassement en masse de `classement`).
- Produces: renommer une périodicité met à jour `charges.periodicite` et `revenus.periodicite` ; renommer un compte met
  à jour `echelonnes.paye_via`, `rapprochements.compte` et `meta.compte_rapproche` ; `supprimer_categorie`,
  `supprimer_sous_categorie`, `supprimer_compte`, `supprimer_periodicite` comptent aussi charges, revenus,
  échelonnés (et le rapprochement pour un compte) avant de lever `EnUsage`.
- Produces (`pecule/echeancier.py`, règles de `docs/reference/echeancier.md`) :
  - `@dataclass Rythme(occurrences: int, premier_mois: int, pas: int)` ;
  - `rythme(periodicite: dict | None, premier_mois: int | None = None) -> Rythme` — `periodicite` est une ligne de
    `referentiels.lister_periodicites` (None = inconnue → occ 0) ; premier mois : celui donné, sinon celui de la
    périodicité, sinon 1 ; pas : 0 si occ = 0, 1 si `mois_consecutifs`, `12 / occ` si entier, sinon 1 ;
  - `du(r: Rythme, mois: int) -> bool` : `k = (mois − premier) mod 12 ; pas > 0 et k mod pas = 0 et k / pas < occ` ;
  - `plus_mois(d: date, n: int) -> date` (anniversaire mensuel, ramené au dernier jour d'un mois court) ;
  - `@dataclass Echeance(origine: str, id: int, libelle: str, categorie: str, sous_categorie: str, montant: int,
    jour: int | None)` — `origine` ∈ `charge`, `revenu`, `echelonne` ;
  - `echeances_echelonne(e: dict) -> list[tuple[date, int]]` : `n` dates `plus_mois(1re, k)`, montant
    `diviser(total, n)` chacune ;
  - `du_au_mois(conn, annee: int, mois: int, *, quoi: str, pour: str) -> list[Echeance]` — `quoi` ∈ `charges`,
    `revenus` ; `pour` ∈ `projection`, `prevision` : les charges (ou revenus) dont la case `pour` n'est pas à 0, dues
    au mois (charge : son `premier_mois` d'abord), montant non nul ; pour les charges s'ajoutent les échéances
    d'échelonnés tombant en (`annee`, `mois`), jour = jour de l'échéance.

- [ ] **Step 1: Tests de l'échéancier** (`tests/test_echeancier.py`) : le tableau du § 3 d'`echeancier.md` ligne à
  ligne (Mensuel 12/janvier → tous ; Trimestriel 4/août → 8, 11, 2, 5 ; Semestriel 2/janvier → 1, 7 ; Annuel 1/mars → 3 ;
  Mensuel (10 mois) dès mars → 3 à 12 ; Mensuel (4 mois) 4/septembre consécutifs → 9 à 12 ; 5 par an → 1 à 5),
  `test_periodicite_inconnue_jamais_due`, `test_premier_mois_de_la_charge_prioritaire`,
  `test_exemple_assurance_trimestrielle` (90 € le 12, 1er mois août : due en novembre, pas en décembre),
  `test_echelonne_finit_et_ne_revient_pas` (240 € en 4 fois dès le 10/11/2026 : novembre et décembre 2026, janvier
  et février 2027, rien en novembre 2027), `test_du_au_mois_respecte_projection_et_prevision`.
- [ ] **Step 2: Tests des références** : `test_diviser_arrondit_comme_excel` (`diviser(10000, 3) == 3333`,
  `diviser(1000, 8) == 125`, `diviser(5, 2) == 3`), `test_migration_0002_cree_les_tables`,
  `test_renommages_suivis_par_le_recurrent` (catégorie, sous-catégorie, compte, périodicité renommés → charge,
  revenu, échelonné, réglage et saisie de prévision, rapprochement et `meta.compte_rapproche` suivent),
  `test_suppressions_refusees_si_utilise` (catégorie d'une charge, compte payeur d'un échelonné, périodicité d'un
  revenu → `EnUsage`).
- [ ] **Step 3:** `uv run --quiet pytest -q tests/test_echeancier.py tests/test_referentiels.py tests/test_argent.py tests/test_db.py`
  → FAIL (modules et tables absents).
- [ ] **Step 4: Écrire** la migration, `echeancier.py`, `diviser`, les propagations.
- [ ] **Step 5:** même commande → PASS ; `uv run --quiet pytest -q` → tout vert.
- [ ] **Step 6: Commit** `git commit -m "Schéma du récurrent et échéancier"`.

---

### Task 2: Charges et revenus

**Files:**
- Create: `pecule/recurrent.py`, `pecule/web/api_recurrent.py`, `tests/test_recurrent.py`, `tests/web/test_api_recurrent.py`
- Modify: `pecule/web/app.py` (routeur)

**Interfaces:**
- Consumes: `echeancier.rythme`, `echeancier.echeances_echelonne`, `referentiels.lister_periodicites`.
- Produces: `QUOI = ("charges", "revenus")` ;
  `lister(conn, quoi: str) -> list[dict]` — chaque ligne : ses colonnes + `occurrences: int | None` (None si
  périodicité inconnue), `cout_annuel: int | None` (`montant × occ`), `cout_mensuel: int | None`
  (`diviser(cout_annuel, 12)`), `cree_par_nom`, `modifie_par_nom` ; ordre = `ordre, id` ;
  `enregistrer(conn, personne_id, quoi: str, *, id: int | None, champs: dict) -> int` — champs acceptés : ceux de la
  table (sans `doublon_verifie`) ; libellé obligatoire, montant ≥ 0 ou vide, jour 1..31 ou vide, 1er mois 1..12 ou
  vide, périodicité vide ou connue (sinon `ValueError("Périodicité inconnue : ajoute-la dans Réglages →
  Périodicités.")`) ; une charge modifiée garde son `doublon_verifie` ;
  `supprimer(conn, personne_id, quoi: str, id: int) -> None` ;
  `synthese(conn, annee: int) -> dict` : `total_annuel`, `total_mensuel`, `par_categorie: list[{categorie, annuel}]`
  (décroissant), `plus_lourdes: list[{libelle, categorie, annuel, origine}]` (12 au plus) — les échelonnés y entrent
  pour la somme de leurs échéances tombant dans `annee`, libellé `Échelonné : <marchand> (<n> fois)` ;
  `charges_fixes_annuelles(conn, annee: int) -> int` = `synthese(...)["total_annuel"]` ;
  `total_revenus_annuel(conn) -> int` (Σ coût annuel des revenus, cellule G26).
- API (`/api`, personne connectée) : `GET /charges`, `POST /charges` (création), `PUT /charges/{id}`,
  `DELETE /charges/{id}`, mêmes routes sous `/revenus` ; `GET /charges/synthese?annee=`.

- [ ] **Step 1: Tests** : `test_cout_annuel_et_mensualise` (exemples de `recurrent.md` : 15 € mensuel → 180 €/an,
  15 €/mois ; 90 € trimestriel → 360 €/an, 30 €/mois), `test_periodicite_inconnue_cout_vide_compte_zero`,
  `test_enregistrer_valide_les_champs` (jour 32, 1er mois 13, montant négatif, libellé vide, périodicité inconnue →
  `ValueError` avec le message), `test_modifier_garde_doublon_verifie`, `test_synthese_par_categorie_et_plus_lourdes`
  (avec un échelonné de l'année), `test_api_charges_crud` et `test_api_revenus_crud` (création, lecture, 400 sur une
  saisie invalide, suppression, action notée).
- [ ] **Step 2:** `uv run --quiet pytest -q tests/test_recurrent.py tests/web/test_api_recurrent.py` → FAIL.
- [ ] **Step 3: Écrire** `recurrent.py` et les routes.
- [ ] **Step 4:** même commande → PASS.
- [ ] **Step 5: Commit** `git commit -m "Charges et revenus récurrents"`.

---

### Task 3: Contrôle doublon des charges

**Files:**
- Create: `pecule/doublons.py`, `tests/test_doublons.py`
- Modify: `pecule/recurrent.py` (alertes dans `lister`), `pecule/web/api_recurrent.py`, `tests/web/test_api_recurrent.py`

**Interfaces:**
- Produces: `normaliser(libelle: str) -> str` (majuscules, sans accents, tout hors `A-Z0-9` → espace, espaces réduits) ;
  `verdict(a: dict, b: dict) -> str | None` — le premier qui s'applique, avec ces textes affichés : `Doublon`
  (normalisés égaux), `Très probable` (les deux ≥ 6 caractères et l'un contient l'autre), `À vérifier` (≥ 2 mots de
  4 lettres ou plus en commun), `Même montant et catégorie` (montant > 0, même montant, même périodicité, même
  catégorie) ;
  `alertes(conn) -> dict[int, list[dict]]` : charge → `[{autre_id, autre_libelle, verdict}]`, seulement entre
  charges dont `doublon_verifie = 0` ;
  `ecarter(conn, personne_id, charge_id: int) -> None` (« C'est voulu » : `doublon_verifie = 1`) ;
  `reafficher(conn, personne_id) -> int` (remet toutes les charges à 0, rend le nombre).
- `recurrent.lister(conn, "charges")` ajoute `alertes` à chaque ligne.
- API : `POST /charges/{id}/voulu`, `POST /charges/doublons/reafficher`.

- [ ] **Step 1: Tests** : `test_normaliser` (`"Abonnement  télé-vision (n°2)"` → `"ABONNEMENT TELE VISION N 2"`),
  un test par verdict dont l'exemple de `recurrent.md` (« Assurance auto exemple » / « Assurance auto » →
  `Très probable`), `test_premier_verdict_l_emporte`, `test_charge_verifiee_hors_controle`,
  `test_reafficher_remet_les_alertes`, `test_api_c_est_voulu`.
- [ ] **Step 2:** `uv run --quiet pytest -q tests/test_doublons.py tests/web/test_api_recurrent.py` → FAIL.
- [ ] **Step 3: Écrire.** **Step 4:** → PASS.
- [ ] **Step 5: Commit** `git commit -m "Contrôle doublon permanent des charges"`.

---

### Task 4: Récurrences détectées

**Files:**
- Create: `pecule/recurrences.py`, `tests/test_recurrences.py`
- Modify: `pecule/web/api_recurrent.py`, `tests/web/test_api_recurrent.py`

**Interfaces:**
- Consumes: `recurrent.enregistrer`, `referentiels.enregistrer_periodicite`, `journal.derniere_date`.
- Produces: `@dataclass Groupe(libelle: str, nombre: int, montant: int, jour: int, categorie: str,
  sous_categorie: str, periodicite: str, premier_mois: int, operations: list[int])` ;
  `detecter(conn) -> list[Groupe]` — dépenses des **12 mois** qui finissent à la dernière date du journal, groupées par
  `upper(strip(libelle))` ; un groupe d'au moins 3 lignes est retenu si la médiane des écarts tombe dans le tableau
  de `recurrent.md` § 4 (25-35 Mensuel, 50-70 Bimestriel, 80-100 Trimestriel, 160-200 Semestriel, 340-380 Annuel) ;
  s'y ajoutent les libellés dont des dépenses sont marquées récurrentes (périodicité `Mensuel` à défaut) ; montant =
  médiane (moyenne des deux du milieu pour un nombre pair, `diviser`) ; jour = le plus fréquent, le plus petit à
  égalité ; catégorie = celle de la ligne la plus récente ; `premier_mois` = mois de la ligne la plus récente ;
  `plan(conn) -> dict` : `{"a_mettre_a_jour": [{groupe, charge_id, charge_libelle, changements: {champ: [avant,
  après]}}], "a_jour": [...], "a_creer": [{groupe, charge: dict}], "laisses": [{groupe, raison}]}` — la charge est
  celle dont le libellé bancaire (non vide, en majuscules) est contenu dans le libellé ; plusieurs → laissé
  (« plusieurs charges partagent ce libellé bancaire ») ; aucune → celle dont le libellé égale le libellé du groupe
  (sans casse) ou dont le commentaire le contient ; aucune → à créer (libellé en casse de titre, Projection et
  Prévision oui, libellé bancaire = libellé, commentaire `Créée depuis le journal le JJ/MM/AAAA`, `premier_mois` du
  groupe si la périodicité n'est pas mensuelle) ; mise à jour = montant, périodicité, jour seulement ;
  `appliquer(conn, personne_id, libelles: list[str]) -> dict` (`mis_a_jour`, `crees`) : recalcule le plan, n'écrit que
  les libellés choisis, crée la périodicité standard manquante (Mensuel 12 consécutifs, Bimestriel 6, Trimestriel 4,
  Semestriel 2, Annuel 1), passe les lignes du groupe à `recurrente = 1`, une transaction, une action notée.
- API : `GET /charges/recurrences` (le plan), `POST /charges/recurrences` `{libelles: [...]}`.

- [ ] **Step 1: Tests** : `test_exemple_abonnement` (`ABONNEMENT EXEMPLE` les 5/01, 4/02, 5/03, 6/04 à 9,99 → Mensuel,
  999, jour 5), `test_moins_de_trois_lignes_ignore`, `test_ecart_irregulier_ignore`,
  `test_mediane_paire_et_jour_le_plus_petit_a_egalite`, `test_reconnait_par_libelle_bancaire`,
  `test_libelle_bancaire_partage_laisse_de_cote`, `test_repli_sur_nom_ou_commentaire`,
  `test_appliquer_seulement_les_choisis`, `test_appliquer_cree_la_periodicite_manquante`,
  `test_fenetre_de_douze_mois`, `test_api_plan_puis_appliquer`.
- [ ] **Step 2:** `uv run --quiet pytest -q tests/test_recurrences.py tests/web/test_api_recurrent.py` → FAIL.
- [ ] **Step 3: Écrire.** **Step 4:** → PASS.
- [ ] **Step 5: Commit** `git commit -m "Récurrences détectées : plan, puis mise à jour des charges"`.

---

### Task 5: Échelonnés

**Files:**
- Create: `pecule/echelonnes.py`, `tests/test_echelonnes.py`
- Modify: `pecule/web/api_recurrent.py`, `tests/web/test_api_recurrent.py`

**Interfaces:**
- Consumes: `echeancier.plus_mois`, `argent.diviser`.
- Produces: `ajouter(conn, personne_id, champs: dict) -> int` — contrôles dans l'ordre d'A12, premier qui échoue :
  `Indique le marchand.`, `Le montant total doit être positif.`, `Le nombre d'échéances va de 2 à 24.`,
  `Indique la date de la 1re échéance.`, `Choisis une catégorie.` ; `modifier(conn, personne_id, id, champs)`,
  `supprimer(conn, personne_id, id)` ;
  `apercu(montant_total: int, echeances: int, premiere: date) -> dict` (`montant_echeance`, `derniere`) ;
  `etat(e: dict, aujourd_hui: date) -> dict` — `montant_echeance` = `diviser(total, n)`, `derniere` =
  `plus_mois(1re, n − 1)`, `payees = min(n, max(0, mois_ecoules + (1 si jour d'aujourd'hui ≥ jour de la 1re)))`,
  `reste` = 0 si soldé sinon `total − payees × montant_echeance`, `avancement = payees / n`, `statut` ∈ `Soldé`,
  `À venir`, `En cours`, `prochaine` = `plus_mois(1re, payees)` ou None si soldé ;
  `lister(conn, aujourd_hui: date) -> dict` : `plans` (en cours et à venir d'abord, puis soldés), `totaux`
  (`total`, `reste`, `mensualites_en_cours`, `avancement` = `1 − reste / total`, `en_cours`, `prochaine`).
- API : `GET /echelonnes`, `POST /echelonnes`, `PUT /echelonnes/{id}`, `DELETE /echelonnes/{id}`,
  `GET /echelonnes/apercu?montant_total=&echeances=&premiere=`.

- [ ] **Step 1: Tests** : `test_exemple_240_en_4_fois` (le 15/03/2026 : 2 payées, reste 12 000, En cours, prochaine
  10/04/2026), `test_a_venir_puis_solde`, `test_reste_a_payer_garde_les_centimes` (10 000 en 3 : 3 333 ; reste 3 334
  après 2 ; 0 soldé), `test_echeance_du_31_en_fevrier` (1re 31/01 → 2e 28/02, 3e 31/03), `test_controles_dans_l_ordre`
  (chaque message), `test_totaux`, `test_api_ajouter_et_lister`.
- [ ] **Step 2:** `uv run --quiet pytest -q tests/test_echelonnes.py tests/web/test_api_recurrent.py` → FAIL.
- [ ] **Step 3: Écrire.** **Step 4:** → PASS.
- [ ] **Step 5: Commit** `git commit -m "Paiements échelonnés"`.

---

### Task 6: Tableau de bord — indicateurs, douze mois, rapprochement

**Files:**
- Create: `pecule/tableau_de_bord.py`, `pecule/web/api_tableau_de_bord.py`, `tests/test_tableau_de_bord.py`,
  `tests/web/test_api_tableau_de_bord.py`
- Modify: `pecule/web/app.py`

**Interfaces:**
- Consumes: `recurrent.charges_fixes_annuelles`, `referentiels.compte_courant`.
- Produces: `compte_suivi(conn) -> str | None` (`meta.compte_rapproche` s'il existe encore, sinon le compte courant) ;
  `solde_au(conn, compte: str, jour: date) -> int` (solde de départ du rapprochement + revenus − dépenses du compte
  datés avant `jour`, sans filtre budget) ;
  `indicateurs(conn, annee: int) -> dict` : `revenus`, `depenses`, `solde`, `taux_epargne` (float ou None),
  `charges_fixes`, `part_charges_fixes` (float ou None), `reste_a_vivre` (`diviser(revenus − charges_fixes, 12)`),
  `verse_epargne` (dépenses − revenus de l'année des catégories de nature `Épargne`, sans filtre budget — `epargne.md`
  C18), `epargne_estimee: None` (arrive avec la page Épargne, lot 4) ;
  `douze_mois(conn, annee: int, compte: str | None) -> dict` : `mois: list[{mois, revenus, depenses, solde, taux,
  solde_compte}]` (vision budget ; `solde_compte` = `solde_au(compte, 1er du mois suivant)`, None sans compte),
  `total: {revenus, depenses, solde, taux}` ;
  `rapprochement(conn, compte: str | None) -> dict` : `compte`, `solde_depart`, `revenus_pointes`,
  `depenses_pointees`, `solde_theorique`, `solde_releve`, `ecart` (None sans relevé), `non_pointees` — sur tout le
  journal ; `enregistrer_rapprochement(conn, personne_id, compte: str, solde_depart: int, solde_releve: int | None)`
  (compte connu, sinon `ValueError` ; devient `meta.compte_rapproche`).
- API : `GET /api/tableau-de-bord?annee=` → `{compte, comptes, indicateurs, douze_mois, rapprochement, projection}`
  (`projection` ajouté par la tâche 7, None d'ici là) ; `PUT /api/rapprochement`.

- [ ] **Step 1: Tests** : `test_indicateurs_exemple` (revenus 30 000 €, dépenses 27 000 €, charges fixes 9 000 € →
  solde 3 000, taux 10 %, part 33,3 %, reste à vivre 1 750 €), `test_budget_non_exclu_des_indicateurs`,
  `test_verse_epargne_par_nature`, `test_solde_du_compte_exemple` (départ 1 000, janvier +2 450 / −2 050 → 1 400 ;
  mois futurs plats ; opérations d'avant l'année comptées), `test_rapprochement_exemple` (départ 1 000, pointé +5 000
  / −4 600, relevé 1 380 → théorique 1 400, écart 20), `test_tableau_de_bord_sans_operations_ni_compte` (zéros,
  `compte` None, pas d'exception), `test_api_tableau_de_bord`, `test_api_rapprochement_compte_inconnu_400`.
- [ ] **Step 2:** `uv run --quiet pytest -q tests/test_tableau_de_bord.py tests/web/test_api_tableau_de_bord.py` → FAIL.
- [ ] **Step 3: Écrire.** **Step 4:** → PASS.
- [ ] **Step 5: Commit** `git commit -m "Tableau de bord : indicateurs, douze mois, rapprochement"`.

---

### Task 7: Projection du mois en cours

**Files:**
- Create: `pecule/projection.py`, `tests/test_projection.py`
- Modify: `pecule/web/api_tableau_de_bord.py`, `tests/web/test_api_tableau_de_bord.py`

**Interfaces:**
- Consumes: `tableau_de_bord.solde_au`, `echeancier.du_au_mois`, `journal.derniere_date`.
- Produces: `projeter(conn, compte: str | None, aujourd_hui: date) -> dict | None` (None sans compte) :
  `debut` (1er du mois d'`aujourd_hui`), `solde_debut` (`solde_au(compte, debut)`), `frontiere` (dernière date de
  tout le journal, None si vide), `jours: list[{jour, date, enregistre, revenus_prevus, charges_prevues,
  debits_differes, solde}]` (règles de `tableau-de-bord.md` § 4 : réel jusqu'à la frontière incluse, projeté après ;
  le dernier jour du mois prend aussi les jours 29, 30, 31 absents ; débits différés = dépenses − revenus des autres
  comptes dont la date de règlement est ce jour) ; `enregistre`, `revenus_a_venir`, `charges_a_venir`,
  `debits_a_venir`, `fin_de_mois`, `point_bas`, `point_bas_le` (premier jour atteint), `decouvert` (du compte),
  `a_venir: list[{date, libelle, montant, genre}]` (genre ∈ `revenu`, `charge`, `debit_differe`), `sans_jour:
  list[str]` (charges dues ce mois sans jour de prélèvement : hors projection, signalées).
- `GET /api/tableau-de-bord` remplit `projection` avec `projeter(conn, compte, date.today())`.

- [ ] **Step 1: Tests** : `test_exemple_du_mois_de_30_jours` (journal à jour au 10, départ 800, −300 enregistré,
  salaire 2 450 le 28, loyer 700 le 15 → fin 2 250, point bas −200 le 15), `test_frontiere_est_la_derniere_date`
  (un prélèvement prévu le 5, journal à jour au 8, aucune ligne le 5 → pas compté),
  `test_jour_31_tombe_le_dernier_jour_de_fevrier`, `test_projection_journal_en_retard` (frontière au mois précédent
  → tout le mois projeté), `test_debits_differes_des_autres_comptes`, `test_echelonne_dans_la_projection`,
  `test_charge_sans_jour_signalee`, `test_projection_non_cochee_exclue`.
- [ ] **Step 2:** `uv run --quiet pytest -q tests/test_projection.py tests/web/test_api_tableau_de_bord.py` → FAIL.
- [ ] **Step 3: Écrire.** **Step 4:** → PASS.
- [ ] **Step 5: Commit** `git commit -m "Projection du mois en cours"`.

---

### Task 8: Prévision annuelle

**Files:**
- Create: `pecule/prevision.py`, `pecule/web/api_prevision.py`, `tests/test_prevision.py`, `tests/web/test_api_prevision.py`
- Modify: `pecule/web/app.py`, `pecule/static/js/pages/reglages-referentiels.js` (libellé de la case)

**Interfaces:**
- Consumes: `tableau_de_bord.compte_suivi`, `tableau_de_bord.solde_au`, `echeancier.du_au_mois`.
- Produces: `@dataclass Poste(poste: str, categorie: str, libelle: str, groupe: str)` ;
  `postes(conn) -> list[Poste]` : une ligne `revenu` par catégorie de type `Revenu` cochée « budget variable »
  (ordre du référentiel), `autres_revenus` (« Autres revenus »), `charges` (« Charges cochées Prévision »), une ligne
  `budget` par autre catégorie cochée, `debits_differes` (« Débits différés en attente »). La case « Budget variable »
  d'une catégorie de type Revenu s'affiche « Ligne à part dans la prévision ».
  `calculer(conn, annee: int, aujourd_hui: date) -> dict` (règles de `prevision.md`) :
  `mois: list[{mois, statut, mode, mode_applique, controle_ok}]` — statut par rapport à `aujourd_hui` (année passée :
  tout `Réalisé`, future : tout `À venir`) ; mode par défaut `Auto` ;
  `lignes: list[{poste, categorie, libelle, groupe, valeurs: [12], saisies: [12 bool], total, reglage, moyenne}]`
  — Réel : journal en vision budget (`autres_revenus` et `charges` sont des restes) ; Simulation : la saisie du mois,
  sinon `charges` = échéancier du mois (`du_au_mois(..., quoi="charges", pour="prevision")`), les autres = réglage (0
  sans réglage) ; débits différés réels = dépenses − revenus des autres comptes que le compte suivi, datés au plus
  tard le dernier jour du mois et réglés après ; `moyenne` = moyenne des mois en Réel (`diviser`), None sinon ;
  `totaux: {revenus, budgets, sorties, solde, solde_cumule, marge, decouvert}` (listes de 12) — solde cumulé :
  `Réalisé` → `solde_au(compte, 1er du mois suivant)`, `En cours` → solde au 1er du mois + solde du mois, `À venir`
  → précédent (`solde_au(compte, 1er janvier)` avant janvier) + solde du mois ; marge = cumulé − débits différés −
  échéancier du mois suivant (décembre : janvier de l'année suivante) ; découvert = −découvert du compte ;
  `synthese: {depart, fin_annee, marge_min, marge_min_mois, decouvert, reste_avant_decouvert}` (départ = solde au 1er
  du mois en cours pour l'année en cours, au 1er janvier sinon) ;
  `regler_mode(conn, personne_id, annee, mois, mode) -> int` (efface les saisies du mois si le mode change ; rend leur
  nombre) ; `regler_poste(conn, personne_id, annee, poste, categorie, valeur: int | None)` (refusé pour `charges`) ;
  `saisir(conn, personne_id, annee, poste, categorie, mois, valeur: int | None)` (None efface ; refusé si le mode
  appliqué du mois est Réel : « Ce mois est en réel : passe-le en simulation pour saisir par-dessus. »).
  Ligne Contrôle : `controle_ok` = en Réel, total des revenus et total des sorties égaux au journal du mois ; vrai par
  construction tant que le calcul est juste (garde-fou).
- API : `GET /api/prevision?annee=`, `PUT /api/prevision/mode`, `PUT /api/prevision/reglage`,
  `PUT /api/prevision/saisie`.

- [ ] **Step 1: Tests** : `test_exemple_mois_futur_en_simulation` (revenus 2 600 + 100 + 50, échéancier 1 300, budgets
  1 100 → sorties 2 400, solde +350, cumulé 1 700 → 2 050 ; débits 400, mois suivant 1 300 → marge 350),
  `test_auto_reel_avant_simulation_ensuite`, `test_reel_les_restes`, `test_saisie_par_dessus_puis_effacee_au_changement_de_mode`,
  `test_saisie_refusee_en_reel`, `test_reglage_refuse_pour_les_charges`, `test_marge_de_decembre_lit_janvier`,
  `test_moyenne_des_mois_reels`, `test_synthese` (marge la plus faible et son mois, reste avant découvert),
  `test_prevision_annee_passee_tout_realise`, `test_prevision_annee_future`, `test_controle_ok_en_reel`,
  `test_api_prevision` (lecture, mode, réglage, saisie, 400).
- [ ] **Step 2:** `uv run --quiet pytest -q tests/test_prevision.py tests/web/test_api_prevision.py` → FAIL.
- [ ] **Step 3: Écrire.** **Step 4:** → PASS.
- [ ] **Step 5: Commit** `git commit -m "Prévision annuelle"`.

---

### Task 9: Foyer fictif et classeur fictif du lot 2

**Files:**
- Modify: `pecule/demo/foyer.py`, `pecule/demo/classeur.py`, `tests/demo/` (test du foyer)

**Interfaces:**
- Produces (`FoyerFictif`) : `charges: list[dict]` (une douzaine, colonnes de la table `charges` ; dont deux qui se
  ressemblent pour le contrôle doublon, une `VÉRIFIÉ`, une trimestrielle avec 1er mois, une sans libellé bancaire),
  `revenus: list[dict]` (les deux salaires, mensuels, jour 27 et 28), `echelonnes: list[dict]` (un soldé, un en
  cours au 30/11/2026), `prevision: dict` (`annee` 2026, `modes` {mois: mode} avec novembre en `Simulation`,
  `reglages` {(poste, categorie): centimes}, `saisies` {(poste, categorie, mois): centimes} dont une en décembre),
  `rapprochement: dict` (`compte` « Compte courant », `solde_depart`, `solde_releve`). « Salaires » et
  « Remboursements » deviennent des lignes à part de la prévision (drapeau `budget_variable`).
- Produces (`demo.classeur.fabriquer`) : écrit `tblCharges` (et pour chaque échelonné sa ligne `Échelonné : <marchand>
  (<n> fois)` comme le vrai), `tblRevenus`, *Échelonnés* (lignes 16 et suivantes, M = numéro de ligne de la
  charge), *Prévision annuelle* (A16, A17 = les deux catégories de revenu, A18 « Autres revenus », A22, A25:A33, modes
  B12:M12, réglages colonne O, saisies en constantes et **formules ailleurs** dans B16:M40, par exemple `=0`),
  *Tableau de bord* C32, C33, C37 ; et pose `wb.properties.modified = datetime(2026, 12, 2, 9, 0)`.
  Constante `DATE_DU_CLASSEUR = date(2026, 12, 2)`.

- [ ] **Step 1: Tests** : `test_foyer_lot2_coherent` (chaque catégorie, périodicité et compte cités existent ; les
  échelonnés sont l'un soldé, l'autre en cours à `DATE_DU_CLASSEUR`), `test_classeur_fictif_lot2_a_la_forme_du_vrai`
  (tables `tblCharges` A4:O… et `tblRevenus`, lignes `Échelonné :`, constantes et formules dans B16:M40 de la
  prévision, date d'enregistrement).
- [ ] **Step 2:** `uv run --quiet pytest -q tests/demo` → FAIL. **Step 3: Écrire.** **Step 4:** → PASS ; toute la suite
  verte (la démo reste comparée tout en vert sur les blocs du lot 1).
- [ ] **Step 5: Commit** `git commit -m "Foyer fictif : charges, revenus, échelonnés, prévision, rapprochement"`.

---

### Task 10: Reprise du lot 2

**Files:**
- Modify: `pecule/reprise/classeur.py`, `pecule/reprise/appliquer.py`, `pecule/static/js/pages/reglages-reprise.js`,
  `tests/reprise/test_classeur.py`, `tests/reprise/test_appliquer.py`

**Interfaces:**
- Consumes: `docs/reference/reprise.md` (Récurrent, Prévision annuelle, Rapprochement).
- Produces: `DonneesClasseur` gagne `charges`, `revenus`, `echelonnes` (listes de dicts aux colonnes des tables),
  `prevision: dict | None` (`annee`, `modes`, `reglages`, `saisies` comme le foyer fictif), `rapprochement: dict |
  None` ; `ouvrir(chemin, *, formules: bool = False)` ouvre en plus, si demandé, une lecture `data_only=False,
  read_only=True` pour savoir quelles cellules sont des formules ; `lire` lit :
  - `tblCharges` par en-têtes (clé A) ; une ligne `Échelonné :` n'est pas une charge, mais sa catégorie et sa
    sous-catégorie sont gardées par numéro de ligne de feuille pour les plans ; K `VÉRIFIÉ` → `doublon_verifie` ;
    L, M : `Non` → 0, sinon 1 ; O nom de mois → 1..12 ; périodicité hors liste gardée telle quelle et signalée ;
  - `tblRevenus` (clé A) ;
  - *Échelonnés* A16:M35 (clé A) ; M ne désignant pas une ligne `Échelonné :` → plan sans catégorie, signalé ;
  - *Prévision annuelle* : année = `Paramètres!R9` ; modes B12:M12 ; réglages numériques O16:O18, O25:O33, O40 (O22
    ignoré) ; saisies = constantes numériques de B16:M18, B22:M22, B25:M33, B40:M40 (lignes 16, 17 → poste `revenu`
    de la catégorie nommée en A ; 18 → `autres_revenus` ; 22 → `charges` ; 25-33 → `budget` de la catégorie nommée en
    A ; 40 → `debits_differes`) ; les catégories nommées en A16, A17 reçoivent le drapeau comme celles d'A25:A33 ;
  - *Tableau de bord* C32 (compte), C33, C37.
- `appliquer` : `TABLES_REMPLACEES` += les tables du lot 2, `meta.compte_rapproche` réécrit ; `ENTITES` et l'aperçu
  comptent `charges`, `revenus`, `echelonnes`, `saisies_prevision` ; la page de reprise les affiche.

- [ ] **Step 1: Tests** : `test_lit_le_recurrent_du_faux_classeur` (autant de charges, revenus, échelonnés que le
  foyer ; les lignes `Échelonné :` ne sont pas des charges), `test_echelonne_sans_ligne_de_charge_signale`,
  `test_saisies_par_dessus_seulement_les_constantes`, `test_modes_et_reglages`, `test_rapprochement_repris`,
  `test_reprise_lot2_relancable` (deux reprises → mêmes nombres), `test_periodicite_hors_liste_gardee_et_signalee`.
- [ ] **Step 2:** `uv run --quiet pytest -q tests/reprise` → FAIL. **Step 3: Écrire.** **Step 4:** → PASS.
- [ ] **Step 5: Vérifier sur le vrai classeur** (sans rien committer, nombres seulement) :
  `uv run --quiet python -c "from pathlib import Path; from pecule.reprise.classeur import lire; d = lire(Path('$CLASSEUR')); print(len(d.charges), len(d.revenus), len(d.echelonnes), len(d.prevision['saisies']), d.rapprochement is not None, len(d.anomalies))"`
  → 30 charges, 3 revenus, 2 échelonnés, 6 saisies, `True` ; chaque anomalie nouvelle est comprise (types
  seulement).
- [ ] **Step 6: Commit** `git commit -m "Reprise du récurrent, de la prévision et du rapprochement"`.

---

### Task 11: Comparaison du lot 2

**Files:**
- Modify: `pecule/reprise/comparaison.py`, `pecule/demo/classeur.py`, `pecule/cli.py` (`preparer_demo`),
  `tests/reprise/test_comparaison.py`, `tests/test_cli.py`

**Interfaces:**
- Produces: `date_du_classeur(wb) -> date` (`wb.properties.modified`, sinon aujourd'hui) ; `Bloc.calculer` reçoit
  `(conn, annee, aujourd_hui)` (les trois blocs du lot 1 prennent ce paramètre sans s'en servir) ; `Bloc.cellules: Callable[[int], dict[str, str]] | None` (année → libellé →
  `"Feuille!A1"`) ; un bloc qui a des `cellules` lit le classeur par elles (pas de `lire_excel` à écrire).
  Blocs ajoutés (cellules de `tableau-de-bord.md`, `prevision.md`, `recurrent.md`) :
  **Indicateurs de l'année** += charges fixes (C10), reste à vivre (C12), versé sur l'épargne (C14) ;
  **Douze mois** += solde du compte (G16:G27) ; **Rapprochement** (C34, C35, C36, C38, C39 en nombre) ;
  **Projection du mois** (C49 à C54, C55, D55 et C56 en dates) ; **Prévision** (lignes 19, 37, 39, 41 de chaque mois,
  C4, C5, C6, C8) ; **Charges** (G45, H45, Q de chaque catégorie de P5:P34) ; **Revenus** (G26) ; **Échelonnés**
  (C37, I37, E37, K37 en nombre, L37 en date).
- Produces: `demo.classeur.valeurs_pecule(conn, annee: int, aujourd_hui: date) -> dict[str, object]` (cellule →
  valeur Excel : euros, datetime ou nombre) pour les blocs à `cellules` ; `preparer_demo` fabrique le classeur, le
  reprend dans une base temporaire, calcule `valeurs_pecule(..., DATE_DU_CLASSEUR)`, refabrique le classeur avec ces
  valeurs et celles de `valeurs_tableau_de_bord`, puis fait la vraie reprise.

- [ ] **Step 1: Tests** : `test_blocs_du_lot2_lus_par_cellules`, `test_comparaison_lot2_a_la_date_du_classeur`
  (un classeur fictif aux valeurs posées à la main pour la projection et les échelonnés : vert ; une saisie de
  prévision modifiée d'un centime → la ligne rouge avec l'écart), `test_demo_remplit_une_base_temporaire` reste vert
  sur **tous** les blocs.
- [ ] **Step 2:** `uv run --quiet pytest -q tests/reprise/test_comparaison.py tests/test_cli.py` → FAIL.
- [ ] **Step 3: Écrire.** **Step 4:** → PASS.
- [ ] **Step 5: Vérifier sur le vrai classeur** (base d'essai dans le scratchpad, effacée ensuite ; n'afficher que
  bloc, libellé générique et vrai/faux) : reprise puis `comparer` → tout vert. Chaque rouge : corriger le calcul ou
  la lecture et ajouter le cas aux tests ; un écart qui vient d'une erreur connue du classeur (échelonné qui revient
  modulo 12) est noté en ruling et expliqué dans la page de comparaison.
- [ ] **Step 6: Commit** `git commit -m "Comparaison avec le classeur : chiffres du lot 2"`.

---

### Task 12: Graphiques et page Tableau de bord

**Files:**
- Create: `pecule/static/js/graphiques.js`, `pecule/static/js/pages/tableau-de-bord.js`
- Modify: `pecule/static/css/app.css`, `pecule/static/js/icones.js` (si une icône manque)
- Test: `tests/e2e/test_pages_lot2.py`

**Interfaces:**
- Produces: `graphiques.js` : `palette()` (couleurs lues dans le CSS, clair et sombre), `monter(el, option) -> chart`
  (redimensionnement, détruit au changement de page), `axeEuros()`, `bulleEuros()` ; adapté de
  `foulee:foulee/static/js/charts.js`, sans le zoom.
- Page : tuiles d'indicateurs (épargne estimée : « avec la page Épargne, lot 4 ») ; tableau des douze mois avec la
  ligne de total ; trois graphiques (revenus et dépenses en barres avec le solde du compte en ligne ; excédent ou
  déficit ; dépenses contre le socle de charges fixes mensualisé) ; carte **Rapprochement** (compte, solde de
  départ, solde du relevé, écart vert si nul sinon rouge, lien « N lignes non pointées » vers
  `#/journal?compte=…&pointee=false&annee=toutes`) ; carte **Projection du mois** (courbe jour par jour avec la
  frontière réel / projeté, la ligne de découvert et le point bas ; totaux ; liste « À venir » ; charges sans jour
  signalées) ; encarts repliés « Comment lire ».

- [ ] **Step 1: Test e2e** `test_tableau_de_bord_s_affiche` (application de démo : tuiles, 12 lignes, 3 graphiques et
  la projection dessinés, rapprochement enregistré puis relu, aucune erreur JS, pas de débordement à 375 px).
- [ ] **Step 2:** `uv run --quiet pytest -q tests/e2e/test_pages_lot2.py -k tableau` → FAIL.
- [ ] **Step 3: Écrire.** **Step 4:** → PASS ; captures claire et sombre regardées.
- [ ] **Step 5: Commit** `git commit -m "Page Tableau de bord"`.

---

### Task 13: Page Prévision

**Files:**
- Create: `pecule/static/js/pages/prevision.js`
- Modify: `pecule/static/css/app.css`, `tests/e2e/test_pages_lot2.py`

**Interfaces:**
- Consumes: `GET/PUT /api/prevision…` (tâche 8), `graphiques.js`.
- Page : tuiles de synthèse ; tableau postes × douze mois dans `.cp-defile` (statut, mode choisi en liste, mode
  appliqué, contrôle) ; en simulation une case se saisit par-dessus (marquée, « effacer » la rend au réglage) ;
  colonnes Total, Réglage (modifiable, sauf charges) et Moyenne des mois réels ; changer le mode d'un mois qui a des
  saisies demande confirmation (« Les N saisies de ce mois seront effacées. ») ; graphique solde cumulé et marge avec
  la ligne de découvert ; encarts « Comment lire ».

- [ ] **Step 1: Test e2e** `test_prevision_saisie_et_mode` (passer décembre en Simulation, saisir un montant, le voir
  dans le total ; repasser en Réel avec confirmation → saisie effacée ; pas de débordement à 375 px).
- [ ] **Step 2:** → FAIL. **Step 3: Écrire.** **Step 4:** → PASS ; captures regardées.
- [ ] **Step 5: Commit** `git commit -m "Page Prévision"`.

---

### Task 14: Pages Charges et Revenus

**Files:**
- Create: `pecule/static/js/pages/recurrent-table.js`, `pecule/static/js/pages/charges.js`,
  `pecule/static/js/pages/revenus.js`
- Modify: `pecule/static/css/app.css`, `tests/e2e/test_pages_lot2.py`

**Interfaces:**
- Consumes: routes `/api/charges…`, `/api/revenus…` (tâches 2 à 4).
- `recurrent-table.js` : `afficherTable(boite, {quoi, colonnes, …})` — tableau triable (clic sur l'en-tête) et
  filtrable (texte, catégorie), une ligne cliquée se déplie en formulaire (catégorie et sous-catégorie en cascade,
  périodicité en liste du référentiel, cases Projection / Prévision), « Ajouter », supprimer avec confirmation ;
  étiquette « jour manquant » sur une charge sans jour.
- Charges : alertes de doublon sur la ligne (verdict, avec quelle charge, bouton « C'est voulu »), « Réafficher les
  alertes écartées » ; bouton **Récurrences détectées** : un panneau avec le plan (à mettre à jour — avant → après,
  à créer, déjà à jour, laissées de côté et pourquoi), cases cochées par défaut sauf « laissées », « Appliquer » ;
  synthèse : total annuel et mensualisé, anneau de répartition par catégorie, les douze charges les plus lourdes.
- Revenus : même table (sans les colonnes propres aux charges), total annuel.

- [ ] **Step 1: Tests e2e** `test_charges_edition_doublon_et_recurrences` (modifier un montant, écarter une alerte,
  appliquer le plan des récurrences, anneau dessiné), `test_revenus_ajout`.
- [ ] **Step 2:** → FAIL. **Step 3: Écrire.** **Step 4:** → PASS ; captures regardées.
- [ ] **Step 5: Commit** `git commit -m "Pages Charges et Revenus"`.

---

### Task 15: Page Échelonnés

**Files:**
- Create: `pecule/static/js/pages/echelonnes.js`
- Modify: `pecule/static/css/app.css`, `tests/e2e/test_pages_lot2.py`

**Interfaces:**
- Consumes: `/api/echelonnes…` (tâche 5).
- Page : « Ajouter un paiement » (marchand, montant total, nombre d'échéances 2 à 24, 1re échéance, catégorie,
  sous-catégorie, payé via = liste des comptes) avec l'aperçu en direct (montant par échéance, dernière échéance) et
  le premier contrôle qui échoue affiché sous le formulaire ; les plans en cours puis terminés (barre d'avancement,
  payées / n, reste, prochaine échéance, statut) ; totaux ; modifier, supprimer avec confirmation.

- [ ] **Step 1: Test e2e** `test_echelonnes_ajout_et_apercu` (aperçu 33,33 € pour 100 € en 3 fois, ajout, plan listé,
  il apparaît dans la projection du tableau de bord quand son échéance tombe ce mois-ci).
- [ ] **Step 2:** → FAIL. **Step 3: Écrire.** **Step 4:** → PASS ; captures regardées.
- [ ] **Step 5: Commit** `git commit -m "Page Échelonnés"`.

---

### Task 16: Menu, recherche, Aide, parcours complet et version 0.2.0

**Files:**
- Modify: `pecule/web/navigation.py` (`LOT_LIVRE = 2`), `pecule/static/js/app.js` (recherche Ctrl+K : les charges et
  les revenus par libellé → `#/charges?texte=…`), `pecule/static/js/pages/aide.js` (cartes Tableau de bord,
  Prévision, Charges, Revenus, Échelonnés ; « à venir » se met à jour seul), `tests/e2e/test_parcours.py`,
  `pecule/__init__.py` et `pyproject.toml` (`0.2.0`), `CHANGELOG.md`, `README.md`, `uv.lock`
- Test: `tests/web/test_coquille.py`, `tests/e2e/test_parcours.py`

**Interfaces:**
- Consumes: toutes les pages du lot.

- [ ] **Step 1: Tests** : `test_menu_lot2_pret` (les cinq pages du lot 2 `pret`, celles des lots 3 à 5 non),
  `test_recherche_trouve_une_charge` (e2e), parcours complet étendu aux cinq pages (aucune erreur JS, pas de
  débordement à 375 px, captures).
- [ ] **Step 2:** → FAIL. **Step 3: Écrire.** **Step 4:** `uv run --quiet pytest -q` → tout vert.
- [ ] **Step 5: Démo regardée** : `uv run python -m pecule --demo --serve --port 8772`, chaque page en clair et en
  sombre, à 375 px et en grand ; puis arrêter et `rm -rf /tmp/pecule-demo-*`.
- [ ] **Step 6: Commit** `git commit -m "Lot 2 : menu, recherche, Aide, version 0.2.0"`, `git push -u origin main`,
  lancer le workflow Windows (`gh api -X POST repos/willyl02/pecule/actions/workflows/windows.yml/dispatches -f ref=main`)
  et vérifier la publication 0.2.0 (installateur et `SHA256SUMS.txt`).
