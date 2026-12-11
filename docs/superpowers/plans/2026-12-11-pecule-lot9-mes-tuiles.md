# Pécule — lot 9 (Mes tuiles : mode édition à la Foulée, tuiles libres, Apparence) : plan de construction

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** livrer Pécule 0.9.0 : un Tableau de bord fait de tuiles (largeur, hauteur, titre, réglages, roue crantée,
glisser-déposer), deux tuiles libres (Courbe ou barres, Chiffre) qui suivent une catégorie, une sous-catégorie, une
charge, un texte du libellé, un livret ou un total d'ensemble, et l'Apparence (un style clair, un style sombre, prêts
ou personnalisés).

**Architecture:** la composition (préférence `tableau_de_bord`) devient `{"version": 2, "tuiles": [...]}` ; le
catalogue des types de tuile et la validation vivent dans `pecule/tuiles.py`, qui s'appuie sur le catalogue des cartes
du lot 7 (`pecule/vues.py`, inchangé). Les valeurs des tuiles libres sont calculées par `pecule/series.py`, qui réutilise
les règles existantes (`tableau_de_bord._budget`, `epargne`, `surveillance.rattacher`). L'Apparence a sa source en
Python (`pecule/apparence.py` : styles, jetons, contrôles) et son application dans `pecule/static/js/apparence.js`.

**Tech Stack:** inchangée (Python ≥ 3.12, FastAPI, SQLite, JavaScript sans framework, ECharts embarqué, pytest,
Playwright). Aucune dépendance nouvelle.

**Spec:** `docs/superpowers/specs/2026-12-11-pecule-lot9-design.md` ; le design général
`docs/superpowers/specs/2026-12-04-pecule-design.md` pour tout ce qui ne change pas.

## Global Constraints

- Interface **en français**, tutoiement ; aucune ressource chargée depuis internet ; chaque page lisible à **375 px**
  sans débordement horizontal.
- Règles dataviz : un seul axe des valeurs ; teintes `--serie-1` à `--serie-5` dans l'ordre fixe, jamais une sixième ;
  légende HTML dès deux séries ; clair et sombre ; un état jamais signalé par la couleur seule.
- Largeurs permises **3, 4, 6, 8, 9, 12** douzièmes (25, 33, 50, 66, 75, 100 %) ; hauteur **0 (auto) à 8** rangées de
  **120 px** ; **30 tuiles** au plus ; titre de **60 caractères** au plus ; **1 à 5 éléments** par Courbe.
