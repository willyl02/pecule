# Pécule — lot 8 (Lire les PDF : factures d'eau et d'électricité, avis d'impôts, échéancier déchets) : plan de construction

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** livrer Pécule 0.8.0 : déposer une facture ou un avis en PDF, que Pécule reconnaît et dont il pré-remplit le
formulaire existant, à vérifier et confirmer avant d'enregistrer ; le PDF n'est gardé nulle part.

**Architecture:** un paquet `pecule/pdf/` : extraction du texte par **pypdf** (en mémoire), outils de lecture
insensibles aux espaces, cinq lecteurs (un par type de document) qui rendent des **saisies** dont les champs sont
exactement ceux des routes d'enregistrement existantes. Une route `POST /api/documents/lire` lit, sans rien écrire ;
le navigateur ouvre le formulaire de la bonne page, pré-rempli. Les routes d'enregistrement acceptent un indicateur
`depuis_pdf` pour noter l'action « lue dans un PDF ».

**Tech Stack:** Python ≥ 3.12, FastAPI, SQLite, JavaScript sans framework, pytest, Playwright ; **pypdf** (nouvelle
dépendance d'exécution, Python pur) ; **fpdf2** (dépendance de développement : fabriquer les PDF inventés des tests).

**Spec:** `docs/superpowers/specs/2026-12-11-pecule-lot8-design.md`.

## Global Constraints

- **Le PDF n'est jamais écrit** (ni disque, ni base, ni journal) ; lu en mémoire, puis oublié. 10 Mo au plus par
  fichier.
- **Rien n'est enregistré sans « Enregistrer »** dans le formulaire existant ; la lecture ne fait aucune écriture.
- **Un champ non trouvé reste vide et signalé**, jamais deviné.
- **Aucune donnée personnelle dans le dépôt** : ni nom de fournisseur ou de marque, ni numéro (client, contrat,
  compteur, facture, puce), ni adresse, ni montant réel. Un lecteur reconnaît un document par ses **libellés de
  structure**, jamais par un nom de marque. Les PDF du foyer se trouvent dans le dossier temporaire de la session
  (`…/scratchpad/factures/`) : ils servent à caler les lecteurs **sur place**, ne sont jamais copiés dans le dépôt, et
  aucun test ne les lit. `uv run --quiet python scripts/verifier_donnees.py` avant **chaque** commit ; messages relus
  contre `.pecule-interdits.txt`.
- Les libellés se reconnaissent **sans tenir compte des espaces** (pypdf en double ou en colle selon le document).
  Nombres au format français : « 1 234,56 », « -64,21 », « 7,16% ».
- Montants en centimes entiers ; taux en fraction (7,16 % → 0,0716).
- Interface en français, tutoiement, 375 px sans débordement ; deux personnes, mêmes droits (lecture et
  enregistrement possibles depuis le téléphone).
- Commits en français, terminés par les lignes d'attribution de la session.

## Review Focus

1. **Un PDF scanné (sans texte), protégé, abîmé ou trop gros** : un message clair, aucune exception. →
   `test_pdf_sans_texte`, `test_pdf_protege`, `test_pdf_illisible` (tâche 1), `test_trop_gros_signale` (tâche 4).
2. **Deux lecteurs qui reconnaissent le même document** : chaque PDF d'essai n'est reconnu que par son lecteur. →
   `test_un_seul_lecteur_par_document` (tâche 3).
3. **Un document déjà enregistré** (même facture, même année d'avis) : le formulaire s'ouvre en modification. →
   `test_facture_deja_enregistree`, `test_avis_deja_enregistre` (tâche 4).
4. **Un montant mal lu** : le total des blocs face au total imprimé est contrôlé dans l'aperçu ; un champ absent est
   vide et listé. → `test_eau_total_incoherent_signale` (tâche 2), `test_champs_manquants_listes` (tâche 2).
5. **Une facture d'électricité qui n'est qu'un avoir** : « rien à enregistrer ». → `test_avoir_rien_a_enregistrer`
   (tâche 2).

## Structure des fichiers

```
pecule/pdf/__init__.py       lire_document(contenu, conn) : extraction, choix du lecteur, doublons
pecule/pdf/texte.py          extraire(contenu) ; erreurs ; outils : motif, montant, taux, date_fr, entier
pecule/pdf/compteurs.py      lecteurs « eau » et « electricite »
pecule/pdf/impots.py         lecteurs « taxe_fonciere », « impot », « dechets »
pecule/web/api_documents.py  POST /api/documents/lire
pecule/static/js/documents.js  lire des PDF, aperçu, passage du résultat à la page qui l'enregistre
tests/pdf/fabrique.py        PDF inventés (fpdf2) qui imitent les mises en page et leurs espaces
tests/pdf/test_*.py, tests/web/test_api_documents.py, tests/e2e/test_pages_lot8.py
```

---

### Task 1: Extraction du texte et outils de lecture

**Files:**
- Create: `pecule/pdf/__init__.py` (vide pour l'instant), `pecule/pdf/texte.py`, `tests/pdf/__init__.py`,
  `tests/pdf/fabrique.py`, `tests/pdf/test_texte.py`
- Modify: `pyproject.toml` (`pypdf` en dépendance ; `fpdf2` dans le groupe `dev`), `uv.lock`

**Interfaces:**
- Produces (`texte.py`) : exceptions `PdfProtege`, `PdfSansTexte`, `PdfIllisible` (héritent de `ValueError`, message
  en français) ; `extraire(contenu: bytes) -> str` (pypdf, `extraction_mode="layout"`, pages jointes par un saut de
  page `\f` ; un PDF chiffré → `PdfProtege` « Ce PDF est protégé : ouvre-le et enregistre-le sans mot de passe. » ;
  moins de 20 caractères visibles → `PdfSansTexte` « Ce PDF ne contient pas de texte (une image scannée ?) : saisis-le
  à la main. » ; toute autre erreur de pypdf → `PdfIllisible` « Ce PDF n'a pas pu être lu. ») ; les avertissements de
  pypdf (texte en biais) sont tus.
- Produces: `motif(libelle: str) -> str` — expression régulière qui trouve `libelle` sans tenir compte des espaces ni
  de la casse (chaque caractère du libellé suivi de `\s*`, les espaces du libellé retirés) ;
  `contient(texte, *libelles) -> bool` (tous présents) ; `apres(texte, libelle, motif_valeur) -> str | None` (la
  première valeur qui suit le libellé sur la même ligne) ;
  `montant(s: str) -> int | None` (« 1 234,56 », « 1234,56 € », « -64,21 », « 287,00€ » → centimes ; « 3 407 » →
  340700) ; `taux(s) -> float | None` (« 7,16% » → 0.0716 ; « 30,00 % » → 0.3) ; `entier(s) -> int | None` ;
  `date_fr(s) -> str | None` (« 09/12/2025 », « 09/12/25 », « 9 décembre 2025 », « 02 DÉC. 2026 », « 1er mars 2026 »
  → ISO).
- Produces (`tests/pdf/fabrique.py`) : `pdf(lignes: list[str], *, pages: int = 1, chiffre: str | None = None,
  image_seule: bool = False) -> bytes` — un PDF inventé, écrit en police à chasse fixe pour garder les colonnes ; les
  lignes gardent leurs espaces doublés ou collés tels quels.

- [ ] **Step 1: Tests** (`tests/pdf/test_texte.py`) : `test_extraire_un_pdf_invente` (le texte rendu contient les
  lignes) ; `test_pdf_sans_texte` ; `test_pdf_protege` ; `test_pdf_illisible` (des octets quelconques) ;
  `test_motif_sans_espaces` (« Total DISTRIBUTION DE L'EAU » trouvé dans « Total DISTRIBUTIONDEL'EAU » et dans
  « Total  DISTRIBUTION  DE  L'EAU ») ; `test_montant` (paramétré sur les exemples ci-dessus, et « abc » → None) ;
  `test_taux` ; `test_date_fr` (paramétré).
- [ ] **Step 2:** `uv run --quiet pytest -q tests/pdf/test_texte.py` → FAIL.
- [ ] **Step 3: Écrire** les dépendances, `texte.py`, la fabrique.
- [ ] **Step 4:** même commande → PASS.
- [ ] **Step 5: Commit** `git commit -m "PDF : extraire le texte et lire les nombres français"`.

---

### Task 2: Les lecteurs de factures d'eau et d'électricité

**Files:**
- Create: `pecule/pdf/compteurs.py`, `tests/pdf/test_compteurs.py`
- Modify: `tests/pdf/fabrique.py` (`FACTURE_EAU`, `FACTURE_ELECTRICITE`, `AVOIR_ELECTRICITE` : les lignes inventées)

**Interfaces:**
- Consumes: `texte.py` (tâche 1).
- Produces: `Lecteur` (dans `pecule/pdf/__init__.py` ou `texte.py`) = un objet avec `type: str`, `titre(texte) -> str`,
  `reconnait(texte) -> bool`, `lire(texte) -> Lecture` ;
  `Lecture = {"saisies": [Saisie], "controles": [str], "rien": str | None}` ;
  `Saisie = {"page": "eau" | "electricite" | "fiscalite", "onglet": str | None, "champs": dict, "manquants": [str]}`.
- Produces: lecteur `eau` : `champs` = `date_facture`, `debut`, `fin`, `index_depart`, `index_fin`, `montants`
  (`eau` = total « distribution de l'eau », `assainissement`, `organismes`, `regularisation` s'il y en a),
  `total_facture`, `mensualite` ; contrôle « Le total des blocs (…) ne tombe pas sur le total imprimé (…). » quand
  l'écart dépasse 1 centime.
- Produces: lecteur `electricite` : `champs` = `date_facture`, `debut` (la première date de période), `fin` (la
  dernière), `index_depart` / `index_fin` = heures creuses (cadran principal, `docs/reference/compteurs.md`),
  `index_depart_2` / `index_fin_2` = heures pleines (premier index de départ, dernier index de fin de chaque cadran),
  `montants` (`abonnement`, `consommation`, `services`, `taxes`, `tva`), `total_facture` (TTC), `mensualite` si
  imprimée ; une facture sans tableau d'index (un avoir, une prime) → `rien` = « Facture d'électricité sans relevé de
  compteur (un avoir ?) : rien à enregistrer. ».
- Les libellés reconnus sont ceux des documents du foyer, **calés sur place** (voir Step 3), et repris dans les PDF
  inventés de la fabrique, avec des montants, dates et index inventés.

- [ ] **Step 1: Tests** (`tests/pdf/test_compteurs.py`) : `test_lire_une_facture_d_eau` (champs attendus du PDF
  inventé, en centimes) ; `test_lire_une_facture_d_electricite` (trois sous-périodes : premier et dernier index de
  chaque cadran) ; `test_avoir_rien_a_enregistrer` ; `test_eau_total_incoherent_signale` ;
  `test_champs_manquants_listes` (une facture d'eau inventée sans mensualité : `mensualite` absent des champs et
  présent dans `manquants`) ; `test_espaces_doubles_ou_colles` (la même facture d'eau, mots collés, lue pareil).
- [ ] **Step 2:** `uv run --quiet pytest -q tests/pdf/test_compteurs.py` → FAIL.
- [ ] **Step 3: Écrire** les deux lecteurs ; puis **les caler sur les vrais documents, sur place** : un script dans le
  dossier temporaire de la session (jamais dans le dépôt) passe les trois factures d'eau et les trois d'électricité
  du foyer dans `lire` et affiche les champs trouvés et manquants ; corriger les libellés jusqu'à ce que chaque
  facture d'eau et les deux factures annuelles d'électricité donnent tous leurs champs, et la « facture
  intermédiaire » `rien`. Reporter dans la fabrique tout libellé nouveau, avec des valeurs inventées.
- [ ] **Step 4:** même commande → PASS.
- [ ] **Step 5: Commit** `git commit -m "PDF : lire les factures d'eau et d'électricité"`.

---

### Task 3: Les lecteurs des avis de taxe foncière et d'impôt, et de l'échéancier déchets

**Files:**
- Create: `pecule/pdf/impots.py`, `tests/pdf/test_impots.py`
- Modify: `pecule/pdf/__init__.py` (`LECTEURS`, dans cet ordre : eau, électricité, taxe foncière, impôt, déchets),
  `tests/pdf/fabrique.py` (`AVIS_TAXE_FONCIERE`, `AVIS_IMPOT`, `ECHEANCIER_DECHETS`)

**Interfaces:**
- Consumes: `texte.py`, `Lecteur` (tâches 1 et 2).
- Produces: lecteur `taxe_fonciere` : une saisie `page = "fiscalite"`, `onglet = "taxe_fonciere"`, `champs` =
  `annee`, `base`, `taux` (clés de `fiscalite.COLLECTIVITES` : `commune`, `interco`, `teom`, `tse`, `gemapi` ; une
  taxe absente de l'avis vaut `None`), `avis` (le montant à payer).
- Produces: lecteur `impot` : une saisie `onglet = "impot"`, `champs` = `annee` (des revenus) et, parmi
  `impot.MONTANTS` et `impot.NOMBRES`, ceux que l'avis imprime (au moins `salaires_1`, `salaires_2`,
  `revenu_imposable`, `revenu_fiscal`, `heures_sup_1`, `heures_sup_2`, `solde`, `taux_marginal`, et, s'ils y sont,
  `parts`, `impot_net`, `bareme`, `decote`, `reduction`, `retenue_source`, `avis_en`).
- Produces: lecteur `dechets` : **deux** saisies `onglet = "locale"` — année de l'échéancier : `annee`, `tarif`,
  `abonnement`, `regularisation` ; année d'avant : `annee`, `levees` = forfait inclus + levées supplémentaires
  facturées (le sens de `docs/reference/fiscalite.md` § 2.2 et 2.3).
- Produces: `LECTEURS: tuple[Lecteur, ...]` et `reconnaitre(texte) -> Lecteur | None` (le premier qui reconnaît).

- [ ] **Step 1: Tests** (`tests/pdf/test_impots.py`) : `test_lire_un_avis_de_taxe_fonciere` ;
  `test_lire_un_avis_d_impot` ; `test_lire_un_echeancier_dechets` (deux saisies, levées = 24 + 9 = 33 sur l'exemple
  inventé) ; `test_un_seul_lecteur_par_document` (chaque PDF inventé des tâches 2 et 3 n'est reconnu que par son
  lecteur) ; `test_document_inconnu` (un PDF inventé quelconque : `reconnaitre` → None).
- [ ] **Step 2:** `uv run --quiet pytest -q tests/pdf` → FAIL.
- [ ] **Step 3: Écrire** les trois lecteurs ; les **caler sur place** sur l'avis d'impôt, l'avis de taxe foncière et
  l'échéancier du foyer, comme à la tâche 2.
- [ ] **Step 4:** même commande → PASS.
- [ ] **Step 5: Commit** `git commit -m "PDF : lire les avis d'impôts et l'échéancier déchets"`.

---

### Task 4: L'API de lecture, les doublons et l'action « lue dans un PDF »

**Files:**
- Create: `pecule/web/api_documents.py`, `tests/web/test_api_documents.py`
- Modify: `pecule/pdf/__init__.py` (`lire_document`), `pecule/web/app.py`, `pecule/web/api_maison.py`,
  `pecule/web/api_fiscalite.py`, `pecule/compteurs.py`, `pecule/fiscalite.py`, `pecule/impot.py`

**Interfaces:**
- Consumes: `extraire`, `reconnaitre`, lecteurs (tâches 1 à 3).
- Produces: `lire_document(contenu: bytes, conn, nom: str) -> dict` →
  `{"fichier": nom, "statut": "pret" | "rien" | "inconnu" | "sans_texte" | "protege" | "illisible", "type": str | None,
  "titre": str, "message": str, "saisies": [Saisie + {"existant": int | None}], "controles": [str]}` ;
  `existant` : l'`id` de la facture du même compteur, même `date_facture` et même `fin` ; ou l'année si la taxe
  foncière, l'avis d'impôt ou l'année déchets existe déjà ; sinon `None`.
- Produces: `POST /api/documents/lire` (multipart `fichiers`, plusieurs) → `{"documents": [...]}` ; un fichier de
  plus de 10 Mo → son document a le statut `trop_gros` et le message « « {nom} » dépasse 10 Mo. » (les autres sont
  lus) ; rien n'est écrit (aucune action notée).
- Produces: les routes d'enregistrement des factures, de la taxe foncière, des déchets et de l'impôt acceptent
  `depuis_pdf: bool = False` ; vrai, le détail de l'action notée finit par « (lue dans un PDF) ».

- [ ] **Step 1: Tests** (`tests/web/test_api_documents.py`) : `test_lire_plusieurs_documents` (une facture d'eau et un
  avis d'impôt inventés : statuts, types, champs) ; `test_lire_n_ecrit_rien` (nombre de factures, d'avis et d'actions
  inchangé) ; `test_facture_deja_enregistree` ; `test_avis_deja_enregistre` ; `test_trop_gros_signale` (le document a le
  statut `trop_gros`) ; `test_inconnu_et_sans_texte` ; `test_enregistrer_depuis_pdf_note_l_action` ;
  `test_lire_depuis_le_telephone`.
- [ ] **Step 2:** `uv run --quiet pytest -q tests/web/test_api_documents.py` → FAIL.
- [ ] **Step 3: Écrire** `lire_document`, la route, l'indicateur `depuis_pdf`.
- [ ] **Step 4:** `uv run --quiet pytest -q tests/web tests/pdf tests/test_compteurs.py tests/test_fiscalite.py
  tests/test_impot.py` → PASS.
- [ ] **Step 5: Commit** `git commit -m "API : lire un PDF sans rien écrire"`.

---

### Task 5: Dans les pages : « Lire un PDF », aperçu, formulaire pré-rempli

**Files:**
- Create: `pecule/static/js/documents.js`, `tests/e2e/test_pages_lot8.py`
- Modify: `pecule/static/js/pages/eau-electricite.js`, `pecule/static/js/pages/fiscalite.js`,
  `pecule/static/js/pages/importer.js`, `pecule/static/css/app.css`

**Interfaces:**
- Consumes: `POST /api/documents/lire`, routes d'enregistrement avec `depuis_pdf` (tâche 4).
- Produces (`documents.js`) : `lirePdf(fichiers: File[]) -> Promise<Document[]>` ; `garder(saisie) -> jeton` et
  `reprendre(jeton) -> saisie | null` (via `sessionStorage`, effacé à la reprise) ; `apercu(documents) -> string`
  (une ligne par fichier : titre ou message, contrôles, bouton « Vérifier et enregistrer » par saisie).
- Produces: bouton « Lire un PDF » (`[data-action=lire-pdf]`, champ fichier caché, `.pdf`, plusieurs) dans Eau,
  Électricité et dans chaque onglet de Fiscalité ; l'aperçu s'affiche dans la page ; « Vérifier et enregistrer » ouvre
  le formulaire de la page (ou va à la bonne page avec `?lecture={jeton}`), pré-rempli (modification si `existant`) :
  chaque champ lu porte la marque « lu dans le PDF » (`.lu-pdf`), chaque champ manquant « à saisir » ; les contrôles
  en tête du formulaire ; l'envoi passe `depuis_pdf: true`.
- Produces: la page Importer accepte les PDF dans sa zone de dépôt : les PDF partent vers `/api/documents/lire` (les
  relevés suivent le chemin d'aujourd'hui) et leur aperçu s'affiche à part, avec les mêmes boutons.

- [ ] **Step 1: Tests** (`tests/e2e/test_pages_lot8.py`, sur la démo, avec les PDF inventés de la fabrique écrits dans
  `tmp_path`) : `test_lire_une_facture_d_eau_et_l_enregistrer` (Eau → « Lire un PDF » → aperçu → formulaire
  pré-rempli, champs marqués → Enregistrer → la facture est au tableau ; l'action dit « lue dans un PDF ») ;
  `test_avis_d_impot_depuis_importer` (Importer → dépôt du PDF → « Vérifier et enregistrer » → Fiscalité, onglet
  impôt, formulaire pré-rempli) ; `test_document_inconnu_message` ; `test_annuler_n_ecrit_rien` ;
  `test_lecture_au_telephone` (375 px, pas de débordement).
- [ ] **Step 2:** `uv run --quiet pytest -q tests/e2e/test_pages_lot8.py` → FAIL.
- [ ] **Step 3: Écrire** `documents.js` et les boutons des pages.
- [ ] **Step 4:** même commande, puis `uv run --quiet pytest -q tests/e2e` → PASS ; captures regardées.
- [ ] **Step 5: Commit** `git commit -m "Pages : lire un PDF et pré-remplir le formulaire"`.

---

### Task 6: Installateur, Aide, version 0.8.0

**Files:**
- Modify: `packaging/smoke-test.ps1` (étape « lire un PDF »), `tests/test_packaging.py`,
  `pecule/static/js/pages/aide.js`, `tests/e2e/test_parcours.py`, `pyproject.toml`, `pecule/__init__.py`, `uv.lock`,
  `CHANGELOG.md`, `README.md`

**Interfaces:**
- Produces: l'essai Windows lance, avec le Python installé, un court script qui fabrique en mémoire un PDF d'une
  ligne avec pypdf seul (ou importe `pecule.pdf.texte` et lit un PDF minimal écrit par le script) et vérifie que
  `extraire` rend son texte ; échec → l'essai échoue. Le test de packaging vérifie que l'étape existe.
- Produces: fiche d'Aide « Lire une facture ou un avis en PDF » (les documents reconnus, l'aperçu, la confirmation,
  le PDF jamais gardé, un nouveau fournisseur demande un exemple) ; CHANGELOG 0.8.0 ; README : le lot 8 livré.

- [ ] **Step 1: Tests** : `test_smoke_lit_un_pdf` (`tests/test_packaging.py`) ; parcours : l'Aide contient la fiche.
- [ ] **Step 2:** `uv run --quiet pytest -q tests/test_packaging.py tests/e2e/test_parcours.py` → FAIL.
- [ ] **Step 3: Écrire** l'étape, l'Aide, la version, le CHANGELOG, le README.
- [ ] **Step 4:** suite complète `uv run --quiet pytest -q` → PASS ; ruff sans nouveau constat (hors B008 et DTZ,
  conventions du dépôt) ; `uv run --quiet python scripts/verifier_donnees.py` → OK.
- [ ] **Step 5: Commit** `git commit -m "Lot 8 : Aide, installateur et version 0.8.0"`.
