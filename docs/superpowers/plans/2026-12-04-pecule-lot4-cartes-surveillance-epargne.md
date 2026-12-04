# Pécule — lot 4 (Cartes & PayPal, Surveillance, Épargne) : plan de construction

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** livrer la version 0.4.0 de Pécule : la page Cartes & PayPal (synthèse et rapprochement des cartes à
débit différé, répartitions, relevé PayPal et ses correspondances), la Surveillance (quatre contrôles recalculés à
chaque ouverture), l'Épargne (livrets, soldes par année, intérêts projetés, contrôle d'attribution) ; l'épargne
estimée du tableau de bord ; la reprise des livrets et les chiffres Cartes et Épargne dans la comparaison ; quatre
outils de plus pour Claude.

**Architecture:** un module Python par domaine (`cartes`, `paypal`, `surveillance`, `epargne`), testé seul sur des
exemples inventés, puis trois petits routeurs d'API et trois pages. Comme au lot 3, les calculs qui doivent
retomber sur le classeur prennent en option ce que le classeur fait autrement (cartes listées, remboursements
additionnés) : la page garde les règles de Pécule, la comparaison passe les options. Une seule table nouvelle
(livrets et leurs soldes par année) ; cartes, PayPal et surveillance se calculent sur le journal existant.

**Tech Stack:** inchangée (Python ≥ 3.12, FastAPI, SQLite, openpyxl, JavaScript sans framework, ECharts embarqué,
pytest, Playwright, `mcp>=2.3`). Aucune dépendance nouvelle.

**Spec:** `docs/superpowers/specs/2026-12-04-pecule-design.md` (§ 6 connecteur, § 7 Épargne, § 8 Cartes & PayPal,
Épargne, Surveillance, Aide, § 9 `AnalyserSurveillance`, § 10, § 15). Règles de calcul :
`docs/reference/cartes-paypal.md`, `surveillance.md`, `epargne.md`, `tableau-de-bord.md` (C13, C14), `reprise.md`
(Épargne), `echeancier.md` (« due ce mois »).

## Global Constraints

- **Montants en centimes entiers** partout (API et connecteur compris) ; parts et écarts en fractions, `None` quand
  le dénominateur est nul — jamais de division par zéro. Arrondi « à l'Excel » : la moitié s'éloigne de zéro
  (`argent.diviser`, et `Decimal` + `ROUND_HALF_UP` pour un produit par un taux).
- Interface **en français**, tutoiement ; aucune ressource chargée depuis internet ; page lisible à **375 px** sans
  débordement horizontal (grands tableaux dans `.cp-defile`) ; sélecteur d'année global (`parametres.annee`) pour
  Cartes, PayPal et Épargne (la Surveillance ne dépend pas de l'année).
- **Aucun nom de script ou d'adresse visé par les bloqueurs de publicité** (la liste EasyPrivacy bloque
  « /analyse.js » sur tous les sites : 0.3.1) ; `tests/e2e/test_bloqueurs.py` charge toutes les pages prêtes, celles
  du lot 4 comprises dès que le conftest les montre.
- **Graphiques** (règles dataviz) : un seul axe des valeurs par graphique ; teintes `--serie-1` à `--serie-5` dans
  l'ordre fixe, **attachées à la carte** (ordre des comptes) et non au rang ; cinq séries au plus, le reste en
  « Autres » (gris) ; légende HTML dès deux séries ; info-bulle ; clair et sombre. Un écart non nul se signale par
  une icône et un mot, jamais par la couleur seule.
- **Aucune donnée personnelle dans le dépôt** : jeux d'essai inventés (Personne A / B, « … Exemple », cartes 1111
  et 2222), `uv run --quiet python scripts/verifier_donnees.py` avant **chaque** commit, messages de commit relus
  contre `.pecule-interdits.txt`. Le vrai classeur ne sert qu'aux vérifications de structure et de comparaison :
  n'afficher que des nombres, des types, des vrai/faux et des libellés **génériques** (la partie avant « — » : les
  libellés de la comparaison du lot 4 contiennent des noms de cartes et de titulaires) ; ne rien committer qui en
  vienne ; effacer les bases d'essai construites avec lui.
- Catégories et sous-catégories désignées **par leur nom** : un renommage suit partout (`classement`), la
  suppression d'une valeur utilisée est refusée (`referentiels._NOMMANTS`).
- Toute écriture passe par `db.transaction` et note une action (`actions.noter`) ; deux personnes, mêmes droits
  (écritures permises depuis le téléphone).
- **Le connecteur Claude n'écrit jamais** (connexion `mode=ro`, `PRAGMA query_only`).
- Commits en français, terminés par les lignes d'attribution de la session.

## Décisions de ce plan (à valider)

1. **La Surveillance se calcule à la date de la dernière opération du journal**, pas à la date du jour (le
   classeur prend le jour du lancement) : sinon un import en retard ferait croire à des prélèvements manquants. La
   page affiche « au JJ/MM/AAAA, date de la dernière opération du journal ». Journal vide : rien à signaler.
2. Les **paiements échelonnés** ne sont pas surveillés : ils ne sont plus des lignes de charge (lot 2).
3. **Cartes** : Pécule retranche partout les remboursements d'une carte et prend toutes les cartes à débit différé
   (le classeur additionne les remboursements et ne connaît que deux cartes dans ses répartitions) ; la
   comparaison passe les options du classeur.
4. Un **livret** est rattaché à un couple (catégorie, sous-catégorie), comme le reste de Pécule (le classeur ne
   regarde que le nom de la sous-catégorie). Son **solde au 1er janvier** se saisit par année ; non saisi, il
   reprend le solde projeté au 31 décembre de l'année précédente, marqué « reporté ».
