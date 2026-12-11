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
    page.click("#st-accents [data-valeur='rose']")
    attendre(lambda: _var(page, "--accent") == palettes.ACCENTS["rose"]["clair"][0])
    page.reload()
    page.wait_for_selector("#st-palettes")
    assert _var(page, "--serie-1") == palettes.PALETTES["ocean"]["clair"][0]
    assert _var(page, "--accent") == palettes.ACCENTS["rose"]["clair"][0]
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
    assert page.locator("#st-accents [data-valeur]").count() == 6
    assert not erreurs


# --- le Tableau de bord en cartes -------------------------------------------------------------------------------------

ORIGINE = ["reste-a-vivre", "indicateurs", "douze-mois", "rapprochement", "flux-compte", "excedent", "socle-charges",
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
    assert ids == ["rythme", "revenus-au-solde", "postes-lourds", "socle-categorie", "fixe-variable", "depenses-identifiees"]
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
        "epargne": [("patrimoine", "#pa-graphique")],
        "prevision": [("solde-cumule", None)],
    }
    for chemin, cartes in attendus.items():
        page.goto(f"{base}#/{chemin}")
        page.wait_for_selector(f"[data-carte='{cartes[0][0]}']")
        for carte, graphique in cartes:
            assert page.locator(f"[data-carte='{carte}']").count() == 1, carte
            if graphique:
                attendre(lambda g=graphique: dessine(page, g))
        assert page.locator(".carte-origine").count() == 0, chemin
    page.goto(f"{base}#/bilan")
    page.wait_for_selector("[data-carte='analyse-claude'] #bi-analyse")
    assert page.locator("[data-carte='ce-qui-a-bouge'] #bi-ecarts").count() == 1
    assert not erreurs