- Les cartes gardent leur aspect dans leur page d'origine ; les tests existants des pages restent verts.
- Vision budget pour les sommes (opérations `budget = 1`, à leur date d'achat), sauf l'épargne versée et les charges,
  qui suivent les règles de leurs pages (sans filtre budget).
- Deux personnes, mêmes droits ; composition et apparence par personne, modifiables depuis le téléphone.
- **Aucune donnée personnelle dans le dépôt** : `uv run --quiet python scripts/verifier_donnees.py` avant **chaque**
  commit, messages relus contre `.pecule-interdits.txt` ; jeux d'essai inventés.
- Commits en français, terminés par les lignes d'attribution de la session.

## Décisions déjà prises dans ce plan

- **Contraste des séries d'un style personnalisé** : la conception demande « au moins 3 » sur les cartes, mais la
  palette Pécule elle-même descend à 2,0 en clair sur le fond d'aujourd'hui (les palettes du lot 7 sont réglées par
  leur clarté, pas par ce contraste). La règle devient : **chaque série garde au moins 90 % du contraste qu'elle a sur
  le style Pécule du même thème**. Le texte (4,5), l'accent, les revenus / dépenses et les couleurs d'état (3) gardent
  la règle de la conception.
- Hauteur fixe : la tuile prend `h × 120 px + (h − 1) × écart` et fait défiler son contenu ; pas de rangées partagées
  de grille (`grid-auto-rows: auto`), comme Foulée sur téléphone.
- Tailles par défaut des tuiles libres : Courbe 6 × 3, Chiffre 3 × auto.

## Review Focus

1. **Une composition 0.8 qui contient une carte disparue** : les autres reviennent, à leur largeur d'origine. →
   `test_lire_ancienne_forme_carte_disparue` (tâche 1).
2. **Un élément suivi dont la catégorie a été renommée ou le livret supprimé** : la série dit « introuvable », les
   autres éléments se dessinent, la tuile le dit et ne disparaît pas. → `test_serie_element_introuvable` (tâche 2),
   `test_tuile_element_introuvable` (tâche 6).
3. **Les largeurs par défaut de Python et du registre JavaScript divergent** : une carte change de taille au passage
   en 0.9. → `test_largeurs_par_defaut_identiques` (tâche 5).
4. **Style personnalisé puis bascule clair / sombre** (ou thème automatique la nuit) : ce sont les jetons de l'autre
   thème qui s'appliquent, et rien de l'ancien ne reste. → `test_style_suit_le_theme` (tâche 4).
5. **Chiffre un 29 février, ou une période d'il y a un an nulle** : pas d'erreur ; « pas de comparaison ». →
   `test_chiffre_29_fevrier`, `test_chiffre_sans_comparaison` (tâche 2).

## Structure des fichiers

```
pecule/tuiles.py                   types de tuile, composition v2 : valider (stricte), lire (indulgente), origine
pecule/series.py                   éléments proposables, périodes, valeurs, série et chiffre
pecule/apparence.py                styles, jetons, contrôles de lisibilité, validation de la préférence
pecule/web/api_tuiles.py           /api/tuiles/elements, /api/tuiles/serie, /api/tuiles/chiffre
pecule/web/api_personnes.py        préférences tableau_de_bord (v2) et apparence ; /api/moi : styles
pecule/web/api_tableau_de_bord.py  /api/tableau-de-bord/cartes : types, origine, vue (v2)
pecule/static/js/apparence.js      jetons, application, cache du premier dessin
pecule/static/js/cartes/index.js   cadre(titre), afficherTuiles
pecule/static/js/cartes/libres.js  tuiles Courbe et Chiffre, choix d'un élément
pecule/static/js/pages/tableau-de-bord.js  grille, barre d'outils, glisser-déposer, catalogue, roue crantée
pecule/static/js/pages/reglages.js section Affichage : styles clair / sombre, Personnalisé
```

---

### Task 1: La composition en tuiles (`pecule/tuiles.py`)

**Files:**
- Create: `pecule/tuiles.py`, `tests/test_tuiles.py`
- Modify: `pecule/web/api_personnes.py` (préférence `tableau_de_bord`), `pecule/web/api_tableau_de_bord.py` (route
  `/tableau-de-bord/cartes`), `tests/web/test_api_tableau_de_bord.py`

**Interfaces:**
- Consumes: `vues.CARTES`, `vues.VUE_ORIGINE`, `vues.PREFERENCE`.
- Produces:
  - `LARGEURS = (3, 4, 6, 8, 9, 12)`, `HAUTEUR_MAX = 8`, `MAX_TUILES = 30`, `TITRE_MAX = 60`, `MAX_ELEMENTS = 5`.
  - `LARGEUR_CARTE: dict[str, int]` : `douze-mois` 8 ; `rapprochement`, `flux-compte`, `excedent`, `socle-charges` 4 ;
    `postes-lourds`, `fixe-variable` 6 ; toutes les autres cartes de `vues.CARTES` 12.
  - `CHIFFRES = ("revenus", "depenses", "solde", "taux_epargne", "charges_fixes", "part_charges_fixes",
    "reste_a_vivre", "epargne_estimee", "verse_epargne")`.
  - `TYPES: dict[str, dict]` : chaque carte de `vues.CARTES` → `{"page", "largeur", "hauteur": 0, "reglages": []}`
    (`indicateurs` : un réglage `{"cle": "chiffres", "genre": "chiffres", "libelle": "Chiffres affichés",
    "defaut": list(CHIFFRES)}`) ; plus `courbe` (page None, libellé « Courbe ou barres », largeur 6, hauteur 3,
    réglages `elements` genre `elements` défaut `[]` ; `style` genre `choix` options courbe « Courbe », barres
    « Barres », aire « Aire », défaut `courbe` ; `regroupement` options mois « Mois », trimestre « Trimestre »,
    annee « Année », défaut `mois` ; `periode` options annee « Suivre l'année affichée », 6 « 6 derniers mois »,
    12 « 12 derniers mois », 24 « 24 derniers mois », 36 « 36 derniers mois », tout « Depuis le début », défaut
    `annee`) et `chiffre` (page None, libellé « Chiffre », largeur 3, hauteur 0, réglages `element` genre `element`
    défaut `None` ; `periode` options mois « Ce mois-ci », mois_dernier « Le mois dernier », annee « Cette année »,
    12 « Les 12 derniers mois », défaut `mois`). Les options sont des chaînes.
  - `valider_element(e) -> dict` : `{"genre": "ensemble", "nom": revenus|depenses|solde|epargne}`,
    `{"genre": "categorie", "nom": str}`, `{"genre": "sous_categorie", "categorie": str, "nom": str}`,
    `{"genre": "charge", "id": int}`, `{"genre": "libelle", "texte": str}` (espaces réduits, 2 à 40 caractères),
    `{"genre": "livret", "id": int}` ; noms de 1 à 80 caractères ; sinon `ValueError("Élément refusé : …")`.
  - `valider(composition) -> dict` (stricte, pour l'écriture) ; `lire(valeur: str | None) -> dict` (indulgente) ;
    `origine() -> dict` ; `catalogue() -> list[dict]` (`[{"type", "page", "libelle", "largeur", "hauteur",
    "reglages"}]`, cartes dans l'ordre de `vues.CARTES`, puis courbe, chiffre).
  - Une tuile normalisée : `{"id": "8 hex", "type", "w", "h", "titre", "reglages"}` (réglages complets : chaque clé
    du type, défaut si absente).

- [ ] **Step 1: Write the failing tests** (`tests/test_tuiles.py`)

```python
def test_origine():
    o = tuiles.origine()
    assert o["version"] == 2
    assert [t["type"] for t in o["tuiles"]] == list(vues.VUE_ORIGINE)
    assert [t["w"] for t in o["tuiles"]] == [12, 12, 8, 4, 4, 4, 4, 12]
    assert all(t["h"] == 0 and t["titre"] == "" for t in o["tuiles"])
    assert len({t["id"] for t in o["tuiles"]}) == 8

def test_lire_ancienne_forme():            # la liste du lot 7
    v = tuiles.lire('["rythme","douze-mois"]')
    assert [(t["type"], t["w"], t["h"]) for t in v["tuiles"]] == [("rythme", 12, 0), ("douze-mois", 8, 0)]

def test_lire_ancienne_forme_carte_disparue():
    v = tuiles.lire('["disparue","rapprochement"]')
    assert [(t["type"], t["w"]) for t in v["tuiles"]] == [("rapprochement", 4)]

@pytest.mark.parametrize("valeur", [None, "", "[]", "{}", "pas du json", '{"version":2,"tuiles":[]}'])
def test_lire_vide_ou_illisible(valeur):
    assert tuiles.lire(valeur) == tuiles.origine()

def test_lire_reglage_invalide_reprend_le_defaut():
    v = tuiles.lire(json.dumps({"version": 2, "tuiles": [
        {"id": "a1b2c3d4", "type": "courbe", "w": 7, "h": 20, "titre": 5,
         "reglages": {"style": "camembert", "elements": [{"genre": "categorie", "nom": "Loisirs"}, {"genre": "x"}]}},
        {"id": "a1b2c3d5", "type": "inconnu", "w": 6, "h": 0}]}))
    t, = v["tuiles"]
    assert (t["w"], t["h"], t["titre"]) == (6, 3, "")
    assert t["reglages"] == {"elements": [{"genre": "categorie", "nom": "Loisirs"}], "style": "courbe",
                             "regroupement": "mois", "periode": "annee"}

def test_valider_complete_et_donne_des_identifiants():
    v = tuiles.valider({"version": 2, "tuiles": [{"type": "rythme", "w": 6, "h": 2},
                                                  {"type": "rythme", "w": 12, "h": 0, "titre": "  Mon rythme  "}]})
    a, b = v["tuiles"]
    assert a["id"] != b["id"] and re.fullmatch(r"[0-9a-f]{8}", a["id"])
    assert b["titre"] == "Mon rythme" and a["reglages"] == {}

@pytest.mark.parametrize("tuile, message", [
    ({"type": "disparue", "w": 12, "h": 0}, "Type de tuile inconnu : disparue."),
    ({"type": "rythme", "w": 5, "h": 0}, "Largeur refusée : 5"),
    ({"type": "rythme", "w": 12, "h": 9}, "Hauteur refusée : 9"),
    ({"type": "rythme", "w": 12, "h": 0, "titre": "x" * 61}, "60 caractères au plus"),
    ({"type": "courbe", "w": 6, "h": 3, "reglages": {"elements": []}}, "Courbe ou barres : de 1 à 5 éléments."),
    ({"type": "courbe", "w": 6, "h": 3, "reglages": {"elements": [{"genre": "libelle", "texte": "x"}]}},
     "Élément refusé"),
    ({"type": "chiffre", "w": 3, "h": 0, "reglages": {"element": None}}, "Chiffre : choisis un élément."),
    ({"type": "indicateurs", "w": 12, "h": 0, "reglages": {"chiffres": []}}, "au moins un chiffre"),
    ({"type": "indicateurs", "w": 12, "h": 0, "reglages": {"chiffres": ["solde", "solde"]}}, "en double"),
    ({"type": "courbe", "w": 6, "h": 3, "reglages": {"elements": [{"genre": "ensemble", "nom": "revenus"}],
                                                     "periode": "48"}}, "Période refusée : 48."),
])
def test_valider_refuse(tuile, message):
    with pytest.raises(ValueError, match=re.escape(message)):
        tuiles.valider({"version": 2, "tuiles": [tuile]})

def test_valider_trente_au_plus_et_ids_en_double():
    with pytest.raises(ValueError, match="30 tuiles au plus"):
        tuiles.valider({"version": 2, "tuiles": [{"type": "rythme", "w": 12, "h": 0}] * 31})
    with pytest.raises(ValueError, match="en double : a1b2c3d4"):
        tuiles.valider({"version": 2, "tuiles": [{"id": "a1b2c3d4", "type": "rythme", "w": 12, "h": 0}] * 2})

def test_catalogue():
    c = tuiles.catalogue()
    assert [x["type"] for x in c] == [*vues.CARTES, "courbe", "chiffre"]
    assert next(x for x in c if x["type"] == "courbe")["libelle"] == "Courbe ou barres"
```

Plus dans `tests/web/test_api_tableau_de_bord.py` : `test_vue_v2_enregistree_et_relue` (POST `/api/preferences`
`tableau_de_bord` avec une composition v2 → `/api/tableau-de-bord/cartes` rend `vue` normalisée, `types` = catalogue,
`origine` = `tuiles.origine()`), `test_vue_v2_refusee` (largeur 5 → 400 avec le message), `test_vue_par_personne`
(adapter celui du lot 7 s'il existe : la composition d'une personne ne touche pas l'autre).

- [ ] **Step 2: Run** `uv run pytest tests/test_tuiles.py tests/web/test_api_tableau_de_bord.py -q` — Expected: FAIL
  (module `pecule.tuiles` absent).
- [ ] **Step 3: Implement** `pecule/tuiles.py` ; dans `api_personnes.definir_preference`, la clé `tableau_de_bord`
  accepte un objet JSON (`tuiles.valider`) ou `None` (suppression, vue d'origine) ; une liste (forme 0.7) est encore
  acceptée et convertie par `tuiles.lire` puis `tuiles.valider`. `/api/tableau-de-bord/cartes` rend
  `{"types": catalogue(), "origine": origine(), "vue": lire(préférence)}`. Les identifiants des tuiles converties de
  l'ancienne forme sont déterministes (`f"{i:08x}"` à partir de 1), ceux d'origine aussi ; une tuile créée sans `id`
  reçoit `secrets.token_hex(4)`. Messages : « Une vue est un objet {version: 2, tuiles: […]}. », « Type de tuile
  inconnu : {t}. », « Largeur refusée : {w} (3, 4, 6, 8, 9 ou 12). », « Hauteur refusée : {h} (0 à 8). », « Titre trop
  long : 60 caractères au plus. », « 30 tuiles au plus. », « Identifiant de tuile en double : {id}. », « Période
  refusée : {p}. » (idem Style, Regroupement), « Indicateurs : au moins un chiffre. », « Indicateurs : chiffre inconnu
  ou en double : {c}. ».
- [ ] **Step 4: Run** les deux fichiers de tests puis `uv run pytest tests/test_vues.py tests/web -q` — Expected: PASS.
- [ ] **Step 5: Commit** « Tableau de bord : la composition en tuiles (largeur, hauteur, titre, réglages) ».

### Task 2: Les valeurs des tuiles libres (`pecule/series.py`)

**Files:**
- Create: `pecule/series.py`, `pecule/web/api_tuiles.py`, `tests/test_series.py`, `tests/web/test_api_tuiles.py`
- Modify: `pecule/epargne.py` (`mouvements_epargne_entre`), `pecule/web/app.py` (routeur)

**Interfaces:**
- Consumes: `tuiles.valider_element`, `tuiles.TYPES["courbe"|"chiffre"]` (options de période et de regroupement),
  `db.sans_accents` (fonction SQL `sans_accents`), `surveillance.rattacher(conn) -> dict[int, list[dict]]`,
  `epargne.solde_livret_au(conn, livret, jour, taux)`, `epargne.taux_effectif(conn, livret)`.
- Produces:
  - `epargne.mouvements_epargne_entre(conn, du: str, avant: str) -> int` ; `mouvements_epargne(conn, annee)` l'appelle.
  - `series.disponibles(conn) -> dict` : `{"ensemble": [{"nom", "libelle"}], "categories": [{"nom", "type"}],
    "sous_categories": [{"categorie", "nom"}], "charges": [{"id", "libelle"}], "livrets": [{"id", "libelle"}]}`
    (ordre des tables ; libellé d'un livret : `nom`, sinon « {sous_categorie} ({titulaire}) »).
  - `series.libelle(conn, element) -> str | None` (None : introuvable). Ensemble : Revenus, Dépenses, Solde,
    Épargne versée ; catégorie : son nom ; sous-catégorie : « {categorie} › {nom} » ; charge : son libellé ;
    libellé : « « {texte} » » ; livret : son libellé.
  - `series.periodes(regroupement: str, periode: str, annee: int, aujourdhui: date, premier: date | None)
    -> list[tuple[date, date, str]]` (début inclus, fin exclue, étiquette « janv. 2026 » / « T1 2026 » / « 2026 »).
  - `series.serie(conn, elements: list[dict], regroupement: str, periode: str, annee: int, aujourdhui: date) -> dict`
    : `{"periodes": [{"debut", "fin", "libelle"}], "series": [{"element", "libelle", "introuvable": bool,
    "valeurs": list[int | None] | None}]}`.
  - `series.chiffre(conn, element: dict, periode: str, aujourdhui: date) -> dict` : `{"libelle", "introuvable",
    "valeur", "precedente", "evolution": float | None, "du", "au", "du_avant", "au_avant"}` (dates ISO, `au` inclus).
  - Routes : `GET /api/tuiles/elements` → `disponibles` ; `POST /api/tuiles/serie` `{elements, regroupement, periode,
    annee}` ; `POST /api/tuiles/chiffre` `{element, periode}` (éléments validés par `valider_element`).

Règles de calcul (spec § 6.4) :
- Périodes : `annee` = l'année affichée ; `6`… `36` = les n mois finissant au mois d'`aujourdhui` ; `tout` = du mois de
  la première opération (ou du mois courant s'il n'y en a pas) au mois courant. Regroupement trimestre / année : les
  tranches suivent le calendrier, la première est rognée au début de la période.
- Une tranche qui commence après `aujourdhui` vaut `None` pour tout élément.
- `ensemble` : revenus / dépenses `budget = 1` ; solde = revenus − dépenses ; épargne = `mouvements_epargne_entre`.
- `categorie` / `sous_categorie` (`budget = 1`) : selon le type de la catégorie (table `categories`) : Dépense → ses
  dépenses ; Revenu → ses revenus ; « Revenu / Dépense » → dépenses − revenus. Catégorie ou sous-catégorie absente
  des tables → introuvable.
- `charge` : la somme des lignes de `surveillance.rattacher(conn)[id]` de la tranche (calculé une fois par appel).
- `libelle` : dépenses `budget = 1` dont `sans_accents(libelle)` contient `sans_accents(texte)`.
- `livret` : `solde_livret_au(conn, livret, jour, taux_effectif)` avec `jour = min(fin − 1 jour, aujourdhui)` ; `None`
  si `jour` est avant le premier solde connu (plus petite année de `livrets_soldes` avec un solde saisi, plus petite
  date de `livrets_soldes_dates`).
- Chiffre : `mois` = du 1er du mois à `aujourdhui` ; `mois_dernier` = le mois précédent entier ; `annee` = du
  1er janvier à `aujourdhui` ; `12` = du 1er du mois d'il y a 11 mois à `aujourdhui`. La période d'avant est la même,
  un an plus tôt (le 29 février devient le 28). `evolution = (valeur − precedente) / |precedente|`, `None` si
  `precedente` vaut 0 ou None. Livret : solde à la fin de chaque période.

- [ ] **Step 1: Write the failing tests** (`tests/test_series.py`, sur une base de test remplie par un jeu inventé :
  catégories « Alimentation » (Dépense, sous-catégories Courses et Restaurant), « Salaire » (Revenu), « Remboursements »
  (Revenu / Dépense), une catégorie de nature Épargne, une charge « Assurance Exemple » de clé « ASSUR EXEMPLE », un
  livret avec un solde au 1er janvier 2025).

```python
def test_periodes_mois_de_l_annee():
    p = series.periodes("mois", "annee", 2026, date(2026, 3, 10), None)
    assert len(p) == 12 and p[0] == (date(2026, 1, 1), date(2026, 2, 1), "janv. 2026")

def test_periodes_trimestres_rognees():
    p = series.periodes("trimestre", "6", 2026, date(2026, 5, 20), None)
    assert [x[2] for x in p] == ["T4 2025", "T1 2026", "T2 2026"] and p[0][0] == date(2025, 12, 1)

def test_periodes_depuis_le_debut():
    p = series.periodes("annee", "tout", 2026, date(2026, 5, 20), date(2024, 7, 3))
    assert [x[2] for x in p] == ["2024", "2025", "2026"] and p[0][0] == date(2024, 7, 1)

def test_categorie_egale_l_explorateur(conn):     # même total que l'Explorateur, mois par mois
def test_sous_categorie_egale_l_explorateur(conn):
def test_ensemble_egale_le_tableau_de_bord(conn): # revenus, dépenses, solde : _budget ; épargne : mouvements_epargne
def test_categorie_revenu_et_mixte(conn):         # Salaire → revenus ; Remboursements → dépenses − revenus
def test_charge_egale_la_surveillance(conn):
def test_libelle_sans_accents_ni_majuscules(conn):  # « netflix » trouve « PRLV NETFLIX.COM » ; hors budget exclu
def test_livret_egale_la_page_du_livret(conn):    # solde_livret_au aux fins de mois ; None avant 2025
def test_mois_futurs_vides(conn):                 # année affichée en cours : tranches après aujourd'hui → None
def test_serie_element_introuvable(conn):
    s = series.serie(conn, [{"genre": "categorie", "nom": "Disparue"},
                            {"genre": "categorie", "nom": "Alimentation"}], "mois", "annee", 2026, date(2026, 6, 1))
    assert s["series"][0] == {"element": {"genre": "categorie", "nom": "Disparue"}, "libelle": "Disparue",
                              "introuvable": True, "valeurs": None}
    assert s["series"][1]["introuvable"] is False
def test_chiffre_mois_en_cours_compare_au_meme_jour(conn):
def test_chiffre_29_fevrier(conn):                # aujourdhui = 2028-02-29 → période d'avant jusqu'au 2027-02-28
def test_chiffre_sans_comparaison(conn):          # rien un an plus tôt → evolution None
def test_disponibles(conn):
```

`tests/web/test_api_tuiles.py` : `test_elements`, `test_serie`, `test_chiffre`, `test_element_refuse` (400 avec
« Élément refusé »), `test_serie_six_elements_refusee` (400 « de 1 à 5 éléments »).

- [ ] **Step 2: Run** `uv run pytest tests/test_series.py tests/web/test_api_tuiles.py -q` — Expected: FAIL (module absent).
- [ ] **Step 3: Implement** `epargne.mouvements_epargne_entre`, `pecule/series.py`, `pecule/web/api_tuiles.py`, le
  branchement dans `web/app.py`. Les sommes se font en SQL par tranche (une requête `GROUP BY` sur
  `substr(date, 1, 7)` puis regroupement en Python suffit).
- [ ] **Step 4: Run** les tests du Step 2 puis `uv run pytest tests/test_epargne.py tests/test_tableau_de_bord.py -q`
  — Expected: PASS.
- [ ] **Step 5: Commit** « Tuiles libres : les valeurs d'un élément par période, et le chiffre comparé à un an plus tôt ».

### Task 3: L'Apparence côté serveur (`pecule/apparence.py`)

**Files:**
- Create: `pecule/apparence.py`, `tests/test_apparence.py`
- Modify: `pecule/web/api_personnes.py` (préférence `apparence`, `/api/moi` → `styles`, route
  `POST /api/apparence/verifier`), `tests/web/test_api_personnes.py` ou le fichier de tests existant des préférences

**Interfaces:**
- Consumes: `palettes.contraste`, `palettes.PALETTES`.
- Produces:
  - `CHAMPS = ("page", "surface", "ink", "accent")`.
  - `STYLES = {"clair": {"pecule", "sable", "ciel", "contraste"}, "sombre": {"pecule", "ardoise", "encre",
    "braise"}}`, chaque style `{"libelle", "indice", "base": {page, surface, ink, accent}}` ; `pecule` reprend
    `app.css` (clair : `#f4f3ef`, `#fdfcfa`, `#1d1b16`, `#b8860b` ; sombre : `#13120f`, `#1c1a16`, `#ece8df`,
    `#d4a72c`). Indices : « Les couleurs d'origine de Pécule. », « Tons chauds, crème et terre cuite. », « Bleu clair
    et frais. », « Blanc et noir francs, pour le plein soleil. », « Gris bleuté, accent bleu. », « Noir profond :
    économe sur les écrans OLED. », « Brun chaud, accent orangé. ». Couleurs des autres styles adaptées de Foulée
    (`apparence.js` de sa branche beta), ajustées s'il le faut pour passer `verifier` avec les cinq palettes.
  - `ETATS = {"clair": {"revenu": "#1e7a3a", "depense": "#b02a2a", "good": "#1e7a3a", "bad": "#b02a2a",
    "warn": "#a86b00"}, "sombre": {"revenu": "#3fb36a", "depense": "#e66767", "good": "#3fb36a", "bad": "#e66767",
    "warn": "#e0a72e"}}`.
  - `jetons(base: dict, sombre: bool) -> dict[str, str]` : `--page`, `--surface`, `--ink` ; `--surface-2` =
    sombre ? mélange(surface, ink, 0,05) : mélange(surface, page, 0,6) ; `--ink-2` mélange(ink, surface, 0,27 | 0,3) ;
    `--muted` (0,45 | 0,48) ; `--hair` (0,86 | 0,87) ; `--base` (0,78 | 0,76) ; `--btn-ink` = ink ; `--btn-text` =
    sombre ? page : surface ; `--accent` ; `--accent-ink` = celui de `#ffffff` / `#13120f` qui contraste le plus avec
    l'accent. `mélange(a, b, t)` : interpolation linéaire RVB 0–255, arrondie au plus proche avec 0,5 vers le haut (`floor(x + 0,5)` en
    Python comme en JavaScript, pas `round` de Python), en `#rrggbb` minuscules.
  - `verifier(base: dict, mode: str, palette: str) -> list[str]` (vide : lisible). Messages (nombre à une décimale,
    virgule) : « Le texte est trop pâle sur les cartes : contraste {c}, il faut 4,5. », « Le texte est trop pâle sur
    le fond : contraste {c}, il faut 4,5. », « L'accent ressort trop peu sur les cartes : contraste {c}, il faut 3. »,
    « Le texte des boutons d'accent est peu lisible : contraste {c}, il faut 3. », « Les revenus ressortent trop peu
    sur les cartes : contraste {c}, il faut 3. » (idem « Les dépenses », « Les alertes » pour warn), « La couleur
    {i} des graphiques ressort moins bien que sur le style Pécule : contraste {c} au lieu de {r}. » (règle 90 %).
  - `base_de(valeur: dict | None, mode: str) -> dict | None` (None : style Pécule par défaut).
  - `valider(valeur: dict, palette: str) -> dict` : clés permises `clair`, `sombre`, `perso_clair`, `perso_sombre` ;
    styles connus ou `perso` ; couleurs `#rrggbb` (rendues en minuscules) ; un style `perso` exige son `perso_<mode>`
    et `verifier` vide, sinon `ValueError` avec le premier message. Messages : « Style inconnu : {x}. », « Couleur
    refusée : {x}. », « Choisis les quatre couleurs du style personnalisé. ».
  - `catalogue() -> dict` : `{"clair": [{"id", "libelle", "indice", "base"}], "sombre": [...]}` (+ entrée « perso »
    côté écran seulement).
  - API : `POST /api/preferences {cle: "apparence", valeur: JSON | null}` ; `POST /api/apparence/verifier {base, mode}`
    → `{"problemes": [...], "jetons": jetons(base, mode == "sombre")}` (palette de la personne) ; `/api/moi` gagne
    `"styles": catalogue()`.

- [ ] **Step 1: Write the failing tests**

```python
def test_style_pecule_egale_app_css():          # bases « pecule » = valeurs :root / [data-theme=dark] d'app.css
def test_etats_egalent_app_css():
@pytest.mark.parametrize("mode", ["clair", "sombre"])
@pytest.mark.parametrize("palette", list(palettes.PALETTES))
def test_chaque_style_pret_passe(mode, palette):
    for nom, s in apparence.STYLES[mode].items():
        assert apparence.verifier(s["base"], mode, palette) == [], nom
def test_jetons_de_reference():
    j = apparence.jetons({"page": "#000000", "surface": "#ffffff", "ink": "#000000", "accent": "#ffffff"}, False)
    assert j["--surface-2"] == "#666666" and j["--ink-2"] == "#4d4d4d" and j["--btn-text"] == "#ffffff"
    assert j["--accent-ink"] == "#13120f"
def test_un_texte_pale_est_refuse():
    base = {**apparence.STYLES["clair"]["pecule"]["base"], "ink": "#bbbbbb"}
    assert apparence.verifier(base, "clair", "pecule")[0].startswith("Le texte est trop pâle sur les cartes : contraste 1,")
def test_series_regle_des_90_pour_cent():       # surface sombre très claire en mode sombre → message « La couleur 1 … »
def test_valider():
def test_valider_refuse_perso_illisible():
def test_valider_refuse_style_inconnu_et_couleur():
```

Tests d'API : `test_apparence_enregistree` (préférence relue dans `/api/moi`), `test_apparence_illisible_refusee`
(400, message), `test_verifier` (route), `test_styles_dans_moi`.

- [ ] **Step 2: Run** `uv run pytest tests/test_apparence.py tests/web -q -k "apparence or style"` — Expected: FAIL.
- [ ] **Step 3: Implement** `pecule/apparence.py` et l'API.
- [ ] **Step 4: Run** les tests du Step 2 et `tests/test_palettes.py` — Expected: PASS.
- [ ] **Step 5: Commit** « Apparence : styles clair et sombre, style personnalisé vérifié ».

### Task 4: L'Apparence à l'écran

**Files:**
- Create: `pecule/static/js/apparence.js`, `tests/e2e/test_pages_lot9.py` (partie Apparence)
- Modify: `pecule/static/js/app.js` (`appliquerPreferences`, `peindreTheme`), `pecule/static/index.html` (script du
  premier dessin), `pecule/static/js/pages/reglages.js` (section Affichage), `pecule/static/css/app.css`,
  `tests/e2e/test_pages_lot7.py` (les tests d'accent : l'accent n'est plus proposé)

**Interfaces:**
- Consumes: `/api/moi` (`styles`, `preferences.apparence`), `POST /api/apparence/verifier`, `POST /api/preferences`.
- Produces: `apparence.js` : `jetons(base, sombre)` (même calcul que Python), `baseDe(valeur, mode)`,
  `appliquerApparence(valeur)` (pose ou retire les jetons sur `document.documentElement.style` selon le thème affiché,
  met à jour `meta[name=theme-color]` s'il existe, garde `{clair, sombre}` calculés dans `localStorage`
  `pecule-apparence-jetons`, ou l'efface quand les deux styles sont Pécule) ; `estSombre()`.
- Écran : sections `#st-style-clair` et `#st-style-sombre`, boutons `[data-style=<id>]` (aperçu : fond, une carte,
  deux traits de texte, un trait d'accent ; libellé ; indice) dont « Personnalisé » (`data-style=perso`) ; l'éditeur
  `#st-perso-clair` / `#st-perso-sombre` : quatre `input[type=color][name=page|surface|ink|accent]`, l'aperçu, la liste
  `.st-problemes` (remplie par `/api/apparence/verifier`, après 200 ms de calme), le bouton « Enregistrer ce style »
  (désactivé tant qu'il y a un problème). La phrase « Le style du thème qui n'est pas affiché se voit dans son
  aperçu ; choisis « Clair » ou « Sombre » ci-dessus pour le voir en grand. ». La section « Couleur d'accentuation »
  disparaît.
- Accent du lot 7 : `appliquerPreferences` ne pose `data-accent` que si `preferences.apparence` est absent.

- [ ] **Step 1: Write the failing tests** (`tests/e2e/test_pages_lot9.py`)

```python
def test_choisir_un_style_sombre(ouvrir):       # thème Sombre, style Ardoise → --surface = base ardoise, --surface-2 =
                                                # apparence.jetons(...) ; rechargé : identique, sans éclair (le script
                                                # d'index.html pose --page avant app.js : lu dès DOMContentLoaded)
def test_style_suit_le_theme(ouvrir):           # clair Sable + sombre Encre ; bascule Clair ↔ Sombre : les jetons du
                                                # thème affiché, aucun jeton de l'autre ; retour au style Pécule :
                                                # plus aucun jeton posé en ligne
def test_style_personnalise(ouvrir):            # texte #cccccc : un problème affiché, bouton désactivé ; texte #222222 :
                                                # aucun problème, enregistré, appliqué
def test_accent_du_lot_7_garde(ouvrir):         # préférence accent=rose sans apparence → --accent rose ; choisir un style
                                                # → l'accent du style
def test_apparence_au_telephone(ouvrir):        # 375 px : pas de débordement, 5 styles par thème
```

- [ ] **Step 2: Run** `uv run pytest tests/e2e/test_pages_lot9.py -q -k "style or apparence or accent"` — Expected: FAIL.
- [ ] **Step 3: Implement** ; adapter `test_choisir_une_palette` et `test_reglages_affichage_telephone` du lot 7
  (plus de `#st-accents`).
- [ ] **Step 4: Run** les tests du Step 2 puis `uv run pytest tests/e2e/test_pages_lot7.py -q` — Expected: PASS.
- [ ] **Step 5: Commit** « Apparence : choisir un style clair et un style sombre, ou les siens ».

### Task 5: Le Tableau de bord en tuiles, mode édition et roue crantée

**Files:**
- Modify: `pecule/static/js/pages/tableau-de-bord.js` (réécrit), `pecule/static/js/cartes/index.js`,
  `pecule/static/js/cartes/tableau-de-bord.js` (Indicateurs lit `ctx.reglages.chiffres`), `pecule/static/css/app.css`,
  `tests/e2e/test_pages_lot7.py` (tests de « Modifier la vue »), `tests/e2e/test_pages_lot9.py`

**Interfaces:**
- Consumes: `GET /api/tableau-de-bord/cartes` → `{types, origine, vue}` ; `POST /api/preferences`.
- Produces:
  - `cartes/index.js` : `cadre(c, {copie, titre})` (titre de remplacement ; pour une carte sans cadre, un
    `<h2 class="tuile-titre">` au-dessus du corps quand le titre n'est pas vide) ; `afficherTuiles(conteneur, tuiles,
    ctx)` : un `<div class="tuile" data-tuile="{id}" data-carte="{type}" style="--w:{w};--h:{h}">` par tuile, enfant
    direct de `conteneur`, contenant le cadre de la carte ; chaque carte reçoit `{...ctx, copie, tuile, reglages,
    titre, regler()}` ; type inconnu du registre : sauté ; erreur d'une carte : dans son cadre.
  - Page : en-tête `#tb-modifier` ; en édition `#tb-ajouter` (« Ajouter une tuile »), `#tb-origine`, `#tb-terminer`,
    `#tb-compte` (« n tuiles ») ; grille `#tb-cartes.tuile-grille` ; barre `.tuile-outils[role=toolbar]` avec
    `[data-outil=avant|apres|largeur-|largeur+|hauteur-|hauteur+|regler|retirer]`, valeurs affichées « 50 % » et
    « Auto » / « 3 » ; libellés `aria-label` : « Déplacer avant », « Déplacer après », « Largeur : moins »,
    « Largeur : plus », « Hauteur : moins », « Hauteur : plus », « Régler la tuile « {titre} » », « Retirer la tuile
    « {titre} » » ; boutons désactivés aux bornes. Glisser-déposer (ordinateur) : avant / après selon la moitié de la
    tuile visée. Dialogues `#tb-catalogue` (sections par page, puis « Tuiles libres » ; `[data-ajouter=type]`) et
    `#tb-reglage` (formulaire tiré de `type.reglages` : `input[name=titre]` avec le titre de la carte en indication,
    puis les réglages ; `.msg` pour l'erreur du serveur ; « Annuler », « Enregistrer »). Réglage `chiffres` : une
    ligne par chiffre, `input[type=checkbox][name=chiffre][value=…]` et ↑ ↓.
  - CSS : `.tuile-grille` 12 colonnes, `grid-auto-rows: auto`, `align-items: start` ; `.tuile` `grid-column: span
    var(--w)` ; `h > 0` : `height: calc(var(--h) * 120px + (var(--h) - 1) * var(--gap))`, `overflow: auto` ; de 701 à
    1100 px : `w ≤ 6` → 6 colonnes, sinon 12 ; ≤ 700 px : 12.

- [ ] **Step 1: Write the failing tests** (`tests/e2e/test_pages_lot9.py` ; réécrire dans `test_pages_lot7.py`
  `test_monter_descendre_retirer`, `test_catalogue_sans_doublon` (devient « une carte peut être posée deux fois »),
  `_ajouter`, `_definir_vue` pour la forme v2 ; les autres tests du lot 7 restent tels quels)

```python
def test_vue_0_8_reprise_a_l_identique(ouvrir):     # préférence liste ["rythme","douze-mois","rapprochement"] →
                                                    # mêmes cartes, largeurs calculées 100 %, 66 %, 33 % de la grille
def test_largeurs_par_defaut_identiques(ouvrir):    # pour chaque type carte de /api/tableau-de-bord/cartes : largeur
                                                    # Python == {pleine:12, "deux-tiers":8, moitie:6, tiers:4}[largeur JS]
def test_barre_d_outils(ouvrir):                    # avant/après, largeur 100 → 75 → 66 %, hauteur Auto → 1 → 2,
                                                    # retirer ; chaque clic relu dans /api/tableau-de-bord/cartes
def test_hauteur_fixe_fait_defiler(ouvrir):         # « Les douze mois » à 2 rangées : hauteur = 2*120 + écart,
                                                    # scrollHeight > clientHeight
def test_glisser_deposer(ouvrir):
def test_titre_et_chiffres_des_indicateurs(ouvrir): # titre « Mon année », 3 chiffres dans l'ordre solde, revenus,
                                                    # depenses → 3 .tb-tuile dans cet ordre ; la page n'a pas changé ailleurs
def test_meme_carte_deux_fois(ouvrir):
def test_edition_au_telephone(ouvrir):              # 375 px : pas de débordement, barre utilisable, dialogue lisible
```

- [ ] **Step 2: Run** `uv run pytest tests/e2e/test_pages_lot9.py tests/e2e/test_pages_lot7.py -q` — Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `uv run pytest tests/e2e -q` — Expected: PASS (toutes les pages).
- [ ] **Step 5: Commit** « Tableau de bord : tuiles réglables (largeur, hauteur, titre), glisser-déposer, roue crantée ».

### Task 6: Les tuiles Courbe et Chiffre

**Files:**
- Create: `pecule/static/js/cartes/libres.js`
- Modify: `pecule/static/js/pages/tableau-de-bord.js` (import, réglages `elements` / `element` dans le dialogue,
  ouverture du dialogue à l'ajout d'une tuile libre), `pecule/static/css/app.css`, `tests/e2e/test_pages_lot9.py`

**Interfaces:**
- Consumes: `/api/tuiles/elements`, `/api/tuiles/serie`, `/api/tuiles/chiffre` ; `graphiques.js` (`palette`, `base`,
  `axeEuros`, `axeCategories`, `bulleEuros`, `barres`, `courbe`, `monter`) ; `format.plier`, `euros`.
- Produces:
  - Cartes `courbe` et `chiffre` enregistrées dans le registre (page `tableau-de-bord`, largeur `moitie` / `tiers`
    pour l'affichage hors tuile ; elles ne sont pas dans `vues.CARTES`).
  - `choisirElement(parent: HTMLElement) -> Promise<dict | null>` : dialogue `#tb-element` avec recherche
    (`input[type=search]`, insensible aux accents), groupes Ensemble, Catégories, Sous-catégories, Charges, Livrets,
    puis « Libellé contenant… » (`input[name=texte]` + « Utiliser ce texte »). Chaque choix `[data-element]` porte
    l'élément en JSON.
  - Courbe : `.tl-graphique` (ECharts, un axe en euros, couleurs `--serie-1…5` dans l'ordre des éléments, barres
    groupées), `.tl-legende` dès deux éléments, `details.tl-chiffres` « Voir les chiffres » (tableau périodes ×
    éléments), titre automatique (« A », « A et B », « n éléments »), bulle au survol / toucher. Élément introuvable :
    `.msg` « Élément introuvable : {libellé} » avec un bouton « Régler la tuile » (`ctx.regler()`), les autres
    éléments dessinés ; aucun élément dessinable : seulement les messages.
  - Chiffre : `.tl-valeur` (le total), `.tl-ecart` (« ▲ +8 % sur un an, en hausse » / « ▼ −3 % sur un an, en baisse »
    / « pas de comparaison »), `.tl-periode` (« du 1er au 10 juin » / « juin 2026 »…).
  - Ajout d'une tuile libre : le dialogue de réglage s'ouvre ; « Annuler » n'ajoute rien.

- [ ] **Step 1: Write the failing tests** (sur la démo ; choisir une catégorie et une sous-catégorie présentes dans
  `/api/tuiles/elements`)

```python
def test_ajouter_une_courbe(ouvrir):            # catégorie + sous-catégorie, barres par mois : 2 séries de 12 valeurs,
                                                # légende 2 entrées, titre « A et B », valeurs = /api/tuiles/serie
def test_courbe_libelle_contenant(ouvrir):      # « Libellé contenant… » : le texte saisi devient un élément
def test_ajout_annule(ouvrir):                  # Annuler le dialogue d'une nouvelle Courbe : rien n'est ajouté
def test_ajouter_un_chiffre(ouvrir):            # .tl-valeur = euros(/api/tuiles/chiffre.valeur), écart en mots
def test_tuile_element_introuvable(ouvrir):     # composition v2 posée par l'API avec une catégorie « Disparue » et une
                                                # présente : message + bouton, l'autre série dessinée
def test_reglage_tuile_libre_telephone(ouvrir): # 375 px : choix d'un élément, pas de débordement
```

- [ ] **Step 2: Run** `uv run pytest tests/e2e/test_pages_lot9.py -q -k "courbe or chiffre or introuvable or libre or annule"`
  — Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `uv run pytest tests/e2e -q` — Expected: PASS ; captures (ordinateur et 375 px, clair et sombre)
  regardées.
- [ ] **Step 5: Commit** « Tuiles libres : Courbe ou barres et Chiffre, sur une catégorie, une dépense ou un livret ».

### Task 7: Version 0.9.0

**Files:**
- Modify: `pyproject.toml`, `pecule/__init__.py`, `uv.lock` (version), `CHANGELOG.md`, `README.md` (« neuf lots »),
  `pecule/static/js/pages/aide.js` (entrées « Composer son Tableau de bord » mise à jour, « Les tuiles Courbe et
  Chiffre », « Changer l'apparence »), `tests/e2e/test_parcours.py`, tests de notes de version s'il y en a

- [ ] **Step 1:** adapter les tests de version / parcours à 0.9.0 et aux nouvelles entrées d'aide — Expected: FAIL.
- [ ] **Step 2:** mettre à jour version, CHANGELOG (ce que le lot apporte, en mots simples), README, Aide.
- [ ] **Step 3: Run** la suite complète `uv run pytest -q` — Expected: PASS.
- [ ] **Step 4: Commit** « Lot 9 : Aide, notes de version et version 0.9.0 ».
