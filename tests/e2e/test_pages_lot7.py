"""Lot 7 « À ma façon » dans le navigateur, sur la démo : palettes, cartes, « Modifier la vue »."""
from outils import attendre

from pecule import palettes


def _var(page, nom):
    return page.evaluate("(n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim()", nom)


# --- palettes ---------------------------------------------------------------------------------------------------------

def test_choisir_une_palette(ouvrir):
    page, erreurs, capturer = ouvrir("reglages?section=affichage", "#st-palettes")
    page.click("#st-palettes [data-valeur='ocean']")
    attendre(lambda: _var(page, "--serie-1") == palettes.PALETTES["ocean"]["clair"][0])
    assert page.get_attribute("#st-palettes [data-valeur='ocean']", "aria-pressed") == "true"
    page.reload()
    page.wait_for_selector("#st-palettes")
    assert _var(page, "--serie-1") == palettes.PALETTES["ocean"]["clair"][0]
    capturer("reglages-palettes")
    assert not erreurs


def test_palette_en_sombre(ouvrir):
    page, erreurs, _ = ouvrir("reglages?section=affichage", "#st-palettes")
    page.click("#st-palettes [data-valeur='ocean']")
    page.click(".segmented[data-cle='theme'] [data-valeur='sombre']")
    attendre(lambda: _var(page, "--serie-1") == palettes.PALETTES["ocean"]["sombre"][0])
    page.click("#st-palettes [data-valeur='pecule']")
    attendre(lambda: _var(page, "--serie-1") == palettes.PALETTES["pecule"]["sombre"][0])
    assert not erreurs


def test_reglages_affichage_telephone(ouvrir):
    page, erreurs, _ = ouvrir("reglages?section=affichage", "#st-palettes")
    page.set_viewport_size({"width": 375, "height": 800})
    page.wait_for_timeout(300)
    assert page.evaluate("document.documentElement.scrollWidth") <= 375
    assert page.locator("#st-palettes [data-valeur]").count() == 5
    assert not erreurs


# --- le Tableau de bord en cartes -------------------------------------------------------------------------------------

ORIGINE = ["assistant", "reste-a-vivre", "indicateurs", "douze-mois", "rapprochement", "flux-compte", "excedent", "socle-charges",
           "projection"]


def test_vue_d_origine_inchangee(ouvrir):
    page, erreurs, capturer = ouvrir("journal", "#page")
    requetes = []
    page.on("request", lambda r: requetes.append(r.url) if "/api/tableau-de-bord?" in r.url else None)
    page.goto(page.url.split("#")[0] + "#/tableau-de-bord")
    page.wait_for_selector("section[data-carte='projection'] #tb-g-projection canvas")
    ids = page.eval_on_selector_all("#tb-cartes > [data-carte]", "l => l.map((x) => x.dataset.carte)")
    assert ids == ORIGINE
    assert len(requetes) == 1
    assert page.locator(".carte-origine").count() == 0          # aucune copie dans la vue d'origine
    for el in ("#tb-reste", ".tb-tuiles", "#tb-mois", "#tb-rapprochement", "#tb-g-flux canvas", "#tb-g-solde canvas",
               "#tb-g-socle canvas"):
        assert page.locator(el).count() == 1, el
    capturer("tableau-de-bord-cartes")
    assert not erreurs


def test_cartes_graphiques_et_budget_enregistrees(ouvrir):
    from outils import dessine
    page, erreurs, _ = ouvrir("graphiques", "section[data-carte='rythme'] #gr-rythme canvas")
    ids = page.eval_on_selector_all("#gr-cartes > [data-carte]", "l => l.map((x) => x.dataset.carte)")
    assert ids == ["rythme", "depenses-cumulees", "frise-mois", "revenus-au-solde", "postes-lourds", "socle-categorie", "fixe-variable", "depenses-identifiees"]
    for el in ("#gr-rythme", "#gr-solde", "#gr-cascade", "#gr-postes", "#gr-socle", "#gr-fixe", "#gr-identifiees"):
        attendre(lambda el=el: dessine(page, el))
    assert page.locator(".carte-origine").count() == 0
    page.goto(page.url.split("#")[0] + "#/budget")
    page.wait_for_selector("section[data-carte='schema-flux']")
    attendre(lambda: dessine(page, "#bu-sankey"))
    assert page.locator("#bu-tuiles").count() == 1 and page.locator("#bu-table").count() == 1
    assert page.locator(".carte-origine").count() == 0
    assert not erreurs