5. L'**épargne estimée** du tableau de bord reste vide (« déclare tes livrets dans Épargne ») tant qu'aucun livret
   n'existe.
6. Paiements non ventilés : « Créer une règle » ouvre **Réglages → Classement → Reclasser en masse**, prérempli
   avec le libellé : les lignes existantes quittent « Paiements non ventilés » et la règle vaut pour les prochains
   imports.
7. La page PayPal **affiche** le relevé (pas de reclassement sur cette page : on classe la ligne bancaire dans le
   Journal, une règle sur le marchand vaut pour les prochains imports).
8. La Surveillance n'entre pas dans la comparaison (le classeur n'en garde qu'une photo datée) ; la répartition des
   cartes par sous-catégorie non plus (homonymes) : la comparaison des cartes porte sur la synthèse, le
   rapprochement, la répartition par catégorie et les mois.

## Review Focus

1. **Une carte sans achat dans l'année, un remboursement sur une carte, une année sans règlement** : synthèse
   « Aucun », remboursement retranché, écart juste, aucune division par zéro. → `test_carte_sans_achat_aucun`,
   `test_remboursement_retranche`, `test_cartes_annee_vide` (tâche 1).
2. **Plusieurs charges qui partagent un libellé bancaire** (deux prêts au même organisme, montants égaux ou non,
   une charge sans montant) : chaque prélèvement va à une seule charge, celle de montant le plus proche, puis par
   rang dans le mois ; la charge sans montant garde tout. → `test_cle_partagee_montant_le_plus_proche`,
   `test_cle_partagee_egalite_rang_dans_le_mois`, `test_charge_sans_montant_garde_tout` (tâche 3).
3. **Un journal vide ou en retard, un jour 31 dans un mois de 30 jours** : la surveillance se cale sur la dernière
   date du journal et ne lève pas d'erreur. → `test_surveillance_journal_vide`,
   `test_reference_derniere_date_du_journal`, `test_jour_31_en_mois_court` (tâche 3).
4. **Une année sans solde saisi, un taux absent, des retraits plus forts que les versements** : solde reporté
   marqué, intérêts négatifs arrondis comme Excel, taux absent signalé et compté à 0. →
   `test_solde_reporte_de_l_annee_precedente`, `test_interets_retraits_superieurs_arrondis`, `test_taux_absent`
   (tâche 4).
5. **Renommer ou supprimer la sous-catégorie d'un livret** : le renommage suit, la suppression est refusée. →
   `test_renommer_suit_le_livret`, `test_supprimer_sous_categorie_d_un_livret_refusee` (tâche 4).

## Structure des fichiers

```
pecule/cartes.py              synthèse, rapprochement, répartitions des cartes à débit différé
pecule/paypal.py              le relevé PayPal affiché, ses natures, sa synthèse
pecule/surveillance.py        rattachement des prélèvements, les quatre contrôles
pecule/epargne.py             livrets, soldes par année, calculs, contrôle d'attribution
pecule/migrations/0004_epargne.sql
pecule/web/api_cartes.py      cartes, PayPal
pecule/web/api_surveillance.py
pecule/web/api_epargne.py     épargne, livrets, soldes
pecule/static/js/pages/{cartes-paypal,surveillance,epargne}.js
tests/test_{cartes,paypal,surveillance,epargne}.py, tests/web/test_api_{cartes,surveillance,epargne}.py,
tests/e2e/test_pages_lot4.py
```

---

### Task 1: Cartes — synthèse, rapprochement, répartitions

**Files:**
- Create: `pecule/cartes.py`, `tests/test_cartes.py`

**Interfaces:**
- Consumes: `comptes` (nature `carte`, `numero_carte`), `operations` (`date_reglement` posée par l'import et par
  `imports.cartes.neutraliser`).
