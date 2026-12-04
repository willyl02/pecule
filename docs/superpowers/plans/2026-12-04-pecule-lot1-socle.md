# Pécule — lot 1 (le socle) : plan de construction

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** livrer une première version installable de Pécule : installation Windows, icône, mises à jour, menu,
personnes et Tailscale, sauvegardes et restauration, référentiels, Journal, Importer, reprise du classeur et
comparaison pour ces données, Aide de base, dépôt protégé contre toute fuite de données.

**Architecture:** une application Python (FastAPI + SQLite) qui n'écoute que `127.0.0.1:8771`, sert une interface
en JavaScript sans framework (style et navigation de Foulée) et expose une API JSON. Chaque domaine (référentiels,
classement, journal, import, sauvegardes, reprise) est un module Python testé seul, avec son routeur d'API et sa page.
Les briques Windows (icône, démarrage, téléphone, mises à jour, installateur) sont adaptées de Foulée.

**Tech Stack:** Python 3.12, uv, FastAPI, uvicorn, SQLite (module `sqlite3`), openpyxl, pystray + Pillow (Windows),
segno (QR code), requests (mises à jour), ECharts (embarqué), pytest, httpx, Playwright ; Inno Setup 6.3 ;
GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-04-pecule-design.md`

**Source des briques reprises :** dépôt public `willyl02/foulee`, commit `124ce49` (on y renvoie par
`foulee:<chemin>`). On adapte, on ne copie pas aveuglément : nom, port, dossier de données, textes.

## Global Constraints

- Python `>=3.12` ; dépendances gérées par `uv` avec `uv.lock` versionné.
- Le serveur n'écoute **que sur `127.0.0.1`**, port **8771**.
- Base SQLite dans `%LOCALAPPDATA%\Pecule\pecule.db` (hors Windows, pour le développement :
  `~/.local/share/pecule/pecule.db`). Variable `PECULE_DATA` pour forcer un autre dossier (tests, démo).
- **Montants en centimes entiers** (`int`) partout dans le code et la base ; affichage `1 234,56 €`
  (espace insécable U+00A0 pour les milliers et avant `€`). Dates en ISO `AAAA-MM-JJ`.
- Montant d'une opération **toujours positif** ; le sens est donné par le type `Revenu` ou `Dépense`.
- Interface **en français**, tutoiement comme Foulée. Aucune ressource chargée depuis internet à l'usage.
- **Aucune donnée personnelle dans le dépôt** : ni fichier `.xlsm .xlsx .xls .csv .db .sqlite`, ni nom, numéro de
  compte ou de contrat, adresse, fournisseur ou montant réel, dans le code, les tests, les docs ou l'historique.
  Les jeux d'essai sont **générés par le code** (`pecule/demo/`).
- Catégorie par défaut d'une ligne non classée : `À classer` / `À classer`.
- Sauvegardes : dossier par défaut `Documents\Pécule\Sauvegardes`, **20** copies conservées par défaut.
- Installation pour l'utilisateur courant, sans droits d'administrateur, dans `%LOCALAPPDATA%\Programs\Pecule`.
- Le dépôt GitHub `willyl02/pecule` est créé **privé** ; il ne passe public qu'à la tâche 16, après vérification.

## Review Focus

1. **Un relevé ouvert puis réenregistré par Excel** (dates `2026-01-02 00:00:00`, décimales à la virgule ou au point,
   encodage Windows-1252) : il doit être lu, ou refusé avec le numéro de la ligne fautive — jamais importé de travers.
   → test `test_csv_reenregistre_par_excel` (tâche 8).
2. **Le même fichier déposé deux fois dans le même lot**, ou réimporté le lendemain : aucune ligne en double.
   → test `test_meme_fichier_deux_fois_dans_le_meme_lot` (tâche 10).
3. **Un classeur avec des cellules en erreur (`#VALEUR!`, `#N/A`), des lignes vides au milieu d'un tableau, ou des
   catégories du journal absentes de Paramètres** : la reprise va au bout, garde les valeurs « hors liste » et les
   signale. → test `test_reprise_valeurs_en_erreur_et_hors_liste` (tâche 11).
4. **Le dossier de sauvegarde est introuvable ou en lecture seule** (clé USB retirée, OneDrive) : l'import et la
   reprise refusent de commencer et disent pourquoi. → test `test_import_refuse_sans_sauvegarde` (tâche 10).
5. **Un fichier renommé par le navigateur** (`carte_1234_01012026_31012026 (1).csv`) : reconnu comme l'original.
   → test `test_nom_avec_suffixe_de_telechargement` (tâche 8).

---

## Structure des fichiers

```
pyproject.toml, uv.lock, .gitignore, README.md, CHANGELOG.md, LICENSE
pecule/
  __init__.py              __version__
  __main__.py              appelle cli.main()
  cli.py                   options de lancement
  config.py                dossier de données, port, chemins
  argent.py                centimes <-> texte
  db.py                    connexion, migrations
  migrations/0001_socle.sql
  personnes.py             personnes, identités Tailscale, préférences
  actions.py               journal des actions (qui a fait quoi)
  referentiels.py          catégories, sous-catégories, comptes, périodicités, hypothèses
  classement.py            règles, correspondances, reclasser, rejouer
  journal.py               opérations
  sauvegardes.py           sauvegarder, purger, décrire, restaurer
  imports/
    lecture.py             texte, séparateur, découpage, dates
    releves.py             reconnaître un fichier, lignes de relevé
    couverture.py          statut de couverture
    dedoublonnage.py       référence + dénombrement
    cartes.py              neutraliser les règlements de carte
    paypal.py              nature, import, rapprochement
    pipeline.py            aperçu puis exécution
  reprise/
    classeur.py            lire le .xlsm
    appliquer.py           remplacer tout
    comparaison.py         blocs Excel / Pécule
  demo/
    foyer.py               foyer fictif déterministe
    releves.py             faux relevés CSV
    classeur.py            faux classeur
  web/
    app.py                 create_app()
    securite.py            identité par requête
    navigation.py          le menu (données)
    api_*.py               un routeur par domaine
  static/                  index.html, css/app.css, js/*.js, vendor/, fonts/, icons/
  desktop.py, telephone.py, updates.py
packaging/build.ps1, packaging/pecule.iss, packaging/smoke-test.ps1
scripts/verifier_donnees.py, scripts/hooks/pre-push
.github/workflows/tests.yml, .github/workflows/windows.yml
docs/reference/*.md
tests/...
```

---

### Task 1: Dépôt, garde-fous et dépôt GitHub privé

**Files:**
- Create: `pyproject.toml`, `.gitignore`, `README.md`, `CHANGELOG.md`, `LICENSE` (MIT, comme Foulée),
  `pecule/__init__.py`, `pecule/__main__.py`, `scripts/verifier_donnees.py`, `scripts/hooks/pre-push`,
  `.github/workflows/tests.yml`
- Test: `tests/test_depot.py`

