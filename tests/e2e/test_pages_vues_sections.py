"""Les sections se composent comme le Tableau de bord (0.10.7) : chaque tuile a sa roue crantée (titre, réglages,
largeur, hauteur), et « Modifier la vue » déplace, retire, ajoute ou remet la vue d'origine, zone par zone."""
from outils import attendre, dessine


def _tuiles(page, zone):
    return page.evaluate(f"""() => [...document.querySelectorAll('[data-zone="{zone}"] > .tuile')]
        .map((t) => [t.dataset.carte, Number(t.dataset.w), t.style.getPropertyValue('--h')])""")


def test_chaque_tuile_a_sa_roue_crantee(ouvrir):
    page, erreurs, _ = ouvrir("tableau-de-bord", "#tb-cartes [data-carte='projection']")
    n = page.locator("#tb-cartes > .tuile").count()
    assert page.locator("#tb-cartes > .tuile > .tuile-roue").count() == n > 0
    page.click("#tb-cartes > [data-carte='projection'] > .tuile-roue")
    page.wait_for_selector("#tb-reglage[open]")
    page.select_option("#tb-reglage [name=w]", "6")
    page.click("#tb-reglage button[type=submit]")
    attendre(lambda: page.get_attribute("#tb-cartes > [data-carte='projection']", "data-w") == "6")
    # en édition, la barre d'outils remplace la roue du coin
    page.click("#tb-modifier")
    page.wait_for_selector("#tb-cartes .tuile-outils")
    assert not page.locator("#tb-cartes .tuile-roue").first.is_visible()
    assert not erreurs


def test_reglages_et_taille_d_une_tuile_de_section(ouvrir):
    page, erreurs, capturer = ouvrir("graphiques", "[data-zone='graphiques'] > [data-carte='rythme']")
    assert [t[0] for t in _tuiles(page, "graphiques")] == ["rythme", "revenus-au-solde", "postes-lourds", "socle-categorie",
                                                          "fixe-variable", "depenses-identifiees"]
    assert [t[1] for t in _tuiles(page, "graphiques")] == [12, 12, 6, 6, 6, 6]
    assert page.locator("[data-zone='graphiques'] > .tuile > .tuile-roue").count() == 6
    page.click("[data-zone='graphiques'] > [data-carte='rythme'] > .tuile-roue")
    page.wait_for_selector("#vue-reglage[open]")
    assert page.input_value("#vue-reglage [name=negatif]") == "couleur"   # les réglages propres de la tuile
    page.select_option("#vue-reglage [name=decouvert]", "masquer")
    page.fill("#vue-reglage [name=titre]", "Mon année")
    page.select_option("#vue-reglage [name=w]", "8")
    page.fill("#vue-reglage [name=h]", "4.5")
    page.click("#vue-reglage button[type=submit]")
    attendre(lambda: _tuiles(page, "graphiques")[0] == ["rythme", 8, "4.5"])
    page.reload()
    page.wait_for_selector("[data-zone='graphiques'] > [data-carte='rythme'] .tuile-titre")
    assert _tuiles(page, "graphiques")[0] == ["rythme", 8, "4.5"]
    assert page.inner_text("[data-zone='graphiques'] > [data-carte='rythme'] .tuile-titre") == "Mon année"
    attendre(lambda: dessine(page, "#gr-jour"))
    marque = page.evaluate("() => echarts.getInstanceByDom(document.querySelector('#gr-jour')).getOption().series[0].markLine")
    assert not marque or not marque.get("data")                      # « Découvert autorisé : ne pas la montrer »
    capturer("section-graphiques-reglee")
    assert not erreurs


def test_modifier_la_vue_d_une_section(ouvrir):
    page, erreurs, capturer = ouvrir("tendances", "[data-zone='tendances'] > [data-carte='pareto']")
    page.click(".vue-outils [data-vue='modifier']")
    page.wait_for_selector("[data-zone='tendances'] .tuile-outils")
    assert page.locator("[data-zone='tendances'] > .tuile .tuile-outils").count() == 3
    capturer("section-tendances-edition")
    # retirer la règle 50/30/20, faire passer la moyenne mobile devant
    page.click("[data-zone='tendances'] > [data-carte='regle-5030'] [data-outil='retirer']")
    attendre(lambda: [t[0] for t in _tuiles(page, "tendances")] == ["pareto", "moyenne-mobile"])
    page.click("[data-zone='tendances'] > [data-carte='moyenne-mobile'] [data-outil='avant']")
    attendre(lambda: [t[0] for t in _tuiles(page, "tendances")] == ["moyenne-mobile", "pareto"])
    # ajouter une carte d'une autre page : elle garde son lien vers sa page
    page.click("[data-zone='tendances'] [data-zone-ajouter]")
    page.wait_for_selector("#vue-catalogue[open]")
    assert "déjà ici" in page.inner_text("#vue-catalogue [data-ajouter='pareto']")
    page.click("#vue-catalogue [data-ajouter='excedent']")
    attendre(lambda: [t[0] for t in _tuiles(page, "tendances")] == ["moyenne-mobile", "pareto", "excedent"])
    assert page.locator("[data-zone='tendances'] > [data-carte='excedent'] .carte-origine").count() == 1
    # terminer : plus d'outils, la composition reste ; la vue d'origine la remet
    page.click(".vue-outils [data-vue='terminer']")
    page.wait_for_selector(".vue-outils [data-vue='modifier']")
    attendre(lambda: [t[0] for t in _tuiles(page, "tendances")] == ["moyenne-mobile", "pareto", "excedent"])
    assert page.locator("[data-zone='tendances'] .tuile-outils").count() == 0
    page.click(".vue-outils [data-vue='modifier']")
    page.click(".vue-outils [data-vue='origine']")   # le confirm est accepté par la fixture
    attendre(lambda: [t[0] for t in _tuiles(page, "tendances")] == ["pareto", "moyenne-mobile", "regle-5030"])
    assert not erreurs


def test_zone_videe_reste_vide_et_se_remplit(ouvrir):
    page, erreurs, _ = ouvrir("budget", "[data-zone='budget'] > [data-carte='schema-flux']")
    page.click(".vue-outils [data-vue='modifier']")
    for reste, carte in ((2, "budgets-mois"), (1, "qui-achete"), (0, "schema-flux")):
        page.click(f"[data-zone='budget'] > [data-carte='{carte}'] [data-outil='retirer']")
        attendre(lambda: page.locator("[data-zone='budget'] > .tuile").count() == reste)
    page.click(".vue-outils [data-vue='terminer']")
    page.wait_for_selector(".vue-outils [data-vue='modifier']")
    attendre(lambda: page.locator("#bu-table tbody tr").count() > 0)
    assert page.locator("[data-zone='budget'] > .tuile").count() == 0
    page.click(".vue-outils [data-vue='modifier']")
    page.click("[data-zone='budget'] [data-zone-ajouter]")
    page.click("#vue-catalogue [data-ajouter='schema-flux']")
    attendre(lambda: page.locator("[data-zone='budget'] > [data-carte='schema-flux']").count() == 1)
    assert not erreurs