- Produces: `est_reglement(libelle: str) -> str | None` — le numéro de carte (4 derniers caractères, sans les
  espaces de fin) d'une ligne dont le libellé, en majuscules, contient `DEBIT DIFFERE` ; None sinon (même règle que
  `imports.cartes.neutraliser`, qui l'utilise désormais) ;
  `lister_cartes(conn) -> list[dict]` (`{"compte", "numero"}`, comptes de nature `carte`, `ORDER BY ordre, id`) ;
  `vue(conn, annee: int, *, cartes: list[str] | None = None, cartes_repartition: list[str] | None = None,
  comme_le_classeur: bool = False) -> dict` :
  `{"cartes": [noms], "synthese": {"lignes": [{"compte", "numero", "achats", "total", "panier", "premier",
  "dernier", "preleve", "ecart", "detail"}], "totaux": {"achats", "total", "preleve", "ecart"}},
  "rapprochement": {"mois": [{"mois", "par_carte": {compte: {"preleve", "detaille"}}, "preleve", "detaille",
  "ecart"}], "totaux": {"preleve", "detaille", "ecart"}},
  "par_categorie": {"lignes": [{"categorie", "par_carte": {compte: int}, "total", "part", "moyenne"}], "total"},
  "par_mois": [{"mois", "par_carte": {compte: int}, "total"}],
  "par_sous_categorie": {"lignes": [{"categorie", "sous_categorie", "par_carte", "total", "part"}], "total"}}`.
  Règles (`cartes-paypal.md` § 1) : année sur la **date de la ligne** pour la synthèse et les répartitions, sur la
  **date de règlement** pour le rapprochement ; `achats` = lignes de type Dépense (toutes les lignes si
  `comme_le_classeur`) ; montants = dépenses − revenus (somme des montants si `comme_le_classeur`) ; `panier` =
  `diviser(total, achats)` ou None ; `preleve` (synthèse) = règlements de la carte datés dans l'année ;
  `ecart = total − preleve` ; `detail` = « Aucun » si `achats` = 0, « Complet » si `|ecart| < 2`, sinon
  « Partiel » ; rapprochement : `preleve` = règlements de la carte réglés dans le mois, `detaille` = lignes de la
  carte réglées dans le mois, `ecart = detaille − preleve` ; `par_categorie` : catégories du référentiel dans
  l'ordre puis celles utilisées hors référentiel, **toutes, même à zéro** (la page masque les zéros), `moyenne =
  diviser(total, 12)`, `part = total / Σ` ; `par_sous_categorie` : couples > 0, montant décroissant ; `cartes` =
  les cartes retenues (défaut : `lister_cartes`) ; `cartes_repartition` = celles des trois répartitions (défaut :
  `cartes`).

- [ ] **Step 1: Tests** (données inventées : cartes 1111 et 2222 ; 1111 : trois achats 10, 20, 30 € en mars réglés
  le 03/04, règlement « DEBIT DIFFERE CARTE 1111 » de 60 € le 03/04 ; 2222 : un achat de 50 € et un remboursement
  de 20 € en juin réglés le 03/07, règlement de 30 € le 03/07) : `test_est_reglement` (« DEBIT DIFFERE CARTE 1111 »
  → « 1111 » ; « debit differe xx 2222  » → « 2222 » ; « CB CAFE » → None), `test_synthese_exemple` (1111 : 3 achats,
  6 000, panier 2 000, premier et dernier en mars, prélevé 6 000, écart 0, « Complet »),
  `test_remboursement_retranche` (2222 : total 3 000, écart 0 ; `comme_le_classeur` : 2 achats, total 7 000, écart
  4 000, « Partiel »), `test_carte_sans_achat_aucun` (une troisième carte sans ligne : « Aucun », panier None),
  `test_rapprochement_sur_la_date_de_reglement` (achats de décembre 2025 réglés le 03/01/2026 : dans janvier 2026,
  absents de la synthèse 2026), `test_par_categorie_toutes_les_categories` (zéros compris, ordre du référentiel,
  parts), `test_repartition_sur_les_cartes_demandees` (`cartes_repartition=[1111]` : 2222 absente des trois
  répartitions, présente dans la synthèse), `test_cartes_annee_vide` (parts None, totaux 0).
- [ ] **Step 2:** `uv run --quiet pytest -q tests/test_cartes.py` → FAIL (module absent).
- [ ] **Step 3: Écrire** `pecule/cartes.py` ; `imports.cartes.neutraliser` se sert d'`est_reglement`.
  **Step 4:** `uv run --quiet pytest -q tests/test_cartes.py tests/imports` → PASS.
- [ ] **Step 5: Commit** `git commit -m "Cartes : synthèse, rapprochement des règlements, répartitions"`.

---

### Task 2: PayPal — le relevé affiché

**Files:**
- Create: `pecule/paypal.py`, `tests/test_paypal.py`

**Interfaces:**
- Consumes: table `paypal` (lot 1 : nature, marchand, montant signé, catégorie, `correspondance_date`,
  `ecart_jours` posés par `imports.paypal.rapprocher`) ; `imports.paypal.ACHAT`, `PRELEVEMENT`.
- Produces: `NATURES = ("Achat", "Prélèvement bancaire", "Remboursement", "Autorisation", "Retrait", "Dépôt",
  "Autre")` ; `lister(conn, annee: int, nature: str | None = None) -> dict` :
  `{"natures": list(NATURES), "lignes": [{"id", "date", "heure", "marchand", "nature", "etat", "montant",
  "categorie", "sous_categorie", "correspondance_date", "ecart_jours", "apparie"}], "synthese": {"achats",
  "total_achats", "prelevements", "apparies", "non_apparies", "remboursements"}}` — lignes de l'année (date PayPal),
  filtrées sur la nature si donnée (inconnue → `ValueError`), triées date puis heure décroissantes ;
  `apparie` = `correspondance_date` non vide (prélèvements seulement ; None pour les autres natures) ; synthèse sur
  **toute l'année, sans le filtre de nature** : `total_achats` = Σ |montant| des achats, `remboursements` = Σ des
  remboursements (positif).

- [ ] **Step 1: Tests** : `test_lister_exemple` (un achat −25 € « Boutique Exemple », son prélèvement +25 €
  apparié le 12/03 à 2 jours, un prélèvement non apparié, un remboursement +10 € → 4 lignes du plus récent au plus
  ancien ; synthèse 1 achat, 2 500, 2 prélèvements, 1 apparié, 1 non apparié, 1 000),
  `test_filtre_de_nature_garde_la_synthese`, `test_nature_inconnue_refusee`, `test_autre_annee_exclue`,
  `test_paypal_vide`.
- [ ] **Step 2:** `uv run --quiet pytest -q tests/test_paypal.py` → FAIL.
- [ ] **Step 3: Écrire.** **Step 4:** → PASS.
- [ ] **Step 5: Commit** `git commit -m "PayPal : le relevé, ses natures et ses correspondances"`.

---

### Task 3: Surveillance — les quatre contrôles

**Files:**
- Create: `pecule/surveillance.py`, `tests/test_surveillance.py`

**Interfaces:**
- Consumes: `journal.derniere_date(conn) -> str | None` ; `echeancier.periodicites`, `echeancier.rythme`,
  `echeancier.du` ; `imports.paypal.NON_VENTILES` ; table `charges`.
- Produces: `rattacher(conn) -> dict[int, list[dict]]` (id de charge → ses prélèvements `{"id", "date",
  "montant", "libelle"}` dans l'ordre date, id) ; `calculer(conn) -> dict` :
  `{"au": "AAAA-MM-JJ" | None, "attendues": [...], "ecarts": [...], "nouveaux": [...], "non_ventiles":
  {"lignes": [...], "total"}}`. Règles (`surveillance.md`) avec, pour « aujourd'hui », **`au` = dernière date du
  journal** (décision 1 ; journal vide → les quatre blocs vides) :
  - **rattacher** (§ 0) : charges au libellé non vide ; clé = `libelle_bancaire` sinon les 12 premiers caractères du
    libellé, en majuscules, espaces autour retirés ; prélèvements = **dépenses** dont le libellé en majuscules
    contient la clé ; clé partagée : la ligne va à la charge de montant déclaré > 0 le plus proche en relatif ;
    égalité exacte → rang de la ligne dans son mois (lignes de la clé triées date, id) modulo le nombre de charges à
    égalité, dans l'ordre de la table (`ordre, id`) ; une charge sans montant (NULL ou 0) reçoit toutes les lignes
    de sa clé ;
  - **attendues** (§ 1) `[{"charge_id", "libelle", "categorie", "montant", "jour", "dernier", "motif"}]` :
    `projection` = 1, `jour` renseigné, `min(jour, dernier jour du mois de au) ≤ jour de au`, due au mois de `au`
    (`du(rythme(periodicite, premier_mois), mois)`), aucun prélèvement dans le mois de `au` ; motif « Libellé
    bancaire à renseigner » (jamais trouvé et pas de libellé bancaire), « Jamais trouvé au journal », sinon « Rien
    trouvé ce mois-ci » ; `dernier` = date du dernier prélèvement ou None ;
  - **ecarts** (§ 2) `[{"charge_id", "libelle", "montant", "dernier_montant", "ecart", "dernier", "motif",
    "paliers"}]` : charges à montant > 0 avec au moins 3 prélèvements ; paliers sur les montants triés (un palier
    s'ouvre quand `10 × |m − premier du palier| > premier du palier` — comparaisons en entiers, pas en
    flottants) ; 2 paliers ou plus → motif « Plusieurs
    montants », `paliers` = premier montant de chaque palier ; sinon écart du dernier prélèvement (par date) tel
    que `10 × |dernier − déclaré| > déclaré` → « Montant en hausse » ou « Montant en baisse » ; `ecart = (dernier − déclaré) /
    déclaré` ;
  - **nouveaux** (§ 3) `[{"id", "date", "libelle", "montant", "type", "compte", "categorie"}]` : clé = 14 premiers
    caractères du libellé en majuscules ; clé « ancienne » si elle apparaît sur une ligne datée avant `au − 60 j` ;
    pour chaque autre clé, sa première ligne (date, id) datée de `au − 60 j` à `au` ; triés par date décroissante ;
  - **non_ventiles** (§ 4) `{"lignes": [{"cle", "nombre", "montant", "part", "cumul"}], "total"}` : dépenses de la
    catégorie `NON_VENTILES`, tout le journal, regroupées sur les 30 premiers caractères du libellé en majuscules ;
    montant décroissant, à égalité clé croissante.

- [ ] **Step 1: Tests** (charges et journal inventés, `au` = 20/05/2026) :
  `test_attendue_rien_ce_mois` (mensuelle le 10, prélevée en avril seulement), `test_attendue_jour_pas_encore_passe`
  (le 25 : non listée), `test_attendue_motifs` (jamais trouvée avec et sans libellé bancaire),
  `test_attendue_pas_due_ce_mois` (trimestrielle de 1er mois février : pas en mai), `test_projection_decochee_ignoree`,
  `test_jour_31_en_mois_court` (`au` = 30/04, charge le 31 : listée), `test_cle_partagee_montant_le_plus_proche`
  (prêts de 300 et 500 € au même libellé : 310 € va au premier), `test_cle_partagee_egalite_rang_dans_le_mois` (deux
  forfaits de 20 € : le 1er prélèvement du mois au premier, le 2e au second), `test_charge_sans_montant_garde_tout`,
  `test_paliers_plusieurs_montants` (30, 30, 30, 34,50 € → paliers [3 000, 3 450]), `test_un_seul_palier_rien`
  (30, 30, 31), `test_montant_en_hausse_ou_baisse` (paramétré, déclaré 30 €, trois prélèvements égaux : 33 € → écart
  0,10 pile, rien ; 33,30 € → « Montant en hausse », écart 0,11 ; 26,70 € → « Montant en baisse »), `test_nouveaux_libelles_60_jours` (clé vue à 61 jours : ancienne ; à 60 jours : nouvelle, une ligne
  par clé), `test_non_ventiles_cumul` (parts et cumul, nombre de lignes), `test_reference_derniere_date_du_journal`
  (`au` = la date la plus récente du journal, pas la date du jour), `test_surveillance_journal_vide`.
- [ ] **Step 2:** `uv run --quiet pytest -q tests/test_surveillance.py` → FAIL.
- [ ] **Step 3: Écrire.** **Step 4:** → PASS.
- [ ] **Step 5: Commit** `git commit -m "Surveillance : charges attendues, écarts, nouveaux libellés, non ventilés"`.

---

### Task 4: Épargne — livrets, soldes, calculs

**Files:**
- Create: `pecule/migrations/0004_epargne.sql`, `pecule/epargne.py`, `tests/test_epargne.py`
- Modify: `pecule/referentiels.py` (`_NOMMANTS` += `("livrets", "livret")`), `pecule/classement.py`
  (`TABLES_NOMMEES` += `("livrets", "categorie", "sous_categorie")`), `pecule/tableau_de_bord.py`,
  `tests/test_tableau_de_bord.py`, `tests/test_db.py` (version du schéma 4)

**Interfaces:**
- Produces: tables
  `livrets (id INTEGER PRIMARY KEY, titulaire TEXT NOT NULL CHECK (titulaire <> ''), categorie TEXT NOT NULL,
  sous_categorie TEXT NOT NULL, ordre INTEGER NOT NULL DEFAULT 0, cree_par, cree_le, modifie_par, modifie_le,
  UNIQUE (categorie, sous_categorie))` et
  `livrets_soldes (livret_id INTEGER NOT NULL REFERENCES livrets(id) ON DELETE CASCADE, annee INTEGER NOT NULL,
  solde_debut INTEGER CHECK (solde_debut IS NULL OR solde_debut >= 0), solde_releve INTEGER CHECK (solde_releve IS
  NULL OR solde_releve >= 0), modifie_par, modifie_le, PRIMARY KEY (livret_id, annee))` (`PRAGMA user_version = 4`) ;
  `lister_livrets(conn) -> list[dict]` ; `enregistrer_livret(conn, personne_id, *, id: int | None, titulaire: str,
  categorie: str, sous_categorie: str) -> int` (le couple doit exister dans le référentiel ; déjà rattaché à un autre
  livret → `ValueError`) ; `supprimer_livret(conn, personne_id, id)` ; `regler_soldes(conn, personne_id,
  livret_id: int, annee: int, *, solde_debut: int | None, solde_releve: int | None)` (None efface la saisie) ;
  `mouvements_epargne(conn, annee) -> int` (Σ dépenses − Σ revenus de l'année des catégories de nature Épargne,
  sans filtre budget : la requête qui est aujourd'hui dans `tableau_de_bord.indicateurs`, déplacée ici) ;
  `calculer(conn, annee: int) -> dict` : `{"taux": float | None, "livrets": [{"id", "titulaire", "categorie",
  "sous_categorie", "solde_debut", "origine_debut", "versements", "retraits", "solde_estime", "interets",
  "solde_fin", "solde_releve", "ecart"}], "totaux": {"solde_debut", "versements", "retraits", "solde_estime",
  "interets", "solde_fin", "solde_releve"}, "mouvements", "attribue", "a_reclasser", "estime_aujourd_hui",
  "projete_fin"}` (`epargne.md`) : versements = Σ dépenses de l'année au couple du livret, retraits = Σ revenus
  (sans filtre budget) ; `solde_estime = debut + versements − retraits` ; `interets = arrondi(taux × debut + taux ×
  (versements − retraits) / 2)` en `Decimal(str(taux))`, `ROUND_HALF_UP` ; `solde_fin = solde_estime +
  interets` ; `ecart = solde_releve − solde_fin`, None sans relevé ; `origine_debut` = « saisi », « reporté »
  (`solde_fin` de l'année précédente, calculé de proche en proche jusqu'à une année saisie) ou « aucun » (0) ;
  `taux` = hypothèse `taux_livret_a` (absente → None, compté 0) ; `attribue = Σ versements − Σ retraits` ;
  `a_reclasser = mouvements − attribue` ; `estime_aujourd_hui = Σ solde_estime + a_reclasser` ; `projete_fin =
  Σ solde_fin + a_reclasser`.
  `tableau_de_bord.indicateurs` : `verse_epargne = epargne.mouvements_epargne(...)`, `epargne_estimee =
  calculer(...)["estime_aujourd_hui"]` s'il existe au moins un livret, sinon None.

- [ ] **Step 1: Tests** : `test_calcul_exemple` (taux 3 %, début 1 000 €, versements 600, retraits 100 → estimé
  1 500, intérêts 3 750 centimes, fin 1 537,50 €), `test_interets_retraits_superieurs_arrondis` (taux 0,025,
  début 0, versements 100,10, retraits 200,30 € → intérêts −1,25 € : la moitié s'éloigne de zéro),
  `test_solde_reporte_de_l_annee_precedente` (2026 saisi, 2027 non : début 2027 = fin 2026, « reporté » ; aucune
  année saisie : 0, « aucun »), `test_ecart_avec_le_releve` (sans relevé : None), `test_controle_d_attribution`
  (un versement dans une autre sous-catégorie d'épargne → `a_reclasser` 50 €, totaux estimés compris),
  `test_taux_absent`, `test_livret_couple_unique`, `test_livret_couple_inconnu_refuse`,
  `test_renommer_suit_le_livret`, `test_supprimer_sous_categorie_d_un_livret_refusee`,
  `test_supprimer_livret_efface_ses_soldes`, `test_epargne_estimee_au_tableau_de_bord` (None sans livret ;
  `estime_aujourd_hui` avec), `test_migration_4`.
- [ ] **Step 2:** `uv run --quiet pytest -q tests/test_epargne.py tests/test_tableau_de_bord.py tests/test_db.py`
  → FAIL.
- [ ] **Step 3: Écrire.** **Step 4:** `uv run --quiet pytest -q` → PASS (toute la suite : la migration et le
  tableau de bord touchent tout).
- [ ] **Step 5: Commit** `git commit -m "Épargne : livrets, soldes par année, intérêts projetés, contrôle d'attribution"`.

---

### Task 5: API — cartes, PayPal, surveillance, épargne

**Files:**
- Create: `pecule/web/api_cartes.py`, `pecule/web/api_surveillance.py`, `pecule/web/api_epargne.py`,
  `tests/web/test_api_cartes.py`, `tests/web/test_api_surveillance.py`, `tests/web/test_api_epargne.py`
- Modify: `pecule/web/app.py`

**Interfaces:**
- Consumes: tâches 1 à 4 ; `securite.conn`, `securite.personne`.
- Produces: `GET /api/cartes?annee=` → `cartes.vue` ; `GET /api/paypal?annee=&nature=` → `paypal.lister`
  (nature vide = toutes) ; `GET /api/surveillance` → `surveillance.calculer` ; `GET /api/epargne?annee=` →
  `epargne.calculer` + `"sous_categories_epargne"` (couples des catégories de nature Épargne, pour le formulaire) ;
  `POST /api/livrets` `{titulaire, categorie, sous_categorie}` → `{id}` ; `PUT /api/livrets/{id}` (mêmes champs) ;
  `DELETE /api/livrets/{id}` ; `PUT /api/livrets/{id}/soldes` `{annee, solde_debut, solde_releve}` (centimes ou
  null). `ValueError` → 400 avec le message.

- [ ] **Step 1: Tests** : `test_api_cartes`, `test_api_paypal_nature` (inconnue → 400), `test_api_surveillance`,
  `test_api_livret_cycle_complet` (créer, régler les soldes, relire, renommer le titulaire, supprimer),
  `test_api_livret_couple_inconnu_400`, `test_api_soldes_negatifs_400`.
- [ ] **Step 2:** `uv run --quiet pytest -q tests/web/test_api_cartes.py tests/web/test_api_surveillance.py
  tests/web/test_api_epargne.py` → FAIL.
- [ ] **Step 3: Écrire.** **Step 4:** → PASS.
- [ ] **Step 5: Commit** `git commit -m "API : cartes, PayPal, surveillance, épargne"`.

---

### Task 6: Reprise des livrets, comparaison du lot 4, démo

**Files:**
- Modify: `pecule/reprise/classeur.py`, `pecule/reprise/appliquer.py`, `pecule/reprise/comparaison.py`,
  `pecule/demo/classeur.py`, `pecule/demo/foyer.py`, `tests/reprise/test_classeur.py`,
  `tests/reprise/test_appliquer.py`, `tests/reprise/test_comparaison.py`

**Interfaces:**
- Consumes: `epargne.calculer`, `cartes.vue(..., comme_le_classeur=True)`, `Bloc` (lot 3 : `parametres`,
  `libelles_du_classeur`, `vers_excel`).
- Produces: `DonneesClasseur.livrets: list[dict]` (`{titulaire, categorie, sous_categorie, annee, solde_debut,
  solde_releve}`, *Épargne* lignes 11 à 14 : A titulaire, B sous-catégorie, C solde au 1er janvier de l'année
  analysée (R9), I solde relevé ; la catégorie est celle du référentiel qui contient la sous-catégorie, de
  préférence de nature Épargne ; sous-catégorie inconnue → anomalie, ligne ignorée ; ligne sans titulaire ni
  sous-catégorie : ignorée) ; `"livrets"` dans `ENTITES`, `"livrets_soldes"` puis `"livrets"` dans
  `TABLES_REMPLACEES`, écrits par `_ecrire_lot4`.
  Comparaison : `parametres_cartes(wb) -> {"cartes": [A7:A9 non vides], "cartes_repartition": [ceux de ces noms
  dont le groupe de 4 chiffres figure dans B32 ou C32]}` ;
  bloc **Cartes** (`lire_excel`, `libelles_du_classeur=True`, `vers_excel`) : pour chaque carte de A7:A9,
  « Achats — {carte} » (C, nombre), « Total des achats — {carte} » (D), « Panier moyen — {carte} » (E),
  « Règlements prélevés — {carte} » (H), « Écart — {carte} » (I) ; ligne 10 : « Achats — toutes les cartes »
  (C10, nombre), « Total des achats — toutes les cartes » (D10), « Règlements prélevés — toutes les cartes » (H10),
  « Écart — toutes les cartes » (I10) ; « Prélevé — {mois} » H16:H27, « Détaillé — {mois} » I16:I27,
  « Prélevé — année » H28, « Détaillé — année » I28 ; « Par catégorie — {A} » D33:D63 (A non vide) ; « Achats du
  mois — {mois} » D68:D79 ; calcul `cartes.vue(cartes=…, cartes_repartition=…, comme_le_classeur=True)` ;
  bloc **Épargne** (`lire_excel`, `vers_excel`) : pour chaque ligne 11 à 14 au titulaire non vide, libellé
  `{A} ({B})` : « Versements — … » D, « Retraits — … » E, « Solde estimé — … » F, « Intérêts projetés — … » G,
  « Solde au 31/12 — … » H, et « Écart — … » J si I est saisi ; « Total au 1er janvier » C5, « Total estimé
  aujourd'hui » C6, « Total projeté au 31 décembre » C7, « Mouvements épargne du journal » C18, « Dont attribué
  aux livrets » C19, « Reste à reclasser » C20 ;
  bloc **Indicateurs de l'année** : + « Épargne estimée » (*Tableau de bord* C13).
  Démo : le foyer a un livret (Personne A, Épargne / Livret, solde au 1er janvier 2026 de 2 500 €, relevé vide) ;
  il gagne de quoi remplir la Surveillance : une charge dont le prélèvement augmente de 15 % à partir de
  septembre, un marchand qui n'apparaît qu'en novembre, un prélèvement attendu en novembre absent du journal. Le
  classeur inventé écrit *Épargne* A11:C11 et I11, *Cartes* A7:A8 et les en-têtes B32, C32 (« Carte 1111 »,
  « Carte 2222 »), et pose les valeurs calculées des deux blocs par `vers_excel`.

- [ ] **Step 1: Tests** : `test_livrets_lus` (sous-catégorie inconnue → anomalie), `test_reprise_remplace_les_livrets`
  (soldes de l'année R9), `test_parametres_cartes_lus`, `test_comparaison_cartes_comme_le_classeur` (un
  remboursement sur une carte : vert grâce à `comme_le_classeur`), `test_un_centime_d_ecart_en_rouge` (Épargne),
  `test_epargne_estimee_comparee` ; `test_demo_remplit_une_base_temporaire` reste vert sur **tous** les blocs ;
  `test_demo_remplit_la_surveillance` (au moins une ligne dans chacun des quatre blocs sur la démo).
- [ ] **Step 2:** `uv run --quiet pytest -q tests/reprise tests/test_cli.py` → FAIL.
- [ ] **Step 3: Écrire.** **Step 4:** `uv run --quiet pytest -q` → PASS (la démo touche les e2e).
- [ ] **Step 5: Vérifier sur le vrai classeur** (base d'essai dans le scratchpad, effacée ensuite ; n'afficher que
  le bloc, la partie générique du libellé — avant « — » — et vrai/faux) : reprise puis `comparer` → Cartes, Épargne
  et Indicateurs verts. Chaque rouge : corriger le calcul ou la lecture et ajouter le cas aux tests ; une erreur
  connue du classeur est notée en ruling et expliquée dans la page de comparaison.
- [ ] **Step 6: Commit** `git commit -m "Reprise des livrets ; comparaison : cartes, épargne"`.

---

### Task 7: Page Cartes & PayPal

**Files:**
- Create: `pecule/static/js/pages/cartes-paypal.js`, `tests/e2e/test_pages_lot4.py`
- Modify: `pecule/static/css/app.css` (section `ca-`, `pp-`), `tests/e2e/conftest.py`
  (`LOT_LIVRE` : `max(navigation.LOT_LIVRE, 4)`)

**Interfaces:**
- Consumes: `GET /api/cartes`, `GET /api/paypal` ; `G.monter`, `G.palette`, `.lg-legende` (lot 3).
- Produces: `#/cartes-paypal?vue=cartes|paypal&nature=…` ; sélecteurs `#ca-vues button[data-vue]`,
  `#ca-synthese` (une ligne par carte, `[data-detail]` = Aucun / Complet / Partiel), `#ca-rapprochement` (12 mois,
  écart non nul : icône et mot « écart »), `#ca-g-mois` (barres empilées par carte, teinte par carte), `#ca-g-categories`
  (barres horizontales : 10 plus fortes + « Autres » en gris), `#ca-sous-categories` (15 premières, le reste dans un
  `<details>`) ; vue PayPal : `#pp-tuiles`, `#pp-natures select`, `#pp-table` (prélèvement non apparié : « pas encore
  au relevé bancaire » ; apparié : date bancaire, « J+n » et lien vers le journal `#/journal?texte=<marchand>&mois=<1 à 12, mois de la date bancaire>`, comme
  l'Explorateur).

- [ ] **Step 1: Test** e2e `test_cartes_paypal_s_affiche` (démo, 2026 : deux cartes, rapprochement de 12 lignes,
  graphiques dessinés, une teinte par carte ; vue PayPal : tuiles, filtre « Achat » → seules des lignes d'achat,
  l'adresse garde `vue` et `nature` ; captures clair / sombre, PC / 375 px ; aucune erreur JS).
- [ ] **Step 2:** `uv run --quiet pytest -q tests/e2e/test_pages_lot4.py` → FAIL.
- [ ] **Step 3: Écrire.** **Step 4:** → PASS ; regarder les captures (PC et 375 px, clair et sombre).
- [ ] **Step 5: Commit** `git commit -m "Page Cartes & PayPal"`.

---

### Task 8: Page Surveillance

**Files:**
- Create: `pecule/static/js/pages/surveillance.js`
- Modify: `pecule/static/js/pages/reglages-classement.js` (vue `reclasser` préremplie par `texte` dans l'adresse,
  une fois, comme `mot_cle` pour les règles), `pecule/static/css/app.css` (section `sv-`),
  `tests/e2e/test_pages_lot4.py`

**Interfaces:**
- Consumes: `GET /api/surveillance`.
- Produces: `#sv-au` (« au JJ/MM/AAAA, date de la dernière opération du journal »), quatre cartes `#sv-attendues`,
  `#sv-ecarts`, `#sv-nouveaux`, `#sv-non-ventiles`, chacune avec son nombre dans le titre et un état vide « Rien à
  signaler » ; liens : charges → `#/charges?texte=<libellé>`, nouveaux libellés → `#/journal?texte=<libellé>`,
  non ventilés → `#/reglages?section=classement&vue=reclasser&texte=<clé>` (« Créer une règle ») ; motif
  « Plusieurs montants : a / b » écrit avec les `paliers`.

- [ ] **Step 1: Test** e2e `test_surveillance_s_affiche` (démo : les quatre blocs ont au moins une ligne ; « Créer
  une règle » ouvre Reclasser en masse avec le libellé prérempli et l'aperçu affiché ; captures ; aucune erreur JS).
- [ ] **Step 2:** → FAIL. **Step 3: Écrire.** **Step 4:** → PASS ; regarder les captures.
- [ ] **Step 5: Commit** `git commit -m "Page Surveillance"`.

---

### Task 9: Page Épargne et épargne estimée du tableau de bord

**Files:**
- Create: `pecule/static/js/pages/epargne.js`
- Modify: `pecule/static/js/pages/tableau-de-bord.js` (tuile « Épargne estimée » : la valeur, ou « déclare tes
  livrets dans Épargne » avec le lien), `pecule/static/css/app.css` (section `ep-`), `tests/e2e/test_pages_lot4.py`

**Interfaces:**
- Consumes: `GET /api/epargne`, `/api/livrets…`.
- Produces: `#ep-tuiles` (total au 1er janvier, estimé aujourd'hui, projeté au 31 décembre, taux — « taux à
  renseigner » et lien vers Réglages → Hypothèses s'il manque), `#ep-table` (un livret par ligne ; solde au
  1er janvier et solde relevé saisissables sur place, Entrée enregistre, Échap annule ; « reporté » sous un solde
  reporté ; écart non nul signalé par icône et mot ; ligne de totaux), `#ep-controle` (mouvements, attribué, reste
  à reclasser, lien vers le journal des catégories d'épargne de l'année), `#ep-ajouter` (titulaire, sous-catégorie
  parmi `sous_categories_epargne`) ; modifier et supprimer un livret (confirmation).

- [ ] **Step 1: Test** e2e `test_epargne_saisie` (démo : le livret affiché ; saisir un solde relevé → l'écart
  apparaît, relu après rechargement ; ajouter un livret puis le supprimer ; le tableau de bord montre l'épargne
  estimée ; captures ; aucune erreur JS).
- [ ] **Step 2:** → FAIL. **Step 3: Écrire.** **Step 4:** → PASS ; regarder les captures.
- [ ] **Step 5: Commit** `git commit -m "Page Épargne ; l'épargne estimée au tableau de bord"`.

---

### Task 10: Claude lit aussi les cartes, PayPal, la surveillance et l'épargne

**Files:**
- Modify: `pecule/mcp_serveur.py`, `packaging/mcp_check.py` (`OUTILS_ATTENDUS = 18`), `tests/test_mcp_serveur.py`

**Interfaces:**
- Consumes: `cartes.vue`, `paypal.lister`, `surveillance.calculer`, `epargne.calculer`.
- Produces: la docstring du module ne dit plus que l'épargne viendra plus tard ; outils en lecture seule `cartes(annee)`, `paypal(annee, nature=None)`, `surveillance()`,
  `epargne(annee)` (fonctions nommées `lire_…` quand le nom est celui d'un module, comme au lot 3) ; `INSTRUCTIONS` :
  la ligne « L'épargne, les factures… ne sont pas encore » devient « Les factures (eau, électricité) et les impôts
  ne sont pas encore dans Pécule » ; un repère dit que la surveillance est calculée à la date de la dernière
  opération du journal.

- [ ] **Step 1: Tests** : `OUTILS` passe à 18 noms ; `test_chaque_outil_repond_sur_la_demo` appelle les quatre
  nouveaux ; `test_surveillance_par_claude` (sur la base d'essai du fichier : `au` = 2026-02-05) ;
  `test_serveur_mcp_par_stdio` → 18 outils.
- [ ] **Step 2:** `uv run --quiet pytest -q tests/test_mcp_serveur.py` → FAIL.
- [ ] **Step 3: Écrire.** **Step 4:** → PASS.
- [ ] **Step 5: Commit** `git commit -m "Claude lit les cartes, PayPal, la surveillance et l'épargne"`.

---

### Task 11: Menu, Aide, parcours complet et version 0.4.0

**Files:**
- Modify: `pecule/web/navigation.py` (`LOT_LIVRE = 4`), `pecule/static/js/pages/aide.js` (cartes « Les cartes à
  débit différé », « Le relevé PayPal », « La surveillance », « L'épargne » ; l'introduction cite ces pages),
  `tests/e2e/test_parcours.py`, `tests/web/test_coquille.py`, `pecule/__init__.py` et `pyproject.toml` (`0.4.0`),
  `CHANGELOG.md` (une nouveauté par ligne), `README.md`, `uv.lock`

**Interfaces:**
- Consumes: toutes les pages du lot.
- La carte « La surveillance » dit qu'elle se calcule à la date de la dernière opération du journal ; la carte
  « L'épargne » dit où se règle le taux et que le solde au 1er janvier se saisit chaque année (sinon il est
  reporté).

- [ ] **Step 1: Tests** : `test_menu_lot4_pret` (les pages des lots 1 à 4 `pret`, celles du lot 5 non),
  `test_api_navigation` (`pret` = lot ≤ 4) ; parcours complet étendu aux trois pages sur le classeur repris, Aide
  (cartes du lot 4, « Lot 5 » seul à venir) ; aucune erreur JS, pas de débordement à 375 px, captures.
- [ ] **Step 2:** → FAIL. **Step 3: Écrire.** **Step 4:** `uv run --quiet pytest -q` → tout vert.
- [ ] **Step 5: Démo regardée** : `uv run python -m pecule --demo --serve --port 8772`, chaque page en clair et en
  sombre, à 375 px et en grand ; puis arrêter et `rm -rf /tmp/pecule-demo-*`.
- [ ] **Step 6: Commit** `git commit -m "Lot 4 : menu, Aide, version 0.4.0"`. Après la relecture finale : fusion
  dans `main`, `git push -u origin main`, lancer le workflow Windows
  (`gh api -X POST repos/willyl02/pecule/actions/workflows/windows.yml/dispatches -f ref=main`) et vérifier la
  publication 0.4.0 (installateur, `SHA256SUMS.txt`, test de fumée vert, connecteur à 18 outils).