**Interfaces:**
- Produces: `scripts/verifier_donnees.py` :
  `fichiers_interdits(chemins: Iterable[str]) -> list[str]`,
  `mots_interdits(chemins: Iterable[Path], mots: list[str]) -> list[tuple[str, int, str]]` (fichier, ligne, mot),
  `main(argv: list[str] | None = None) -> int` (0 = propre ; par défaut vérifie `git ls-files`, avec
  `--liste FICHIER` ou `--liste -` vérifie les chemins lus dans ce fichier ou l'entrée standard). Extensions interdites :
  `{".xlsm", ".xlsx", ".xls", ".csv", ".db", ".sqlite", ".sqlite3"}`. Mots lus dans `.pecule-interdits.txt`
  (un par ligne, ignoré par git), comparaison insensible à la casse et aux accents.
- Produces: `pecule.__version__ = "0.1.0"`.

- [ ] **Step 1: Initialiser le dépôt local** dans `/home/user/pecule` (le document de conception et ce plan y sont
  déjà) : `git init -b main`, `pyproject.toml` (nom `pecule`, `requires-python = ">=3.12"`, script
  `pecule = "pecule.cli:main"`, build hatchling, dépendances : fastapi, uvicorn, openpyxl, segno, requests, pillow,
  `pystray ; sys_platform == 'win32'` ; groupe dev : pytest, httpx, playwright), puis `uv lock`.
  `.gitignore` : les extensions interdites, `.venv/`, `build/`, `__pycache__/`, `.pecule-interdits.txt`.

- [ ] **Step 2: Écrire les tests qui échouent**

```python
def test_aucun_fichier_de_donnees_dans_le_depot():
    suivis = subprocess.run(["git", "ls-files"], capture_output=True, text=True, check=True).stdout.split()
    assert fichiers_interdits(suivis) == []

def test_detecte_un_releve_et_un_classeur():
    assert fichiers_interdits(["a/b.csv", "x.XLSM", "ok.py"]) == ["a/b.csv", "x.XLSM"]

def test_mots_interdits_insensibles_casse_et_accents(tmp_path):
    f = tmp_path / "n.md"; f.write_text("ligne\nchez Élodie\n", encoding="utf-8")
    assert mots_interdits([f], ["elodie"]) == [(str(f), 2, "elodie")]
```

- [ ] **Step 3: Lancer** `uv run pytest tests/test_depot.py -q` → échoue (module absent).
- [ ] **Step 4: Écrire `scripts/verifier_donnees.py`** ; `main` vérifie `git ls-files` et, si
  `.pecule-interdits.txt` existe, tous les fichiers suivis. `scripts/hooks/pre-push` lance
  `uv run python scripts/verifier_donnees.py` et bloque l'envoi s'il rend 1. Activer :
  `git config core.hooksPath scripts/hooks`.
- [ ] **Step 5: Lancer** `uv run pytest -q` → PASS.
- [ ] **Step 6: Écrire `.pecule-interdits.txt`** (local, jamais suivi) avec les noms, prénoms, adresse, numéros de
  compte, de carte, de compteur et de contrat, et les fournisseurs relevés dans le classeur. Lancer
  `uv run python scripts/verifier_donnees.py` → `0`.
- [ ] **Step 7: CI** `.github/workflows/tests.yml` : sur `push` (main) et `pull_request`, jobs `ubuntu-latest` et
  `windows-latest` : `uv sync --frozen`, `uv run python scripts/verifier_donnees.py`,
  `uv run pytest -q -p no:cacheprovider`.
- [ ] **Step 8: Commit**

```bash
git add -A
git commit -m "Dépôt Pécule : squelette, garde-fous contre les données, CI"
```

- [ ] **Step 9: Créer le dépôt GitHub privé et pousser** :
  `gh repo create willyl02/pecule --private --source . --push`. Si `gh` est refusé, demander à l'utilisateur de
  créer un dépôt **privé et vide** `pecule`, l'attacher à la session (`add_repo`, accès `push`), puis
  `git remote add origin https://github.com/willyl02/pecule.git` et `git push -u origin main`.
  Vérifier : le dépôt est privé (`gh repo view willyl02/pecule --json visibility` → `PRIVATE`) et la CI est verte.

---

### Task 2: La référence, sans aucune donnée (étape 0)

Le classeur n'est pas dans le dépôt. Cette tâche se fait dans une session où il est disponible
(`$CLASSEUR` = son chemin, **hors du dépôt**). Elle traduit en règles chaque calcul et chaque format, pour
**tous les lots**, afin que les sessions suivantes n'aient plus besoin du classeur.

**Files:**
- Create: `docs/reference/README.md` (sommaire, conventions), `formats.md`, `classement.md`, `import.md`,
  `reprise.md`, `tableau-de-bord.md`, `prevision.md`, `echeancier.md`, `recurrent.md` (charges, revenus,
  échelonnés, doublons, récurrences), `analyse.md` (analyse, tendances, explorateur, graphiques), `budget-flux.md`,
  `cartes-paypal.md`, `surveillance.md`, `epargne.md`, `compteurs.md` (eau, électricité), `fiscalite.md`
  (taxe foncière, fiscalité locale, impôt sur le revenu)

- [ ] **Step 1: Extraire** formules et libellés de chaque feuille (outil local hors dépôt : `openpyxl`, et
  `oletools` pour le VBA), dans le dossier de travail de la session.
- [ ] **Step 2: Rédiger chaque fichier** selon ce gabarit, pour chaque bloc de chaque feuille :
  *ce que montre le bloc* · *entrées* (feuille, colonnes, avec leur sens) · *règle de calcul* en français et en
  pseudo-formule (SUMIFS → « somme des montants où … ») · *cas limites* relevés dans les formules et dans
  *Lisez-moi* · *cellules du classeur* qui portent le résultat (pour la comparaison). Les exemples chiffrés sont
  **inventés**. `reprise.md` donne, pour chaque entité de la spec §7, la feuille, le tableau ou la plage, et la
  colonne de chaque champ. `formats.md` décrit les trois exports (colonnes, séparateur, encodage, motif du nom de
  fichier) avec des lignes d'exemple inventées.
- [ ] **Step 3: Vérifier** : `uv run python scripts/verifier_donnees.py` → `0` (avec `.pecule-interdits.txt`), et
  relecture : aucun montant réel, aucun libellé bancaire réel, aucun nom.
- [ ] **Step 4: Commit** `git commit -m "Référence des formats et des calculs du classeur, sans données"`.

---

### Task 3: Base de données et montants

**Files:**
- Create: `pecule/config.py`, `pecule/argent.py`, `pecule/db.py`, `pecule/migrations/0001_socle.sql`,
  `tests/conftest.py` (fixture `conn` : base migrée dans un dossier temporaire, `PECULE_DATA` pointé dessus)
- Test: `tests/test_argent.py`, `tests/test_db.py`

**Interfaces:**
- Produces: `config.dossier_donnees() -> Path` (crée le dossier ; respecte `PECULE_DATA`),
  `config.chemin_base() -> Path`, `config.PORT = 8771`.
- Produces: `argent.en_centimes(valeur: str | int | float | Decimal | None) -> int | None` (None si vide),
  `argent.en_euros(centimes: int, *, signe: bool = False) -> str`.
- Produces: `db.connecter(chemin: Path) -> sqlite3.Connection` (WAL, `foreign_keys=ON`, `row_factory=sqlite3.Row`),
  `db.migrer(conn) -> int` (version atteinte, via `PRAGMA user_version`), `db.transaction(conn)` (gestionnaire de
  contexte BEGIN IMMEDIATE / COMMIT / ROLLBACK).

- [ ] **Step 1: Tests de `argent`**

```python
@pytest.mark.parametrize("texte, attendu", [
    ("1 234,56", 123456), ("-12.5", -1250), ("1.234,56", 123456), ("1,234.56", 123456),
    ("12 €", 1200), ("\xa03,10", 310), ('"-0,99"', -99), (12.345, 1235), (0.1 + 0.2, 30), ("", None)])
def test_en_centimes(texte, attendu): assert en_centimes(texte) == attendu

def test_en_euros(): assert en_euros(123456) == "1\xa0234,56\xa0€" and en_euros(-5) == "-0,05\xa0€"
```

- [ ] **Step 2: Lancer** → FAIL. **Step 3: Écrire `argent.py`** : même nettoyage que `ToNombre` du classeur
  (espaces, insécables, `€`, guillemets ; le dernier de `,`/`.` est le séparateur décimal), conversion par
  `Decimal`, arrondi `ROUND_HALF_UP`. **Step 4:** → PASS.
- [ ] **Step 5: Écrire `0001_socle.sql`**. Décision : catégories, sous-catégories et comptes sont stockés **par leur
  nom** dans les opérations, les règles et les correspondances (comme le classeur), pour garder les valeurs
  « hors liste » ; un renommage se propage par mise à jour.

| Table | Colonnes |
|---|---|
| `personnes` | `id`, `nom` UNIQUE, `ce_pc` 0/1 |
| `identites` | `login` PK (minuscules), `personne_id` |
| `preferences` | `personne_id`, `cle`, `valeur` — PK (`personne_id`, `cle`) |
| `meta` | `cle` PK, `valeur` |
| `comptes` | `id`, `nom` UNIQUE, `nature` ∈ courant/carte/epargne/autre, `numero_compte`, `numero_carte` (4 chiffres), `decouvert` (centimes), `ordre` |
| `categories` | `id`, `nom` UNIQUE, `type` ∈ Revenu/Dépense, `nature` ∈ NULL/Besoin/Envie/Épargne, `budget_variable` 0/1, `ordre` |
| `sous_categories` | `id`, `categorie_id`, `nom`, `ordre` — UNIQUE (`categorie_id`, `nom`) |
| `periodicites` | `id`, `nom` UNIQUE, `occurrences`, `premier_mois` 1-12, `mois_consecutifs` 0/1, `ordre` |
| `hypotheses` | `cle` PK, `libelle`, `valeur` REAL, `commentaire` |
| `regles` | `id`, `mot_cle` UNIQUE (majuscules), `categorie`, `sous_categorie`, `ordre` |
| `correspondances` | `id`, `cat_banque`, `sc_banque` ('' = toutes), `categorie`, `sous_categorie` — UNIQUE (`cat_banque`, `sc_banque`) |
| `imports` | `id`, `date_import`, `source`, `debut`, `fin`, `lignes`, `montant`, `fichier`, `remarque`, `personne_id` |
| `operations` | `id`, `date`, `type`, `categorie`, `sous_categorie`, `libelle`, `montant` ≥ 0, `compte`, `pointee`, `recurrente`, `commentaire`, `budget` (défaut 1), `date_reglement`, `reference`, `import_id`, `classee_main`, `cree_par`, `cree_le`, `modifie_par`, `modifie_le` — index sur `date`, `compte`, (`categorie`, `sous_categorie`) |
| `paypal` | `id`, `date`, `heure`, `marchand`, `nature`, `type_paypal`, `etat`, `montant` (signé), `numero`, `categorie`, `sous_categorie`, `correspondance_date`, `ecart_jours`, `import_id` — UNIQUE (`numero`, `type_paypal`, `etat`, `heure`) |
| `actions` | `id`, `quand`, `personne_id`, `quoi`, `detail` |

- [ ] **Step 6: Tests de `db`** : `test_migrer_cree_les_tables` (les 15 tables existent, `user_version == 1`),
  `test_migrer_est_idempotent`, `test_montant_negatif_refuse` (CHECK lève `sqlite3.IntegrityError`),
  `test_transaction_annule_en_cas_d_erreur`. → FAIL, puis écrire `db.py`, → PASS.
- [ ] **Step 7: Commit** `git commit -m "Base SQLite, migrations et montants en centimes"`.

---

### Task 4: Coquille web, identité et personnes

**Files:**
- Create: `pecule/personnes.py`, `pecule/actions.py`, `pecule/web/app.py`, `pecule/web/securite.py`,
  `pecule/web/navigation.py`, `pecule/web/api_personnes.py`, `pecule/static/index.html`,
  `pecule/static/css/app.css`, `pecule/static/js/app.js`, `pecule/static/js/api.js`,
  `pecule/static/js/pages/a-venir.js`, `pecule/static/js/pages/reglages.js`, `pecule/static/js/pages/aide.js`,
  `pecule/static/vendor/echarts.min.js` (+ licence), `pecule/static/fonts/` (Barlow, licence OFL)
- Test: `tests/test_personnes.py`, `tests/web/test_coquille.py`

**Interfaces:**
- Produces: `personnes.Personne(id: int, nom: str)` (dataclass),
  `personnes.identifier(conn, *, hote: str, login_tailscale: str | None) -> Personne | None | Literal["installation"]` :
  login présent → personne associée (insensible à la casse) ou `None` ; pas de login et hôte local (`127.0.0.1`,
  `::1`) → la personne `ce_pc`, ou `"installation"` s'il n'existe encore aucune personne ; sinon `None`.
  `personnes.enregistrer(conn, *, id: int | None, nom: str, logins: list[str], ce_pc: bool) -> int`,
  `personnes.lister(conn) -> list[dict]`, `personnes.preference(conn, personne_id, cle, defaut=None) -> str | None`,
  `personnes.definir_preference(conn, personne_id, cle, valeur) -> None`.
- Produces: `actions.noter(conn, personne_id: int | None, quoi: str, detail: str = "") -> None`,
  `actions.lister(conn, limite: int = 200) -> list[dict]`, `actions.depuis(conn, quand: str) -> list[dict]`.
- Produces: `web.app.create_app(chemin_base: Path | None = None) -> FastAPI`. Chaque requête ouvre sa connexion
  (`request.state.conn`) et porte `request.state.personne`. Dépendances FastAPI :
  `conn(request) -> sqlite3.Connection`, `personne(request) -> Personne` (403 sinon).
- Produces: `web.navigation.MENU : list[dict]` — groupes et pages, chaque page `{id, titre, lot}`.
- Produces côté client : `api.js` → `get(url)`, `post(url, corps)`, `envoyer(url, FormData)`, `toast(texte, genre)` ;
  `app.js` → routeur par ancre `#/<page>`, chaque page est un module `pages/<id>.js` qui exporte
  `afficher(conteneur, parametres)`.

- [ ] **Step 1: Tests de `personnes`** : `test_entete_tailscale_connu_donne_la_personne`,
  `test_login_insensible_a_la_casse`, `test_entete_tailscale_inconnu_refuse`,
  `test_acces_local_sans_entete_donne_ce_pc`, `test_acces_distant_sans_entete_refuse`,
  `test_premier_lancement_mode_installation`. → FAIL, écrire, → PASS.
- [ ] **Step 2: Test du menu**

```python
def test_menu_conforme_a_la_spec():
    assert [(g["groupe"], [p["titre"] for p in g["pages"]]) for g in MENU] == [
        ("Aujourd'hui", ["Tableau de bord", "Prévision"]),
        ("Opérations", ["Journal", "Importer", "Cartes & PayPal"]),
        ("Récurrent", ["Charges", "Revenus", "Échelonnés"]),
        ("Comprendre", ["Analyse", "Tendances", "Explorateur", "Budget", "Graphiques"]),
        ("Maison", ["Eau", "Électricité", "Fiscalité"]),
        ("", ["Épargne", "Surveillance"]),
        ("", ["Réglages", "Aide"])]
```

- [ ] **Step 3: Tests web** (`httpx` + `TestClient`) : `test_page_servie` (`/` → 200, contient `Pécule`),
  `test_api_refuse_identite_inconnue` (en-tête `Tailscale-User-Login: inconnu@x` → 403 et page d'explication
  pour `/`), `test_api_moi` (`/api/moi` → nom de la personne), `test_api_navigation` (`/api/navigation` → `MENU`
  avec `pret: lot == 1`), `test_installation_cree_les_personnes` (sans personne, `POST /api/personnes` en local
  → 200 ; à distance → 403), `test_hote_refuse` (en-tête `Host` autre que `127.0.0.1:8771`, `localhost:8771`
  ou le nom Tailscale enregistré → 400).
- [ ] **Step 4: Lancer** → FAIL. **Step 5: Écrire le serveur** : `securite.py` lit `Tailscale-User-Login`, appelle
  `identifier`, refuse 403 ; `app.py` monte `/static`, sert `index.html` pour `/`, les routeurs sous `/api`.
- [ ] **Step 6: Écrire l'interface** d'après `foulee:foulee/static/index.html`, `css/app.css` (jetons de couleur,
  bandeau `.rail`, `.topbar`, tuiles, thèmes clair et sombre, menu repliable sur téléphone) et
  `js/app.js`/`api.js`. Identité de Pécule : logo SVG « P » sur pièce, couleur d'accent **or** (`#b8860b` clair,
  `#d4a72c` sombre) à la place du rouge de Foulée. En haut de page : sélecteur d'**année**, badge
  **« Journal à jour au … »** (vide pour l'instant), nom de la personne connectée. Une page d'un lot non livré
  affiche « Cette vue arrive avec le lot N ». <kbd>Ctrl</kbd>+<kbd>K</kbd> cherche dans les pages.
  Réglages → **Personnes** : nom, identifiants Tailscale, « c'est ce PC ». Préférences par personne : thème,
  densité, centimes, page d'ouverture.
- [ ] **Step 7: Lancer** `uv run pytest -q` → PASS ; lancer `uv run python -m pecule --serve --demo` (tâche 13 ;
  d'ici là `uv run uvicorn "pecule.web.app:create_app" --factory --port 8771`) et vérifier à l'œil : menu, thème,
  téléphone (largeur 375 px) — capture Playwright.
- [ ] **Step 8: Commit** `git commit -m "Coquille de Pécule : menu, identité Tailscale, personnes"`.

---

### Task 5: Référentiels

**Files:**
- Create: `pecule/referentiels.py`, `pecule/web/api_referentiels.py`, `pecule/static/js/pages/reglages-referentiels.js`
- Test: `tests/test_referentiels.py`, `tests/web/test_api_referentiels.py`

**Interfaces:**
- Consumes: `db.transaction`, `actions.noter`.
- Produces (toutes notent l'action et l'auteur) :
  `lister_categories(conn) -> list[dict]` (chaque catégorie avec `sous_categories`, triées par `ordre`),
  `enregistrer_categorie(conn, personne_id, *, id: int | None, nom: str, type: str, nature: str | None, budget_variable: bool) -> int`,
  `enregistrer_sous_categorie(conn, personne_id, *, id: int | None, categorie_id: int, nom: str) -> int`,
  `supprimer_categorie(conn, personne_id, id: int) -> None` et `supprimer_sous_categorie(...)` (lèvent
  `EnUsage(n)` si des opérations l'utilisent),
  `lister_comptes(conn) -> list[dict]`, `enregistrer_compte(conn, personne_id, *, id, nom, nature, numero_compte, numero_carte, decouvert: int) -> int`,
  `compte_pour_carte(conn, numero: str) -> str | None`, `compte_courant(conn, numero_compte: str | None = None) -> str | None`
  (celui dont le numéro correspond, sinon l'unique compte `courant`, sinon `None`),
  `lister_periodicites`, `enregistrer_periodicite(conn, personne_id, *, id, nom, occurrences: int, premier_mois: int, mois_consecutifs: bool) -> int`,
  `lister_hypotheses`, `enregistrer_hypothese(conn, personne_id, *, cle, libelle, valeur: float, commentaire: str) -> None`.
- API : `GET/POST/DELETE /api/categories`, `/api/sous-categories`, `/api/comptes`, `/api/periodicites`,
  `/api/hypotheses` ; `EnUsage` → 409 avec le message « utilisée par N opérations ».

- [ ] **Step 1: Tests** : `test_categorie_creee_et_listee_avec_ses_sous_categories`,
  `test_nom_de_categorie_unique` (ValueError lisible), `test_suppression_refusee_si_utilisee`,
  `test_compte_pour_carte` (`numero_carte="1234"` → son nom), `test_compte_courant_unique_par_defaut`,
  `test_periodicite_mois_consecutifs`, `test_auteur_note_dans_les_actions`, et côté API
  `test_api_referentiels_aller_retour`, `test_api_409_si_en_usage`.
- [ ] **Step 2:** → FAIL. **Step 3: Écrire** `referentiels.py` et le routeur. **Step 4:** → PASS.
- [ ] **Step 5: Page** Réglages → sections Catégories (sous-catégories dépliables, type, nature 50/30/20, budget
  variable), Comptes, Périodicités, Hypothèses ; édition sur place, confirmation avant suppression.
- [ ] **Step 6: Commit** `git commit -m "Référentiels : catégories, comptes, périodicités, hypothèses"`.

---

### Task 6: Classement

**Files:**
- Create: `pecule/classement.py`, `pecule/web/api_classement.py`, `pecule/static/js/pages/reglages-classement.js`
- Test: `tests/test_classement.py`, `tests/web/test_api_classement.py`

**Interfaces:**
- Produces: `A_CLASSER = ("À classer", "À classer")`.
  `class Classeur(regles: list[tuple[str, str, str]], correspondances: list[tuple[str, str, str, str]])` avec
  `classer(libelle: str, cat_banque: str = "", sc_banque: str = "") -> tuple[str, str]` et
  `par_regle(libelle: str) -> tuple[str, str] | None`.
  Ordre : (1) règles triées par **longueur de mot-clé décroissante**, puis `ordre` ; une règle gagne si son mot-clé
  (majuscules, espaces de bord retirés) est contenu dans `libelle.upper()` ; (2) correspondance exacte
  (`cat_banque`, `sc_banque`) en majuscules ; (3) correspondance (`cat_banque`, `''`) ; (4) `A_CLASSER`.
- Produces: `charger_classeur(conn) -> Classeur`,
  `lister_regles(conn)`, `enregistrer_regle(conn, personne_id, *, id, mot_cle, categorie, sous_categorie) -> int`,
  `supprimer_regle(...)`, idem `correspondances`,
  `apercu_reclassement(conn, *, mode: Literal["libelle", "categorie", "sous_categorie"], texte: str, categorie: str | None = None) -> dict` (`lignes`, `montant`),
  `reclasser(conn, personne_id, *, mode, texte, categorie=None, nouvelle_categorie=None, nouvelle_sous_categorie=None, nouveau_nom=None, creer_regle: bool = False) -> dict`.
  Mode `libelle` : les opérations dont le libellé contient `texte` prennent la nouvelle catégorie et
  sous-catégorie et passent `classee_main = 1` ; `creer_regle` ajoute la règle. Modes `categorie` /
  `sous_categorie` : renommage dans le référentiel **et** dans chaque table de `TABLES_NOMMEES` (constante, liste
  des couples table/colonnes qui portent un nom de catégorie ; les lots suivants y ajoutent leurs tables).
  `rejouer_regles(conn, personne_id, *, portee: Literal["a_classer", "toutes_sauf_main"]) -> int` : n'applique
  que les **règles** (la catégorie de la banque n'est pas conservée) ; `a_classer` = lignes `À classer` ou
  `Divers` / `Non catégorisé` (à confirmer dans `docs/reference/classement.md`) ; ne touche jamais une ligne
  `classee_main = 1` ; rend le nombre de lignes changées.

- [ ] **Step 1: Tests**

```python
def test_regle_la_plus_longue_gagne():
    c = Classeur([("FREE", "Télécom", "Internet"), ("FREE MOBILE", "Télécom", "Mobile")], [])
    assert c.classer("PRLV FREE MOBILE 12") == ("Télécom", "Mobile")

def test_correspondance_exacte_puis_categorie_seule():
    c = Classeur([], [("LOISIRS", "CINEMA", "Loisirs", "Cinéma"), ("LOISIRS", "", "Loisirs", "Autres")])
    assert c.classer("X", "Loisirs", "Cinema") == ("Loisirs", "Cinéma")
    assert c.classer("X", "loisirs", "Musée") == ("Loisirs", "Autres")

def test_a_classer_par_defaut(): assert Classeur([], []).classer("RIEN") == A_CLASSER
```

  et `test_rejouer_ne_touche_pas_les_lignes_classees_a_la_main`, `test_rejouer_a_classer_seulement`,
  `test_reclasser_libelle_marque_classee_main_et_cree_la_regle`, `test_renommer_categorie_partout` (référentiel,
  opérations, règles, correspondances), `test_apercu_compte_lignes_et_montant`, et côté API
  `test_api_reclasser_apercu_puis_appliquer`.
- [ ] **Step 2:** → FAIL. **Step 3: Écrire** `classement.py` et le routeur. **Step 4:** → PASS.
- [ ] **Step 5: Page** Réglages → Classement : règles (triées automatiquement, recherche), correspondances
  bancaires, **Reclasser en masse** (aperçu « N lignes, X € » avant d'agir), **Rejouer les règles** (deux portées).
- [ ] **Step 6: Commit** `git commit -m "Classement : règles, correspondances, reclasser, rejouer"`.

---

### Task 7: Journal

**Files:**
- Create: `pecule/journal.py`, `pecule/web/api_journal.py`, `pecule/static/js/pages/journal.js`
- Test: `tests/test_journal.py`, `tests/web/test_api_journal.py`

**Interfaces:**
- Produces: `Filtre` (dataclass, tous les champs optionnels) : `annee: int`, `mois: int`, `texte: str`,
  `type: str`, `categorie: str`, `sous_categorie: str`, `compte: str`, `pointee: bool`, `budget: bool`,
  `a_classer: bool`.
  `lister(conn, filtre: Filtre, *, page: int = 1, par_page: int = 50, tri: str = "date_desc") -> dict`
  (`lignes`, `total`, `revenus`, `depenses` — sommes de la sélection),
  `modifier(conn, personne_id, op_id: int, champs: dict) -> dict` (champs permis : `categorie`,
  `sous_categorie`, `commentaire`, `budget`, `recurrente` ; et en plus, pour une opération saisie à la main
  (`import_id IS NULL`) : `date`, `type`, `libelle`, `montant`, `compte`. Un autre champ → `ValueError`. Changer la
  catégorie ou la sous-catégorie met `classee_main = 1`),
  `pointer(conn, personne_id, ids: list[int], pointee: bool) -> int`,
  `ajouter(conn, personne_id, op: dict) -> int`, `supprimer(conn, personne_id, op_id: int) -> None`,
  `derniere_date(conn) -> str | None`, `annees(conn) -> list[int]`.
- API : `GET /api/operations` (paramètres du filtre), `PATCH /api/operations/{id}`, `POST /api/operations`,
  `DELETE /api/operations/{id}`, `POST /api/operations/pointer` (`{ids, pointee}`), `GET /api/journal/etat`
  (`derniere_date`, `annees`) — branché sur le badge et le sélecteur d'année de la coquille.

- [ ] **Step 1: Tests** : `test_recherche_insensible_casse_et_accents` (« cafe » trouve « CAFÉ »),
  `test_filtres_combines`, `test_sommes_de_la_selection`, `test_modifier_classement_marque_classee_main`,
  `test_operation_importee_montant_non_modifiable`, `test_pointer_plusieurs`, `test_auteur_et_date_enregistres`,
  `test_derniere_date`, côté API `test_api_journal_pagination` et `test_api_pointer`.
- [ ] **Step 2:** → FAIL. **Step 3: Écrire** (recherche : comparer des chaînes sans accents ni casse ; fonction
  SQLite `sans_accents` enregistrée par `db.connecter`). **Step 4:** → PASS.
- [ ] **Step 5: Page Journal** : tableau paginé, recherche, filtres, catégorie et sous-catégorie **en cascade**,
  édition sur place, cases à cocher + « Pointer » / « Dépointer », « Ajouter une opération », « Créer une règle »
  (ouvre le formulaire de règle prérempli avec le libellé), auteur et date au survol, montants alignés à droite.
  <kbd>Ctrl</kbd>+<kbd>K</kbd> cherche aussi dans les opérations.
- [ ] **Step 6: Commit** `git commit -m "Journal : liste, recherche, édition, pointage"`.

---

### Task 8: Lecture des relevés

**Files:**
- Create: `pecule/imports/__init__.py`, `pecule/imports/lecture.py`, `pecule/imports/releves.py`,
  `pecule/demo/__init__.py`, `pecule/demo/foyer.py`, `pecule/demo/releves.py`
- Modify: `tests/conftest.py` (fixture `foyer` : écrit les référentiels de `FoyerFictif()` dans `conn` par les
  fonctions de `referentiels` et `classement`, et rend le foyer)
- Test: `tests/imports/test_lecture.py`, `tests/imports/test_releves.py`, `tests/demo/test_foyer.py`

**Interfaces:**
- Produces: `lecture.texte(contenu: bytes) -> str` (UTF-8 avec ou sans BOM, sinon Windows-1252),
  `lecture.separateur(ligne: str) -> str` (`;`, tabulation ou `,`, hors guillemets, `;` par défaut),
  `lecture.decouper(ligne: str, sep: str) -> list[str]` (guillemets), `lecture.date(s: str) -> date | None`
  (`JJ/MM/AAAA`, `JJ/MM/AA`, `AAAA-MM-JJ`, séparateurs `/ - .`, heure éventuelle ignorée).
- Produces: `releves.LigneBanque(numero_ligne, date, libelle, montant: int (signé), reference, cat_banque, sc_banque, date_valeur)`,
  `releves.LignePayPal(numero_ligne, date, heure, nom, type_paypal, etat, montant: int (signé), numero)`,
  `releves.Releve(nom_fichier, genre: Literal["compte", "carte", "paypal"], source: str, numero: str, debut: date, fin: date, lignes: list)`,
  `releves.ReleveInconnu(Exception)`, `releves.LigneIllisible(Exception)` (porte le numéro de ligne),
  `releves.reconnaitre(nom_fichier: str, contenu: bytes) -> Releve`.
  Règles, d'après le classeur (`docs/reference/formats.md`) :
  - nom `<numéro>_<JJMMAAAA>_<JJMMAAAA>.csv` → `compte`, source `Compte <numéro>` ;
    `carte_<NNNN>_<JJMMAAAA>_<JJMMAAAA>.csv` → `carte`, source `Carte <NNNN>` ; période lue dans le nom ;
    un suffixe de navigateur `" (n)"` est ignoré ;
  - sinon, en-tête contenant `Date`, `Heure`, `Fuseau horaire` → `paypal`, source `PayPal`, séparateur `,`, période
    = première et dernière date du contenu ;
  - sinon `ReleveInconnu` dont le message donne les deux motifs de nom attendus ;
  - compte et carte : lignes d'au moins 12 champs dont le 1er est une date ; montant = colonne 9 (débit) si non
    nulle, sinon colonne 10 (crédit) ; montant nul → ligne ignorée ; libellé col. 2, référence col. 4, catégorie et
    sous-catégorie de la banque col. 7 et 8, date de valeur col. 12 ;
  - PayPal : au moins 14 champs ; date col. 1, heure 2, nom 4, type 5, état 6, montant 8, numéro 14.
- Produces: `demo.releves.csv_compte(numero, debut, fin, lignes) -> tuple[str, bytes]` (nom de fichier, contenu
  Windows-1252, `;`), `csv_carte(numero_carte, debut, fin, lignes) -> tuple[str, bytes]`,
  `csv_paypal(lignes) -> tuple[str, bytes]` (`Download.csv`, UTF-8 avec BOM, `,`) — les lignes sont des
  `LigneBanque` / `LignePayPal`. Ce sont les seuls relevés des tests : aucun fichier CSV dans le dépôt.
- Produces: `demo.foyer.FoyerFictif(graine: int = 1)` (déterministe) : un foyer plausible sur 2026, noms et
  montants inventés — attributs `categories`, `comptes` (un compte courant de numéro `00000000001`, deux cartes
  `1111` et `2222`), `periodicites`, `regles`, `correspondances`, `hypotheses`, `operations` (dont des achats carte,
  des lignes `DEBIT DIFFERE 1111`, des lignes `PAYPAL`, quatre cafés identiques le même jour), `imports`, `paypal` ;
  méthodes `releves(debut: date, fin: date) -> list[tuple[str, bytes]]` (compte, cartes, PayPal de la période).
  Test : `test_foyer_deterministe` (deux foyers de même graine sont égaux) et `test_foyer_sans_mot_interdit`.

- [ ] **Step 1: Tests** : `test_reconnait_compte_par_nom`, `test_reconnait_carte`,
  `test_reconnait_paypal_par_entete`, `test_nom_avec_suffixe_de_telechargement`,
  `test_nom_inconnu_donne_les_formats_attendus`, `test_debit_negatif_credit_positif`,
  `test_ligne_montant_nul_ignoree`, `test_accents_windows_1252`, `test_paypal_utf8_bom`, `test_paypal_periode_lue_dans_le_contenu`,
  `test_point_virgule_dans_des_guillemets`, et :

```python
def test_csv_reenregistre_par_excel():
    nom, contenu = csv_compte("00000000001", date(2026, 1, 1), date(2026, 1, 31), [ligne_fictive()])
    contenu = contenu.replace(b"02/01/2026", b"2026-01-02 00:00:00").replace(b"-12,50", b"-12.5")
    assert reconnaitre(nom, contenu).lignes[0].montant == -1250

def test_ligne_illisible_donne_son_numero():
    with pytest.raises(LigneIllisible, match="ligne 3"): reconnaitre(*csv_avec_montant_illisible_ligne_3())
```

- [ ] **Step 2:** → FAIL. **Step 3: Écrire** `lecture.py`, `releves.py`, `demo/releves.py`. **Step 4:** → PASS.
- [ ] **Step 5: Commit** `git commit -m "Lecture des relevés : compte, cartes, PayPal"`.

---

### Task 9: Sauvegardes et restauration

**Files:**
- Create: `pecule/sauvegardes.py`, `pecule/web/api_sauvegardes.py`, `pecule/static/js/pages/reglages-sauvegardes.js`
- Test: `tests/test_sauvegardes.py`, `tests/web/test_api_sauvegardes.py`

**Interfaces:**
- Produces: `SauvegardeImpossible(Exception)` (message lisible : dossier introuvable, en lecture seule, disque
  plein),
  `dossier(conn) -> Path` (`meta.dossier_sauvegardes`, défaut `Path.home() / "Documents" / "Pécule" / "Sauvegardes"`),
  `sauvegarder(conn, motif: str) -> Path` — API de sauvegarde de SQLite vers
  `pecule-AAAAMMJJ-HHMMSS-<motif>.db`, puis purge (garde `meta.sauvegardes_conservees`, défaut 20) ; lève
  `SauvegardeImpossible`,
  `sauvegarde_du_jour(conn) -> Path | None` (une seule par jour, motif `quotidienne`),
  `lister(conn) -> list[dict]`, `decrire(fichier: Path) -> dict` (`date`, `operations`, `derniere_date`,
  `version`) — lève `ValueError` si ce n'est pas une base Pécule,
  `restaurer(conn, personne_id, fichier: Path) -> dict` : sauvegarde l'état actuel (motif `avant-restauration`),
  copie la sauvegarde dans la base ouverte (API de sauvegarde de SQLite, sous un verrou global qui fait attendre
  les autres requêtes), puis `db.migrer`.
- API : `GET /api/sauvegardes`, `POST /api/sauvegardes` (maintenant), `POST /api/sauvegardes/decrire` et
  `POST /api/sauvegardes/restaurer` (fichier envoyé ou nom d'une sauvegarde de la liste), `PATCH /api/sauvegardes/reglages`.

- [ ] **Step 1: Tests** : `test_sauvegarde_cree_un_fichier_lisible`, `test_purge_garde_les_plus_recentes`,
  `test_une_seule_sauvegarde_par_jour`, `test_restaurer_remet_les_donnees_et_sauvegarde_avant`,
  `test_restaurer_refuse_un_fichier_qui_n_est_pas_pecule`,
  `test_dossier_en_lecture_seule_leve_sauvegarde_impossible`, `test_api_restaurer`.
- [ ] **Step 2:** → FAIL. **Step 3: Écrire.** **Step 4:** → PASS.
- [ ] **Step 5: Page** Réglages → Sauvegardes : dossier, nombre conservé, « Sauvegarder maintenant », liste
  (date, motif, taille), **« Restaurer une sauvegarde »** (description avant confirmation).
- [ ] **Step 6: Commit** `git commit -m "Sauvegardes et restauration"`.

---

### Task 10: Import des relevés

**Files:**
- Create: `pecule/imports/couverture.py`, `pecule/imports/dedoublonnage.py`, `pecule/imports/cartes.py`,
  `pecule/imports/paypal.py`, `pecule/imports/pipeline.py`, `pecule/web/api_imports.py`,
  `pecule/static/js/pages/importer.js`
- Test: `tests/imports/test_couverture.py`, `test_dedoublonnage.py`, `test_cartes.py`, `test_paypal.py`,
  `test_pipeline.py`, `tests/web/test_api_imports.py`

**Interfaces:**
- Consumes: `releves.reconnaitre`, `classement.charger_classeur`, `referentiels.compte_pour_carte`,
  `referentiels.compte_courant`, `sauvegardes.sauvegarder`, `actions.noter`.
- Produces: `couverture.fin_precedente(conn, source: str) -> date | None` (plus grande `fin` des imports dont la
  source contient `source`, sans casse), `couverture.statut(fin_precedente: date | None, debut: date) -> tuple[str, int]`
  → `("PREMIER", 0)`, `("CONTIGU", 0)` (début = fin + 1), `("JOINTIF", 0)` (début = fin), `("RECOUVREMENT", n)`
  (n jours repris), `("TROU", n)` (n jours manquants).
- Produces: `dedoublonnage.Deduplicateur(conn, compte: str, debut: date, fin_precedente: date | None)` avec
  `connue(ligne: LigneBanque) -> str | None` (`"reference"`, `"denombrement"` ou `None`) et
  `ajouter(ligne: LigneBanque) -> None`. Référence (majuscules) : vaut sur **tout le journal** du compte.
  Dénombrement : clé (date, libellé en majuscules sans espaces de bord, montant signé), compté sur les opérations
  du compte entre `debut` et `fin_precedente` ; ne s'applique qu'aux lignes datées au plus tard de
  `fin_precedente` ; chaque ligne reconnue décrémente le compteur.
- Produces: `cartes.EcartReglement(date, carte, montant_releve: int, achats: int)`,
  `cartes.neutraliser(conn) -> tuple[int, list[EcartReglement]]` : sur tout le journal, chaque opération dont le
  libellé contient `DEBIT DIFFERE` passe `budget = 0` (compte le nombre de changements), reçoit
  `date_reglement = date` si vide ; la carte = les 4 derniers caractères du libellé ; achats = somme des
  opérations du compte de cette carte dont `date_reglement` est à ±2 jours (Dépense +, Revenu −) ; écart signalé
  au-delà de 2 centimes.
- Produces: `paypal.nature(type_paypal: str) -> str` (`Virement bancaire…` → `Prélèvement bancaire` ; contient
  `utorisation` → `Autorisation` ; contient `Remboursement` → `Remboursement` ; `Paiement…` → `Achat` ;
  `Retrait…` → `Retrait` ; `Dépôt…` → `Dépôt` ; sinon `Autre`),
  `paypal.importer(conn, releve: Releve, import_id: int, classeur: Classeur) -> dict` (`ajoutees`, `deja`,
  `achats`, `prelevements`, `total_achats`) : clé de doublon (numéro en majuscules, type, état, heure) ; marchand
  vide → celui de la ligne de même date et même heure ; Achat et Prélèvement bancaire classés par
  `classeur.par_regle(marchand)`,
  `paypal.rapprocher(conn) -> dict` (`lignes`, `appariees`, `sans`, `classees`) : remet à blanc les
  correspondances ; pour chaque opération dont le libellé commence par `PAYPAL`, cherche la ligne PayPal
  `Prélèvement bancaire` non prise dont le montant est l'opposé exact, datée de 0 à **6** jours avant, la plus
  proche ; inscrit `correspondance_date` et `ecart_jours` ; commentaire de l'opération → `PayPal : <marchand>` s'il
  était vide ou commençait déjà par `PayPal : ` ; catégorie reprise de la ligne PayPal si l'opération était
  `Paiements non ventilés` ou `À classer` et que la ligne PayPal a une catégorie autre que `À classer`.
- Produces: `pipeline.Apercu` (id, fichiers : liste de `ApercuFichier(nom, genre, source, compte, debut, fin, statut, jours, nouvelles, connues, connues_par_reference, a_classer, montant, erreur)`),
  `pipeline.preparer(conn, fichiers: list[tuple[str, bytes]]) -> Apercu` (rien n'est écrit ; l'aperçu est gardé
  30 minutes en mémoire),
  `pipeline.executer(conn, personne_id, apercu_id: str) -> dict` (`sauvegarde`, `fichiers`, `neutralises`,
  `ecarts`, `paypal`) : sauvegarde (motif `avant-import`) **avant tout**, puis, dans une seule transaction,
  fichiers banque dans l'ordre (compte, puis cartes), puis PayPal, chaque fichier dédoublonné contre l'état déjà
  écrit (y compris les fichiers précédents du lot), écriture au journal des imports (remarque « N déjà présentes,
  dont M par référence »), enfin `cartes.neutraliser` et `paypal.rapprocher`. Ligne écrite : type selon le signe,
  montant absolu, classée par `Classeur.classer(libellé, cat_banque, sc_banque)`, `pointee = 0`,
  `recurrente = 0`, `budget = 1` ; carte : `commentaire = "Achat carte NNNN - <cat banque> / <sc banque>"`,
  `date_reglement = date_valeur` ; ligne de compte contenant `DEBIT DIFFERE` : `date_reglement = date`. Compte
  d'une carte inconnue : créé (`Carte NNNN`, nature `carte`). Pas de compte courant déclaré → erreur dans l'aperçu.
- API : `POST /api/imports/apercu` (multipart), `POST /api/imports/{id}/executer`, `GET /api/imports`.
- `pipeline` appelle `sauvegardes.sauvegarder` par le module (pas d'import du nom), pour que le test puisse la
  remplacer.

- [ ] **Step 1: Tests** : `test_couverture_cinq_statuts`, `test_reference_connue_ignoree_sur_tout_le_journal`,
  `test_denombrement_quatre_cafes_plus_un` (4 au journal, 5 dans le fichier → 1 ajouté),
  `test_denombrement_seulement_dans_le_recouvrement`, `test_carte_date_reglement_et_commentaire`,
  `test_neutralisation_debit_differe_et_ecart`, `test_paypal_doublon_par_numero`,
  `test_paypal_marchand_par_horodatage`, `test_rapprochement_paypal_le_plus_proche`,
  `test_rapprochement_ne_classe_que_non_ventiles_ou_a_classer`, `test_trou_signale_dans_l_apercu`,
  `test_import_ecrit_le_journal_des_imports`, `test_apercu_expire`, `test_carte_inconnue_creee`, et :

```python
def test_meme_fichier_deux_fois_dans_le_meme_lot(conn, foyer):
    fichier = csv_compte(...)                     # 10 lignes
    apercu = preparer(conn, [fichier, fichier])
    executer(conn, 1, apercu.id)
    assert compter_operations(conn) == 10
    apercu2 = preparer(conn, [fichier])
    assert apercu2.fichiers[0].nouvelles == 0 and apercu2.fichiers[0].connues == 10

def test_import_refuse_sans_sauvegarde(conn, foyer, monkeypatch):
    monkeypatch.setattr(sauvegardes, "sauvegarder", lever(SauvegardeImpossible("dossier introuvable")))
    with pytest.raises(SauvegardeImpossible): executer(conn, 1, preparer(conn, [csv_compte(...)]).id)
    assert compter_operations(conn) == 0
```

- [ ] **Step 2:** → FAIL. **Step 3: Écrire** les modules et le routeur. **Step 4:** → PASS.
- [ ] **Step 5: Page Importer** : zone de dépôt (plusieurs fichiers), aperçu par fichier (badge de couverture ; un
  **trou** en rouge avec « retélécharge à partir du JJ/MM/AAAA »), « Importer », rapport de fin (où est la
  sauvegarde, règlements neutralisés et écarts, PayPal), puis le **journal des imports** dessous. Le badge
  « Journal à jour au » se met à jour.
- [ ] **Step 6: Commit** `git commit -m "Import des relevés : aperçu, dédoublonnage, cartes, PayPal"`.

---

### Task 11: Reprise du classeur

**Files:**
- Create: `pecule/reprise/__init__.py`, `pecule/reprise/classeur.py`, `pecule/reprise/appliquer.py`,
  `pecule/demo/classeur.py`, `pecule/web/api_reprise.py`,
  `pecule/static/js/pages/reglages-reprise.js`
- Test: `tests/reprise/test_classeur.py`, `tests/reprise/test_appliquer.py`, `tests/web/test_api_reprise.py`

**Interfaces:**
- Consumes: `docs/reference/reprise.md` (feuilles et colonnes) ; `classement.Classeur`, `sauvegardes.sauvegarder`.
- Produces: `classeur.DonneesClasseur` (dataclass : `categories`, `sous_categories`, `comptes`, `periodicites`,
  `regles`, `correspondances`, `hypotheses`, `operations`, `imports`, `paypal`, `anomalies: list[str]`),
  `classeur.lire(chemin: Path) -> DonneesClasseur` : copie le fichier dans un dossier temporaire, l'ouvre avec
  `openpyxl.load_workbook(copie, data_only=True)`, lit les tableaux structurés par leur nom (`tblTransactions`,
  `tblImports`, `tblPayPal`) et la feuille `Paramètres` par colonnes ; une cellule en erreur ou vide au milieu
  est sautée et notée dans `anomalies` ; « Oui »/« Non » → 1/0 ; montants → `argent.en_centimes` ; nature d'un
  compte : nom commençant par `Carte` → `carte` (numéro = les 4 chiffres du nom), contenant `Livret` ou `pargne`
  → `epargne`, sinon `courant` ; numéro du compte courant tiré des sources `Compte <numéro>` du journal des imports.
- Produces: `appliquer.ApercuReprise` (comptes par entité, anomalies, `modifie_depuis: list[dict]` — les actions
  notées depuis la dernière reprise, hors sauvegardes), `appliquer.preparer(conn, chemin: Path) -> ApercuReprise`,
  `appliquer.remplacer_tout(conn, personne_id, donnees: DonneesClasseur) -> dict` : sauvegarde (motif
  `avant-reprise`), puis en une transaction vide et remplit les tables du lot 1 (sauf `personnes`, `identites`,
  `preferences`, `actions`), `classee_main = 1` pour une opération dont la catégorie diffère de celle que donne
  `Classeur.par_regle` quand une règle s'applique ; enregistre `meta.reprise_le` ; garde une copie du classeur dans
  `<dossier de données>/reprise/derniere-copie.xlsm` (pour la comparaison) ; note l'action. Les catégories utilisées
  au journal mais absentes du référentiel restent telles quelles ; `appliquer.hors_liste(conn) -> list[str]` les
  donne (« Catégorie / Sous-catégorie »).
- Produces: `demo.classeur.fabriquer(chemin: Path, foyer: FoyerFictif, *, valeurs_calculees: dict[str, object] | None = None, abimer: dict | None = None) -> None` :
  un `.xlsx` avec les mêmes feuilles, tableaux et colonnes que le vrai (d'après `reprise.md`) ; `valeurs_calculees`
  (adresse `"Feuille!A1"` → valeur) remplit les cellules de résultat, pour la comparaison ; `abimer` accepte
  `montant_ligne_3` (valeur d'erreur à écrire), `ligne_vide` (numéro de ligne du journal à vider),
  `categorie_inconnue` (nom donné à la catégorie d'une opération).
- API : `POST /api/reprise/apercu` (fichier), `POST /api/reprise/{id}/executer`.

- [ ] **Step 1: Tests** : `test_lit_le_journal_et_les_referentiels_du_faux_classeur`,
  `test_remplacer_tout_est_relancable` (deux reprises → mêmes comptes), `test_classee_main_si_differe_des_regles`,
  `test_avertit_si_modifie_depuis_la_derniere_reprise`, `test_sauvegarde_avant_reprise`,
  `test_classeur_lu_sur_une_copie` (empreinte du fichier inchangée), `test_montants_sans_erreur_d_arrondi`,
  `test_personnes_conservees`, et :

```python
def test_reprise_valeurs_en_erreur_et_hors_liste(tmp_path, conn):
    foyer = FoyerFictif(); chemin = tmp_path / "c.xlsx"
    fabriquer(chemin, foyer, abimer={"montant_ligne_3": "#VALEUR!", "ligne_vide": 5,
                                     "categorie_inconnue": "Ancienne catégorie"})
    apercu = preparer(conn, chemin)
    assert any("#VALEUR!" in a for a in apercu.anomalies)
    remplacer_tout(conn, 1, lire(chemin))
    assert "Ancienne catégorie" in hors_liste(conn)
```

- [ ] **Step 2:** → FAIL. **Step 3: Écrire.** **Step 4:** → PASS.
- [ ] **Step 5: Page** Réglages → **Reprise du classeur**, en bas, discrète : choisir le fichier, aperçu (nombres par
  entité, anomalies, avertissement « modifié depuis la dernière reprise » avec la liste), « Reprendre », rapport.
- [ ] **Step 6: Vérifier sur le vrai classeur** (dans la session où il est disponible, sans rien committer) :
  `uv run python -c "from pecule.reprise.classeur import lire; d=lire(Path('$CLASSEUR')); print({k: len(v) for k, v in vars(d).items()})"`
  → autant d'opérations que de lignes du journal, aucune anomalie inattendue.
- [ ] **Step 7: Commit** `git commit -m "Reprise du classeur : lecture, remplacement, avertissements"`.

---

### Task 12: Comparaison avec le classeur

**Files:**
- Create: `pecule/reprise/comparaison.py`, `pecule/static/js/pages/reglages-comparaison.js`
- Modify: `pecule/web/api_reprise.py`
- Test: `tests/reprise/test_comparaison.py`

**Interfaces:**
- Produces: `Bloc(nom: str, lire_excel: Callable[[Workbook], dict[str, int | str]], calculer: Callable[[sqlite3.Connection, int], dict[str, int | str]])`,
  `BLOCS: list[Bloc]` (les lots suivants y ajoutent les leurs),
  `LigneComparaison(bloc, libelle, excel, pecule, egal: bool)`,
  `comparer(conn, chemin_classeur: Path | None = None) -> list[LigneComparaison]` (par défaut la dernière copie
  gardée par la reprise ; année = celle de la cellule « année analysée » du tableau de bord). Égalité **au centime**.
- Blocs du lot 1 (cellules exactes dans `docs/reference/tableau-de-bord.md`) :
  **Journal** — nombre d'opérations, dernière date, total des revenus, total des dépenses (toutes années) ;
  **Indicateurs de l'année** — revenus et dépenses en vision budget (`Tableau de bord` C6, C7 : somme des montants
  de l'année, du type, `budget = 1`) et solde ; **Douze mois** — revenus et dépenses de chaque mois (C16:D27).
- API : `GET /api/reprise/comparaison`.

- [ ] **Step 1: Tests** : `test_comparaison_verte_apres_reprise_du_faux_classeur` (valeurs calculées du faux
  classeur = calcul indépendant fait dans le test), `test_ecart_signale_au_centime` (une opération modifiée de 1
  centime → une ligne rouge avec l'écart), `test_bloc_ajoutable`.
- [ ] **Step 2:** → FAIL. **Step 3: Écrire.** **Step 4:** → PASS.
- [ ] **Step 5: Page** : à côté du bouton de reprise, « Comparer avec le classeur » : un tableau par bloc, vert si
  égal, rouge sinon avec l'écart ; un résumé « N chiffres identiques sur M ».
- [ ] **Step 6: Vérifier sur le vrai classeur** (sans rien committer) : reprise puis comparaison → tout vert ; sinon,
  corriger le calcul ou la lecture et ajouter le cas au test.
- [ ] **Step 7: Commit** `git commit -m "Comparaison avec le classeur (lot 1)"`.

---

### Task 13: Bureau Windows, téléphone et mode démo

**Files:**
- Create: `pecule/cli.py`, `pecule/desktop.py` (d'après `foulee:foulee/desktop.py`), `pecule/telephone.py`
  (d'après `foulee:foulee/telephone.py`), `pecule/web/api_telephone.py`,
  `pecule/static/js/pages/reglages-telephone.js`, `pecule/static/manifest.webmanifest`, `pecule/static/icons/*`
- Test: `tests/test_cli.py`, `tests/test_desktop.py`, `tests/test_telephone.py`

**Interfaces:**
- Consumes: `create_app`, `sauvegardes.sauvegarde_du_jour`.
- Produces: `cli.main(argv: list[str] | None = None) -> int` : sans option, l'application de bureau ; `--serve`
  (serveur seul, sans icône ni navigateur) ; `--demo` (base temporaire remplie par `FoyerFictif`, bandeau « Démo ») ;
  `--port N` ; `--no-browser` ; `--at-login` ; `--after-update`.
- Produces: `desktop.main(*, port: int, at_login: bool, after_update: bool, no_browser: bool, no_tray: bool) -> int` —
  instance unique (mutex `Local\Pecule`), serveur uvicorn sur `127.0.0.1:port`, sauvegarde du jour au démarrage,
  icône (« Ouvrir Pécule », « Sauvegarder maintenant », « Lancer au démarrage de Windows », « Quitter Pécule »),
  démarrage avec Windows (clé `HKCU\…\Run`, valeur `Pecule`), ouverture en mode application d'Edge (sinon Chrome,
  sinon navigateur), comme Foulée.
- Produces: `telephone.status() -> dict`, `telephone.enable() -> dict`, `telephone.disable() -> dict` (relais
  `tailscale serve --bg 8771`), comme Foulée ; l'API enregistre le nom Tailscale du PC pour `securite.py` ;
  QR code SVG par `segno`.

- [ ] **Step 1: Tests** (repris et adaptés de ceux de Foulée pour ces modules) : `test_url_pour_une_page`,
  `test_options_de_lancement`, `test_demo_remplit_une_base_temporaire`, `test_statut_tailscale_absent`,
  `test_statut_tailscale_relais_actif` (sortie JSON de `tailscale` simulée), `test_relais_sur_le_bon_port`.
- [ ] **Step 2:** → FAIL. **Step 3: Écrire.** **Step 4:** → PASS.
- [ ] **Step 5: Page** Réglages → **Sur ton téléphone** : étapes qui se cochent (Tailscale installé, connecté,
  https activé), « Ouvrir l'accès » / « Couper l'accès », QR code, et le pas à pas pour la seconde personne
  (son propre compte Tailscale, partage du PC). Manifeste et icônes pour l'installer comme une appli.
- [ ] **Step 6: Commit** `git commit -m "Bureau Windows, accès téléphone par Tailscale, mode démo"`.
- [ ] **Step 7: Vérifier avec l'utilisateur, sur ses appareils**, dès qu'une version installable existe (tâche 14) :
  depuis le téléphone de la seconde personne, connectée avec **son** compte Tailscale, Pécule la reconnaît. Si
  l'identité n'arrive pas, ajouter le repli de la spec §12 (l'appareil se présente une fois, confirmé depuis le PC)
  avec son test `test_appareil_presente_puis_confirme`.

---

### Task 14: Mises à jour, installateur et publication

**Files:**
- Create: `pecule/updates.py` (d'après `foulee:foulee/updates.py`, sans canal de jeton : dépôt public),
  `pecule/web/api_mises_a_jour.py`, `pecule/static/js/pages/reglages-mises-a-jour.js`,
  `packaging/build.ps1`, `packaging/pecule.iss`, `packaging/smoke-test.ps1` (d'après Foulée),
  `.github/workflows/windows.yml`
- Test: `tests/test_updates.py`

**Interfaces:**
- Produces: `updates.REPO = "willyl02/pecule"`, motif d'installateur `^Pecule-Setup-(\d+\.\d+\.\d+(?:b\d+)?)\.exe$`,
  `updates.check(channel: str) -> dict`, `updates.download(...)`, `updates.launch_installer(path)` — une
  **sauvegarde** (motif `avant-mise-a-jour`) est faite avant de lancer l'installateur.
- Installateur : `AppName=Pécule`, nouvel `AppId` (GUID), `DefaultDirName={localappdata}\Programs\Pecule`,
  `PrivilegesRequired=lowest`, cases « icône sur le Bureau » et « lancer à l'ouverture de session » (cochée),
  `Pecule.exe` = `pythonw.exe` renommé avec l'icône, comme Foulée.
- Workflow `windows.yml` (déclenché à la main) : tests Windows, construction, essai complet (installer, démarrer,
  `GET http://127.0.0.1:8771/` → 200, désinstaller), publication de la *Release* avec `SHA256SUMS.txt`.

- [ ] **Step 1: Tests** : `test_motif_de_l_installateur`, `test_choix_de_la_version`, `test_lecture_des_versions`,
  `test_sauvegarde_avant_installation`. → FAIL, écrire, → PASS.
- [ ] **Step 2: Écrire** `build.ps1`, `pecule.iss`, `smoke-test.ps1`, `windows.yml`.
- [ ] **Step 3: Page** Réglages → Mises à jour (version installée, « Vérifier », « Mettre à jour »).
- [ ] **Step 4: Commit et pousser**, lancer le workflow sur `main` (`gh workflow run windows.yml --ref main`) →
  vert, *Release* `v0.1.0` publiée avec `Pecule-Setup-0.1.0.exe` et `SHA256SUMS.txt`. (Tant que le dépôt est
  privé, les mises à jour automatiques ne voient pas la *Release* : c'est attendu jusqu'à la tâche 16.)

---

### Task 15: Parcours complet et Aide

**Files:**
- Create: `tests/e2e/test_parcours.py`, `pecule/static/js/pages/aide.js` (contenu complet)
- Modify: `README.md`, `CHANGELOG.md`

- [ ] **Step 1: Test de bout en bout** (Playwright, application lancée sur une base vide, faux classeur et faux
  relevés générés) : créer les deux personnes → reprendre le faux classeur → comparaison toute verte → importer
  un relevé de compte et un de carte → le journal montre les nouvelles lignes, le badge « Journal à jour au » a
  changé → pointer deux lignes → reclasser un libellé avec aperçu → sauvegarder → restaurer la sauvegarde → les
  données d'avant reviennent. Captures en largeur PC et téléphone (375 px).
- [ ] **Step 2:** → PASS (corriger ce qui casse).
- [ ] **Step 3: Aide** : installer ; ouvrir sur le téléphone (Tailscale, et le partage pour la seconde personne) ;
  importer ses relevés (les deux motifs de nom, quoi faire d'un trou) ; reprendre le classeur et comparer ;
  sauvegarder, restaurer, réinstaller ; ce que Pécule ne fait pas encore (lots 2 à 5). `README.md` (installation,
  développement) et `CHANGELOG.md` (0.1.0).
- [ ] **Step 4: Commit** `git commit -m "Parcours complet testé, Aide du lot 1"`.

---

### Task 16: Passage du dépôt en public

- [ ] **Step 1: Vérifier tout l'historique** :
  `git log --all --name-only --format= | sort -u | uv run python scripts/verifier_donnees.py --liste -` → aucun
  fichier interdit ; `git log --all -p | ` recherche des mots de `.pecule-interdits.txt` → aucun résultat.
- [ ] **Step 2: Montrer le résultat à l'utilisateur et lui demander confirmation.** Rien ne se fait sans son accord.
- [ ] **Step 3:** `gh repo edit willyl02/pecule --visibility public --accept-visibility-change-consequences` ;
  vérifier `PUBLIC`. Depuis un PC, `Pecule-Setup-0.1.0.exe` se télécharge sans compte, et une version de test
  `0.1.1` publiée ensuite est proposée par « Mettre à jour ».