def test_cartes_des_autres_pages_enregistrees(ouvrir):
    from outils import dessine
    page, erreurs, _ = ouvrir("charges", "[data-carte='calendrier'] .rc-cal-grille")
    attendre(lambda: page.locator("[data-carte='charges-lourdes'] #rc-lourdes li").count() > 0)
    base = page.url.split("#")[0]
    attendus = {
        "tendances": [("regle-5030", "#td-g-5030"), ("regle-5030", "#td-g-5030-mois"), ("moyenne-mobile", "#td-g-mobile")],
        "patrimoine": [("patrimoine", "#pa-graphique"), ("projection-patrimoine", ".pp-graphique")],
        "prevision": [("solde-cumule", None)],
    }
    for chemin, cartes in attendus.items():
        page.goto(f"{base}#/{chemin}")
        page.wait_for_selector(f"[data-carte='{cartes[0][0]}']")
        for carte, graphique in cartes:
            assert page.locator(f".carte-cadre[data-carte='{carte}']").count() == 1, carte   # la tuile porte aussi data-carte
            if graphique:
                attendre(lambda g=graphique: dessine(page, g))
        assert page.locator(".carte-origine").count() == 0, chemin
    page.goto(f"{base}#/bilan")
    page.wait_for_selector("[data-carte='analyse-claude'] #bi-analyse")
    assert page.locator("[data-carte='ce-qui-a-bouge'] #bi-ecarts").count() == 1
    assert not erreurs


# --- « Modifier la vue » ----------------------------------------------------------------------------------------------

def _vue(page):
    return page.eval_on_selector_all("#tb-cartes > [data-carte]", "l => l.map((x) => x.dataset.carte)")


def _definir_vue(page, vue):
    page.evaluate("""async (v) => { const r = await fetch('/api/preferences', {method: 'POST', headers: {'X-Pecule': '1',
        'Content-Type': 'application/json'}, body: JSON.stringify({cle: 'tableau_de_bord', valeur: JSON.stringify(v)})});
        if (!r.ok) throw new Error(await r.text()); }""", vue)


def _ajouter(page, carte):
    page.click("#tb-ajouter")
    page.wait_for_selector("#tb-catalogue[open]")
    page.click(f"#tb-catalogue [data-ajouter='{carte}']")
    attendre(lambda: carte in _vue(page))


def test_ajouter_les_cartes_preferees(ouvrir):
    from outils import dessine
    page, erreurs, capturer = ouvrir("tableau-de-bord", "#tb-cartes [data-carte='projection']")
    page.click("#tb-modifier")
    preferees = ["rythme", "postes-lourds", "calendrier", "analyse-claude", "schema-flux"]
    for carte in preferees:
        _ajouter(page, carte)
    assert _vue(page) == ORIGINE + preferees
    page.click("#tb-terminer")
    attendre(lambda: dessine(page, "#gr-rythme") and dessine(page, "#bu-sankey"))
    for carte in preferees:
        assert page.locator(f"[data-carte='{carte}'] .carte-origine").count() == 1, carte
    page.reload()
    page.wait_for_selector("#tb-cartes [data-carte='schema-flux'] #bu-sankey")
    assert _vue(page) == ORIGINE + preferees
    capturer("tableau-de-bord-compose")
    # elles sont toujours dans leur page
    page.goto(page.url.split("#")[0] + "#/graphiques")
    page.wait_for_selector("#gr-cartes [data-carte='rythme']")
    assert page.locator(".carte-origine").count() == 0
    assert not erreurs


def test_monter_descendre_retirer(ouvrir):
    page, erreurs, _ = ouvrir("tableau-de-bord", "#tb-cartes [data-carte='projection']")
    page.click("#tb-modifier")
    assert page.is_disabled("#tb-cartes > [data-carte='assistant'] [data-outil='avant']")
    assert page.is_disabled("#tb-cartes > [data-carte='projection'] [data-outil='apres']")
    page.click("#tb-cartes > [data-carte='indicateurs'] [data-outil='avant']")
    attendre(lambda: _vue(page)[1:3] == ["indicateurs", "reste-a-vivre"])
    page.click("#tb-cartes > [data-carte='indicateurs'] [data-outil='apres']")
    attendre(lambda: _vue(page)[1:3] == ["reste-a-vivre", "indicateurs"])
    page.click("#tb-cartes > [data-carte='rapprochement'] [data-outil='retirer']")
    attendre(lambda: "rapprochement" not in _vue(page))
    vue = page.evaluate("async () => (await (await fetch('/api/tableau-de-bord/cartes')).json()).vue")
    assert [t["type"] for t in vue["tuiles"]] == [c for c in ORIGINE if c != "rapprochement"]
    assert not erreurs


def test_revenir_a_la_vue_d_origine(ouvrir):
    page, erreurs, _ = ouvrir("tableau-de-bord", "#tb-cartes [data-carte='projection']")
    _definir_vue(page, ["rythme", "indicateurs"])
    page.reload()
    page.wait_for_selector("#tb-cartes [data-carte='rythme']")
    page.click("#tb-modifier")
    page.click("#tb-origine")
    attendre(lambda: _vue(page) == ORIGINE)
    assert page.evaluate("async () => (await (await fetch('/api/moi')).json()).preferences.tableau_de_bord") is None
    assert not erreurs


