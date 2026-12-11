# Pécule — lot 7 (À ma façon : composer son Tableau de bord, palettes de couleurs) : plan de construction

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** livrer Pécule 0.7.0 : « Modifier la vue » du Tableau de bord, qui le compose à partir d'un catalogue de 21
cartes (les siennes et des copies de cartes d'autres pages, qui restent dans leur page), et cinq palettes de couleurs
et six accents vérifiés, au choix de chaque personne.

**Architecture:** côté navigateur, un **registre de cartes** (`pecule/static/js/cartes/`) : chaque carte sait charger
ses données et se dessiner dans un élément ; sa page d'origine et le Tableau de bord appellent la même fonction. Côté
serveur, le catalogue des identifiants (`pecule/vues.py`) valide la préférence `tableau_de_bord` de chaque personne.
Les palettes ont une source unique en Python (`pecule/palettes.py`), vérifiée par un test et transformée en
`pecule/static/css/palettes.css` par un script ; un attribut `data-palette` / `data-accent` sur `<html>` les applique.

**Tech Stack:** inchangée (Python ≥ 3.12, FastAPI, SQLite, JavaScript sans framework, ECharts embarqué, pytest,
Playwright). Aucune dépendance nouvelle.

**Spec:** `docs/superpowers/specs/2026-12-11-pecule-lot7-design.md` ; le design général
`docs/superpowers/specs/2026-12-04-pecule-design.md` pour tout ce qui ne change pas.

## Global Constraints

- Interface **en français**, tutoiement ; aucune ressource chargée depuis internet ; chaque page lisible à **375 px**
  sans débordement horizontal.
- Règles dataviz : un seul axe des valeurs ; teintes `--serie-1` à `--serie-5` dans l'ordre fixe ; légende HTML dès
  deux séries ; clair et sombre ; un état jamais signalé par la couleur seule.
- **Une copie dessine avec le même code que l'original** : aucune carte n'est dupliquée en HTML ou en calcul ; la page
  d'origine garde son aspect et ses identifiants d'éléments (les tests existants des pages doivent rester verts sans
  changement).
- Deux personnes, mêmes droits ; préférences par personne, modifiables depuis le téléphone.
- Les couleurs d'état (`--good`, `--bad`, `--warn`), `--revenu` / `--depense`, fonds et textes ne changent pas avec la
  palette.
- **Aucune donnée personnelle dans le dépôt** : `uv run --quiet python scripts/verifier_donnees.py` avant **chaque**
  commit, messages relus contre `.pecule-interdits.txt` ; jeux d'essai inventés.
- Commits en français, terminés par les lignes d'attribution de la session.

## Review Focus

1. **Une carte retirée ou renommée par une mise à jour** dans la vue enregistrée d'une personne : ignorée, le reste
   s'affiche ; une vue devenue vide montre la vue d'origine. → `test_lire_ignore_les_cartes_inconnues` (tâche 3),
   `test_vue_avec_carte_disparue` (tâche 7).
2. **Une carte dont l'API échoue** : son cadre dit l'erreur, les autres s'affichent. → `test_une_carte_en_erreur_n_empeche_pas_les_autres`
   (tâche 7).
3. **La copie et l'original divergent** (année, mois, montants) : mêmes textes. → `test_copie_identique_a_l_original`
   (tâche 7).
4. **Palette choisie puis passage en sombre** (ou thème automatique la nuit) : ce sont les teintes sombres de la
   palette. → `test_palette_en_sombre` (tâche 2).
5. **Deux personnes** : la vue et la palette de l'une ne touchent pas l'autre. → `test_vue_par_personne` (tâche 3),
   `test_palette_par_personne` (tâche 2).

## Structure des fichiers

```
pecule/palettes.py                  palettes et accents (source unique), vérification, CSS
scripts/generer_palettes.py         écrit pecule/static/css/palettes.css
pecule/static/css/palettes.css      généré, lié dans index.html après app.css
pecule/vues.py                      catalogue des cartes (identifiants), vue d'origine, validation
pecule/static/js/cartes/            index.js (registre, contexte) ; tableau-de-bord.js, graphiques.js, budget.js,
                                    charges.js, tendances.js, bilan.js, epargne.js, prevision.js (les cartes)
pecule/static/js/pages/*.js         les pages d'origine utilisent le registre ; tableau-de-bord.js compose la vue
tests/test_palettes.py, tests/test_vues.py, tests/e2e/test_pages_lot7.py
```

---

### Task 1: Palettes — source unique, vérification, CSS

**Files:**
- Create: `pecule/palettes.py`, `scripts/generer_palettes.py`, `pecule/static/css/palettes.css`, `tests/test_palettes.py`
- Modify: `pecule/static/index.html` (lien vers `palettes.css` après `app.css`)

**Interfaces:**
- Produces: `PALETTES: dict[str, dict]` — clés `pecule`, `ocean`, `foret`, `crepuscule`, `contraste` →
  `{"libelle": str, "clair": [5 hex], "sombre": [5 hex]}` ; `pecule` reprend exactement les valeurs d'`app.css`
  (clair `#257de0 #f47230 #00b894 #f2a600 #ee7fac`, sombre `#338ced #e76624 #00a888 #d28e05 #e24d8b`).
- Produces: `ACCENTS: dict[str, dict]` — `or`, `bleu`, `vert`, `violet`, `rose`, `orange` →
  `{"libelle": str, "clair": (accent, ink), "sombre": (accent, ink)}` ; `or` = clair `("#b8860b", "#ffffff")`, sombre
  `("#d4a72c", "#13120f")`. Libellés : « Pécule », « Océan », « Forêt », « Crépuscule », « Contraste élevé » ; « Or »,
  « Bleu », « Vert », « Violet », « Rose », « Orange ».
- Produces: `SURFACES = {"clair": "#fdfcfa", "sombre": "#1c1a16"}` ;
  `contraste(a: str, b: str) -> float` (WCAG 2) ; `ecart(a: str, b: str, vision: str = "normale") -> float`
  (distance OKLab × 100 ; `vision` ∈ `normale`, `protan`, `deutan`, `tritan`, simulation de Machado, Oliveira et
  Fernandes 2009 à sévérité 1,0, en RVB linéaire) ; `verifier_palette(nom: str) -> list[str]` et
  `verifier_accent(nom: str) -> list[str]` (la liste des problèmes, vide si tout passe) ; `css() -> str`.
  - Règles d'une palette, pour `clair` puis `sombre` : clarté OKLCH dans [0,43 ; 0,78] (clair) ou [0,48 ; 0,70]
    (sombre) ; chroma OKLCH ≥ 0,10 ; pour chaque paire voisine (1-2, 2-3, 3-4, 4-5) : `ecart` ≥ 8 en `protan` et en
    `deutan`, ≥ 15 en `normale` ; pour `contraste` seulement : chaque teinte ≥ 3 avec la surface.
  - Règles d'un accent, en clair et en sombre : `contraste(accent, surface) ≥ 3` et `contraste(ink, accent) ≥ 3`.
  - `css()` : pour chaque palette autre que `pecule`, `:root[data-palette="x"]` (clair), puis la version sombre sous
    `@media (prefers-color-scheme: dark) { :root[data-palette="x"]:where(:not([data-theme="light"])) {…} }` et
    `:root[data-palette="x"][data-theme="dark"]` — la même mécanique que le thème sombre d'`app.css` ; de même
    `data-accent` pour `--accent` et `--accent-ink`. Un commentaire d'en-tête dit que le fichier est généré.
- Produces: `scripts/generer_palettes.py` écrit `css()` dans `pecule/static/css/palettes.css`.

- [ ] **Step 1: Tests** (`tests/test_palettes.py`) :
  `test_ecart_et_contraste_de_reference` — valeurs du validateur dataviz de référence, à 0,2 près :
  `ecart("#f2a600", "#00b894", "protan") ≈ 11.8`, `ecart("#ee7fac", "#f2a600") ≈ 20.5`,
  `ecart("#d28e05", "#00a888", "protan") ≈ 11.1`, et `contraste("#f2a600", "#fdfcfa") ≈ 2.0` (à 0,05 près) ;
  `test_chaque_palette_passe` (paramétré sur `PALETTES` : `verifier_palette(nom) == []`) ;
  `test_chaque_accent_passe` ; `test_contraste_eleve_au_moins_3` (chaque teinte de `contraste`, clair et sombre,
  ≥ 3) ; `test_palette_pecule_egale_app_css` (les valeurs de `pecule` et de `or` relues dans `app.css`) ;
  `test_une_mauvaise_palette_echoue` (une palette de cinq fois la même teinte, injectée par `monkeypatch` : au moins
  un problème « protan » et un « normale ») ; `test_css_a_jour` (`css()` == contenu de `palettes.css`).
- [ ] **Step 2:** `uv run --quiet pytest -q tests/test_palettes.py` → FAIL (module absent).
- [ ] **Step 3: Écrire** `palettes.py` (choisir les teintes des quatre nouvelles palettes et des cinq nouveaux accents
  jusqu'à ce que la vérification passe), le script, générer `palettes.css`, le lier dans `index.html`.
- [ ] **Step 4:** même commande → PASS.
- [ ] **Step 5: Commit** `git commit -m "Palettes : cinq palettes et six accents vérifiés"`.

---

### Task 2: Palettes — préférence, application, Réglages → Affichage

**Files:**
- Modify: `pecule/web/api_personnes.py` (`PREFERENCES`), `pecule/static/index.html` (script de démarrage),
  `pecule/static/js/app.js` (`appliquerPreferences`), `pecule/static/js/pages/reglages.js` (`affichage`),
  `pecule/static/css/app.css`, `tests/web/test_coquille.py`, `tests/e2e/test_pages_lot7.py` (créé)

**Interfaces:**
- Consumes: `palettes.PALETTES`, `palettes.ACCENTS` (tâche 1).
- Produces: préférences `palette` ∈ `PALETTES` et `accent` ∈ `ACCENTS`, refusées sinon (400, message existant).
  `appliquerPreferences` pose `data-palette` et `data-accent` sur `<html>` (aucun attribut pour `pecule` et `or`) et
  les garde dans `localStorage` (`pecule-palette`, `pecule-accent`), relus par le script de démarrage d'`index.html`
  avant le premier dessin, comme `pecule-theme`. Les graphiques relisent leurs couleurs au dessin (`G.palette()`) :
  après un changement, la page est redessinée.
- Produces: Réglages → Affichage : sections « Palette » (`#st-palettes`, un bouton par palette : nom et cinq pastilles,
  `aria-pressed`) et « Couleur d'accentuation » (`#st-accents`, une pastille et son nom).

- [ ] **Step 1: Tests** : (`tests/web/test_coquille.py`) `test_palette_et_accent_en_preference` (`ocean` et `rose`
  acceptés et relus dans `/api/moi` ; `fluo` refusé en 400) ; `test_palette_par_personne` (Personne B garde la
  palette par défaut quand Personne A choisit `foret`). (`tests/e2e/test_pages_lot7.py`) `test_choisir_une_palette`
  (Réglages → Affichage, « Océan » : `getComputedStyle(document.documentElement).getPropertyValue("--serie-1")` vaut
  la première teinte claire d'`ocean` ; après rechargement, toujours ; « Rose » change `--accent`) ;
  `test_palette_en_sombre` (thème sombre choisi : la première teinte sombre d'`ocean`) ;
  `test_reglages_affichage_telephone` (375 px, pas de débordement).
- [ ] **Step 2:** `uv run --quiet pytest -q tests/web/test_coquille.py tests/e2e/test_pages_lot7.py` → FAIL.
- [ ] **Step 3: Écrire** les préférences, l'application, les deux sections.
- [ ] **Step 4:** même commande → PASS ; captures regardées (chaque palette, clair et sombre, sur Graphiques).
- [ ] **Step 5: Commit** `git commit -m "Réglages : choisir sa palette et sa couleur d'accentuation"`.

---

### Task 3: Le catalogue des cartes et la préférence `tableau_de_bord`

**Files:**
- Create: `pecule/vues.py`, `tests/test_vues.py`
- Modify: `pecule/web/api_personnes.py` (préférence `tableau_de_bord`), `pecule/web/api_tableau_de_bord.py`
  (`GET /api/tableau-de-bord/cartes`), `tests/web/test_coquille.py`

**Interfaces:**
- Produces: `CARTES: dict[str, str]` — identifiant → page d'origine, dans cet ordre :
  `reste-a-vivre`, `indicateurs`, `douze-mois`, `rapprochement`, `flux-compte`, `excedent`, `socle-charges`,
  `projection` (page `tableau-de-bord`) ; `rythme`, `postes-lourds`, `revenus-au-solde`, `fixe-variable`
  (`graphiques`) ; `schema-flux` (`budget`) ; `calendrier`, `charges-lourdes` (`charges`) ; `regle-5030`,
  `moyenne-mobile` (`tendances`) ; `analyse-claude`, `ce-qui-a-bouge` (`bilan`) ; `patrimoine` (`epargne`) ;
  `solde-cumule` (`prevision`). `VUE_ORIGINE` = les huit premières, dans cet ordre. `MAX_CARTES = 30`.
- Produces: `valider(liste) -> list[str]` (liste de chaînes, sans doublon, toutes dans `CARTES`, au plus 30 ; sinon
  `ValueError` « Carte inconnue : x. », « La carte x est en double. », « 30 cartes au plus. ») ;
  `lire(valeur: str | None) -> list[str]` (JSON d'une liste ; illisible, absente ou vide après avoir écarté les
  identifiants inconnus → `VUE_ORIGINE`).
- Produces: `POST /api/preferences` avec `cle = "tableau_de_bord"` : `valeur` est le JSON d'une liste, passée par
  `valider` puis enregistrée telle quelle (JSON compact) ; `valeur = null` efface (retour à la vue d'origine).
  `GET /api/tableau-de-bord/cartes` → `{"cartes": [{"id", "page"}], "origine": VUE_ORIGINE, "vue": lire(préférence)}`.

- [ ] **Step 1: Tests** : (`tests/test_vues.py`) `test_catalogue` (21 cartes, les huit premières = `VUE_ORIGINE`) ;
  `test_valider` (ordre gardé) ; `test_valider_refuse` (inconnue, doublon, 31 cartes, pas une liste) ;
  `test_lire_ignore_les_cartes_inconnues` (`'["rythme","disparue","calendrier"]'` → `["rythme", "calendrier"]`) ;
  `test_lire_vide_ou_illisible` (`None`, `"[]"`, `'["disparue"]'`, `"{"` → `VUE_ORIGINE`). (`tests/web/test_coquille.py`)
  `test_vue_par_personne` (A enregistre `["rythme", "reste-a-vivre"]`, `GET /api/tableau-de-bord/cartes` la rend pour
  A ; B a `VUE_ORIGINE`) ; `test_vue_refusee_400` ; `test_vue_effacee` (`null` → `VUE_ORIGINE`).
- [ ] **Step 2:** `uv run --quiet pytest -q tests/test_vues.py tests/web/test_coquille.py` → FAIL.
- [ ] **Step 3: Écrire** `vues.py`, la préférence, la route.
- [ ] **Step 4:** même commande → PASS.
- [ ] **Step 5: Commit** `git commit -m "Tableau de bord : le catalogue des cartes et la vue de chaque personne"`.

---

### Task 4: Le registre de cartes et les huit cartes du Tableau de bord

**Files:**
- Create: `pecule/static/js/cartes/index.js`, `pecule/static/js/cartes/tableau-de-bord.js`
- Modify: `pecule/static/js/pages/tableau-de-bord.js`, `pecule/static/css/app.css`

**Interfaces:**
- Produces (`cartes/index.js`) :
  - `enregistrer(carte)` ; `carte(id) -> Carte | undefined` ; `cartesDe(page) -> Carte[]` (ordre d'enregistrement) ;
  - `Carte = { id, titre, page, large: boolean, afficher(corps: HTMLElement, ctx: Contexte): Promise<void> }` — dessine
    tout le contenu sous le titre (« Comment lire », légende, graphique, tableau, actions) dans `corps` ; tous ses
    sélecteurs partent de `corps` ; ses écouteurs sont posés sur `corps` ou ses enfants ;
  - `contexte({ annee, copie, recharger }) -> Contexte` = `{ annee, copie: boolean, charger(url): Promise<any>,
    recharger(): Promise<void> }` : `charger` garde la réponse d'une même adresse pour tout l'affichage (une seule
    requête pour les huit cartes du Tableau de bord) ;
  - `cadre(carte, { copie }) -> string` : `<section class="card tb-carte carte-cadre" data-carte="{id}">` (classe
    `carte-large` si `large`), `<h2>{titre}</h2>`, `<div class="carte-corps"></div>`, et pour une copie un pied
    `<a class="carte-origine" href="#/{page}">Ouvrir dans {nom de la page}</a>` ;
  - `afficherCartes(conteneur: HTMLElement, ids: string[], ctx) -> Promise<void>` : un cadre par carte connue (un
    identifiant inconnu est sauté), puis chaque `afficher` ; une carte qui lève une erreur affiche
    `<p class="msg">Cette carte n'a pas pu s'afficher : {message}</p>` dans son corps, sans arrêter les autres.
- Produces (`cartes/tableau-de-bord.js`) : les huit cartes du Tableau de bord, identifiants de la tâche 3, chacune à
  partir de `ctx.charger("/api/tableau-de-bord?annee=…")` ; les éléments gardent leurs identifiants actuels
  (`#tb-reste`, `#tb-g-flux`, `#tb-projection`…). Les cartes « Revenus, dépenses et solde du compte », « Excédent ou
  déficit », « Dépenses et socle » sont en demi-largeur ; les autres pleines.
- Produces: `pages/tableau-de-bord.js` affiche `VUE_ORIGINE` (lue dans `moi.preferences.tableau_de_bord`, même règle
  que `vues.lire`) par `afficherCartes` dans une grille `.carte-grille` (deux colonnes sur PC pour les demi-largeurs,
  une sur téléphone).

- [ ] **Step 1: Test** (`tests/e2e/test_pages_lot7.py`) : `test_vue_d_origine_inchangee` (sans préférence : les
  `section[data-carte]` dans l'ordre de `VUE_ORIGINE` ; une seule requête `/api/tableau-de-bord` pendant l'affichage,
  comptée par `page.on("request")`).
- [ ] **Step 2:** `uv run --quiet pytest -q tests/e2e/test_pages_lot7.py -k origine` → FAIL.
- [ ] **Step 3: Écrire** le registre, les huit cartes, la page.
- [ ] **Step 4:** même commande, puis `uv run --quiet pytest -q tests/e2e/test_pages_lot2.py tests/e2e/test_pages_lot6.py
  tests/e2e/test_parcours.py` → PASS (les tests du Tableau de bord et du reste à vivre, inchangés).
- [ ] **Step 5: Commit** `git commit -m "Cartes : le registre, et le Tableau de bord en cartes"`.

---

### Task 5: Les cartes de Graphiques et de Budget

**Files:**
- Create: `pecule/static/js/cartes/graphiques.js`, `pecule/static/js/cartes/budget.js`
- Modify: `pecule/static/js/pages/graphiques.js`, `pecule/static/js/pages/budget.js`

**Interfaces:**
- Consumes: le registre (tâche 4).
- Produces: cartes `rythme`, `postes-lourds`, `revenus-au-solde`, `fixe-variable` (données
  `/api/graphiques?annee=`) et `schema-flux` (données de la page Budget, même adresse qu'aujourd'hui). Les pages
  Graphiques et Budget dessinent ces cartes par le registre (`afficherCartes` avec `copie: false`) et le reste comme
  aujourd'hui ; leur aspect et leurs identifiants d'éléments ne changent pas.

- [ ] **Step 1: Test** : `test_cartes_graphiques_et_budget_enregistrees` (sur la page Graphiques, puis Budget :
  chaque `section[data-carte]` attendue est là, son graphique dessiné, sans lien « Ouvrir dans » puisque ce n'est pas
  une copie).
- [ ] **Step 2:** `uv run --quiet pytest -q tests/e2e/test_pages_lot7.py -k graphiques_et_budget` → FAIL.
- [ ] **Step 3: Écrire** les cartes et adapter les deux pages.
- [ ] **Step 4:** même commande, puis `uv run --quiet pytest -q tests/e2e/test_pages_lot3.py` → PASS.
- [ ] **Step 5: Commit** `git commit -m "Cartes : Graphiques et Budget"`.

---

### Task 6: Les cartes de Charges, Tendances, Bilan, Épargne et Prévision

**Files:**
- Create: `pecule/static/js/cartes/{charges,tendances,bilan,epargne,prevision}.js`
- Modify: `pecule/static/js/pages/{charges,tendances,bilan,epargne,prevision}.js`

**Interfaces:**
- Consumes: le registre (tâche 4).
- Produces: cartes `calendrier`, `charges-lourdes` ; `regle-5030`, `moyenne-mobile` ; `analyse-claude`,
  `ce-qui-a-bouge` ; `patrimoine` ; `solde-cumule`. Règles propres :
  - `calendrier` : dans sa page, la flèche met `?mois=` dans l'adresse (comme aujourd'hui) ; en copie
    (`ctx.copie`), elle change de mois **dans la carte** sans toucher l'adresse ; sans `?mois=`, le mois du jour ;
  - `analyse-claude` et `ce-qui-a-bouge` : dans le Bilan, le mois de la page ; en copie, le mois par défaut de
    `/api/bilan` (le dernier mois complet), nommé dans la carte (« Novembre 2026 ») ; « Supprimer l'analyse »
    redessine par `ctx.recharger` ;
  - `patrimoine` : la saisie des biens et dettes marche aussi depuis la copie ;
  - les pages d'origine gardent leur aspect et leurs identifiants.

- [ ] **Step 1: Test** : `test_cartes_des_autres_pages_enregistrees` (sur chacune des cinq pages, les cartes attendues
  sont là et dessinées).
- [ ] **Step 2:** `uv run --quiet pytest -q tests/e2e/test_pages_lot7.py -k autres_pages` → FAIL.
- [ ] **Step 3: Écrire** les cartes et adapter les cinq pages.
- [ ] **Step 4:** même commande, puis `uv run --quiet pytest -q tests/e2e` → PASS.
- [ ] **Step 5: Commit** `git commit -m "Cartes : Charges, Tendances, Bilan, Épargne et Prévision"`.

---

### Task 7: « Modifier la vue »

**Files:**
- Modify: `pecule/static/js/pages/tableau-de-bord.js`, `pecule/static/css/app.css`, `tests/e2e/test_pages_lot7.py`

**Interfaces:**
- Consumes: `afficherCartes`, `cadre`, `carte`, `cartesDe` (tâche 4) ; `GET /api/tableau-de-bord/cartes` et la
  préférence `tableau_de_bord` (tâche 3).
- Produces: bouton `#tb-modifier` « Modifier la vue » dans l'en-tête. En mode modification (`.tb-edition` sur
  l'enveloppe de la page) : sur chaque cadre, `[data-action=monter|descendre|retirer]` (icône et texte accessible ;
  pas de « monter » sur la première, pas de « descendre » sur la dernière) ; `#tb-ajouter` « Ajouter une carte » ouvre
  `<dialog id="tb-catalogue">` : les cartes groupées par page d'origine (titre de la page, puis un bouton par carte ;
  une carte présente est marquée « déjà sur le Tableau de bord » et désactivée) ; une carte ajoutée va en bas ;
  `#tb-origine` « Revenir à la vue d'origine » (confirmation, préférence effacée) ; `#tb-terminer` « Terminer ».
  Chaque changement enregistre aussitôt la liste par `POST /api/preferences` et redessine.

- [ ] **Step 1: Tests** : `test_ajouter_les_cartes_preferees` (ajouter `rythme`, `postes-lourds`, `calendrier`,
  `analyse-claude`, `schema-flux` : elles sont en bas, dans cet ordre, dessinées, avec « Ouvrir dans … » ; après
  rechargement, toujours là ; elles sont toujours dans leur page d'origine) ; `test_monter_descendre_retirer` ;
  `test_revenir_a_la_vue_d_origine` ; `test_catalogue_sans_doublon` (une carte présente est désactivée) ;
  `test_copie_identique_a_l_original` (le texte de `postes-lourds` et de `calendrier` en copie et dans leur page,
  même année et même mois, sont identiques, hors lien « Ouvrir dans ») ; `test_calendrier_copie_ne_change_pas_l_adresse` ;
  `test_une_carte_en_erreur_n_empeche_pas_les_autres` (`page.route` fait échouer `/api/graphiques` : la carte
  `rythme` dit « Cette carte n'a pas pu s'afficher », les autres sont dessinées) ; `test_vue_avec_carte_disparue`
  (préférence posée par l'API… puis réécrite en base avec un identifiant inconnu : la page s'affiche sans erreur) ;
  `test_vue_composee_au_telephone` (375 px, pas de débordement, boutons utilisables).
- [ ] **Step 2:** `uv run --quiet pytest -q tests/e2e/test_pages_lot7.py` → FAIL.
- [ ] **Step 3: Écrire** le mode modification et le catalogue.
- [ ] **Step 4:** même commande → PASS ; captures regardées (vue composée, mode modification, catalogue, clair, sombre,
  375 px).
- [ ] **Step 5: Commit** `git commit -m "Tableau de bord : « Modifier la vue »"`.

---

### Task 8: Aide, parcours, version 0.7.0

**Files:**
- Modify: `pecule/static/js/pages/aide.js`, `tests/e2e/test_parcours.py`, `pyproject.toml`, `pecule/__init__.py`,
  `uv.lock`, `CHANGELOG.md`, `README.md`

**Interfaces:**
- Produces: fiche d'Aide « Composer ton Tableau de bord » (« Modifier la vue », ajouter, monter, descendre, retirer,
  « Revenir à la vue d'origine » ; une copie suit sa page) placée après « Le tableau de bord » ; la fiche des réglages
  d'affichage (ou l'introduction de Réglages → Affichage) mentionne palettes et accents ; README : le lot 7 dans la
  liste « livré » ; CHANGELOG 0.7.0 (date du jour).

- [ ] **Step 1: Test** : parcours, étape « à ma façon » : ajouter `rythme` au Tableau de bord puis choisir la palette
  « Forêt » ; l'Aide contient la fiche « Composer ton Tableau de bord ».
- [ ] **Step 2:** `uv run --quiet pytest -q tests/e2e/test_parcours.py` → FAIL.
- [ ] **Step 3: Écrire** l'Aide, la version, le CHANGELOG, le README.
- [ ] **Step 4:** suite complète `uv run --quiet pytest -q` → PASS ; `uv run --quiet ruff check` sur les fichiers
  modifiés (aucun nouveau constat hors B008 et DTZ, conventions du dépôt) ; `uv run --quiet python
  scripts/verifier_donnees.py` → OK.
- [ ] **Step 5: Commit** `git commit -m "Lot 7 : Aide et version 0.7.0"`.