def test_catalogue_une_carte_deja_posee_reste_proposee(ouvrir):
    page, erreurs, _ = ouvrir("tableau-de-bord", "#tb-cartes [data-carte='projection']")
    page.click("#tb-modifier")
    page.click("#tb-ajouter")
    page.wait_for_selector("#tb-catalogue[open]")
    assert page.locator("#tb-catalogue section:not(.tb-libres) [data-ajouter]").count() == 39
    assert not page.is_disabled("#tb-catalogue [data-ajouter='projection']")
    assert "déjà sur le Tableau de bord" in page.inner_text("#tb-catalogue [data-ajouter='projection']")
    assert "déjà" not in page.inner_text("#tb-catalogue [data-ajouter='rythme']")
    for groupe in ("Graphiques", "Budget", "Charges", "Tendances", "Bilan", "Épargne", "Prévision"):
        assert groupe in page.inner_text("#tb-catalogue"), groupe
    assert not erreurs


def test_copie_identique_a_l_original(ouvrir):
    page, erreurs, _ = ouvrir("tableau-de-bord", "#tb-cartes [data-carte='projection']")
    _definir_vue(page, ["postes-lourds", "calendrier"])
    page.reload()
    page.wait_for_selector("#tb-cartes [data-carte='calendrier'] .rc-cal-grille")
    page.wait_for_selector("#tb-cartes [data-carte='postes-lourds'] #gr-postes canvas")
    copies = {c: page.inner_text(f"[data-carte='{c}'] .carte-corps") for c in ("postes-lourds", "calendrier")}
    base = page.url.split("#")[0]
    page.goto(f"{base}#/graphiques")
    page.wait_for_selector("#gr-cartes [data-carte='postes-lourds'] #gr-postes canvas")
    assert page.inner_text("[data-carte='postes-lourds'] .carte-corps") == copies["postes-lourds"]
    page.goto(f"{base}#/charges")
    page.wait_for_selector("[data-carte='calendrier'] .rc-cal-grille")
    assert page.inner_text("[data-carte='calendrier'] .carte-corps") == copies["calendrier"]
    assert not erreurs


def test_calendrier_copie_ne_change_pas_l_adresse(ouvrir):
    page, erreurs, _ = ouvrir("tableau-de-bord", "#tb-cartes [data-carte='projection']")
    _definir_vue(page, ["calendrier"])
    page.reload()
    page.wait_for_selector("#tb-cartes [data-carte='calendrier'] .rc-cal-grille")
    titre = page.inner_text("[data-carte='calendrier'] h2")
    page.click("[data-carte='calendrier'] .rc-cal-nav [data-mois]:first-child")
    attendre(lambda: page.inner_text("[data-carte='calendrier'] h2") != titre)
    assert page.url.endswith("#/tableau-de-bord")
    assert not erreurs


def test_une_carte_en_erreur_n_empeche_pas_les_autres(ouvrir):
    from outils import dessine
    page, erreurs, _ = ouvrir("tableau-de-bord", "#tb-cartes [data-carte='projection']")
    _definir_vue(page, ["rythme", "flux-compte"])
    page.route("**/api/graphiques*", lambda r: r.fulfill(status=500, body='{"detail": "panne inventée"}',
                                                         content_type="application/json"))
    page.reload()
    page.wait_for_selector("#tb-cartes [data-carte='rythme'] .msg")
    assert "Cette carte n'a pas pu s'afficher" in page.inner_text("[data-carte='rythme']")
    attendre(lambda: dessine(page, "#tb-g-flux"))
    erreurs.clear()     # l'erreur 500 voulue est notée dans la console


def test_vue_avec_carte_disparue(ouvrir):
    from pecule import config, db
    page, erreurs, _ = ouvrir("tableau-de-bord", "#tb-cartes [data-carte='projection']")
    _definir_vue(page, ["rythme"])
    conn = db.connecter(config.chemin_base())
    conn.execute("UPDATE preferences SET valeur = '[\"carte-disparue\",\"rythme\"]' WHERE cle = 'tableau_de_bord'")
    conn.close()
    page.reload()
    page.wait_for_selector("#tb-cartes [data-carte='rythme']")
    assert _vue(page) == ["rythme"]
    conn = db.connecter(config.chemin_base())
    conn.execute("UPDATE preferences SET valeur = '[\"carte-disparue\"]' WHERE cle = 'tableau_de_bord'")
    conn.close()
    page.reload()
    page.wait_for_selector("#tb-cartes [data-carte='projection']")
    assert _vue(page) == ORIGINE
    assert not erreurs


def test_vue_composee_au_telephone(ouvrir):
    page, erreurs, _ = ouvrir("tableau-de-bord", "#tb-cartes [data-carte='projection']")
    _definir_vue(page, ORIGINE[1:] + ["rythme", "calendrier", "schema-flux"])   # ancienne forme : sans la messagerie
    page.set_viewport_size({"width": 375, "height": 800})
    page.reload()
    page.wait_for_selector("#tb-cartes [data-carte='schema-flux'] #bu-sankey")
    page.click("#tb-modifier")
    page.wait_for_timeout(300)
    assert page.evaluate("document.documentElement.scrollWidth") <= 375
    assert page.locator("#tb-cartes > [data-carte='rythme'] [data-outil='avant']").is_visible()
    assert not erreurs
