"""Lot 9 « Mes tuiles » dans le navigateur, sur la démo : l'Apparence, puis les tuiles du Tableau de bord."""
from outils import attendre, dessine

from pecule import apparence, palettes

JETONS = ["--page", "--surface", "--surface-2", "--ink", "--ink-2", "--muted", "--hair", "--base", "--btn-ink",
          "--btn-text", "--accent", "--accent-ink"]


def _var(page, nom):
    return page.evaluate("(n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim()", nom)


def _en_ligne(page):
    """Les jetons posés en ligne sur <html> (ceux d'un style autre que Pécule)."""
    return page.evaluate("""() => { const s = document.documentElement.style; const r = {};
        for (let i = 0; i < s.length; i++) r[s[i]] = s.getPropertyValue(s[i]).trim(); return r; }""")


def _base(mode, style):
    return apparence.STYLES[mode][style]["base"]


def _preference(page, cle, valeur):
    page.evaluate("""([c, v]) => import('/static/js/api.js').then((m) => m.post('/api/preferences', {cle: c, valeur: v}))""",
                  [cle, valeur])


def _theme(page, valeur):
    page.click(f".segmented[data-cle='theme'] [data-valeur='{valeur}']")


# --- l'Apparence ------------------------------------------------------------------------------------------------------

def test_choisir_un_style_sombre(ouvrir):
    page, erreurs, capturer = ouvrir("reglages?section=affichage", "#st-style-sombre")
    _theme(page, "sombre")
    page.click("#st-style-sombre [data-style='ardoise']")
    attendre(lambda: _var(page, "--surface") == _base("sombre", "ardoise")["surface"])
    attendus = apparence.jetons(_base("sombre", "ardoise"), True)
    assert _var(page, "--surface-2") == attendus["--surface-2"]
    assert _en_ligne(page) == attendus
    assert page.get_attribute("#st-style-sombre [data-style='ardoise']", "aria-pressed") == "true"
    # au rechargement, le script d'index.html pose les jetons avant le premier dessin (pas d'éclair du style Pécule)
    page.add_init_script("""document.addEventListener('DOMContentLoaded', () => { window.__premier =
        getComputedStyle(document.documentElement).getPropertyValue('--surface').trim(); });""")
    page.reload()
    page.wait_for_selector("#st-style-sombre")
    assert page.evaluate("window.__premier") == _base("sombre", "ardoise")["surface"]
    assert _en_ligne(page) == attendus
    capturer("reglages-apparence")
    assert not erreurs


def test_style_suit_le_theme(ouvrir):
    page, erreurs, _ = ouvrir("reglages?section=affichage", "#st-style-clair")
    _theme(page, "clair")
    page.click("#st-style-clair [data-style='sable']")
    attendre(lambda: _var(page, "--surface") == _base("clair", "sable")["surface"])
    page.click("#st-style-sombre [data-style='encre']")
    attendre(lambda: page.get_attribute("#st-style-sombre [data-style='encre']", "aria-pressed") == "true")
    assert _en_ligne(page) == apparence.jetons(_base("clair", "sable"), False)
    _theme(page, "sombre")
    attendre(lambda: _en_ligne(page) == apparence.jetons(_base("sombre", "encre"), True))
    _theme(page, "auto")                                  # thème du système, sombre ici
    page.emulate_media(color_scheme="dark")
    attendre(lambda: _en_ligne(page) == apparence.jetons(_base("sombre", "encre"), True))
    page.emulate_media(color_scheme="light")
    attendre(lambda: _en_ligne(page) == apparence.jetons(_base("clair", "sable"), False))
    page.click("#st-style-clair [data-style='pecule']")
    page.click("#st-style-sombre [data-style='pecule']")
    attendre(lambda: _en_ligne(page) == {})
    assert _var(page, "--surface") == _base("clair", "pecule")["surface"]
    attendre(lambda: page.evaluate("localStorage.getItem('pecule-apparence-jetons')") is None)
    assert not erreurs


def test_style_personnalise(ouvrir):
    page, erreurs, _ = ouvrir("reglages?section=affichage", "#st-style-clair")
    _theme(page, "clair")
    page.click("#st-style-clair [data-style='perso']")
    editeur = "#st-perso-clair"
    page.wait_for_selector(f"{editeur} input[name=ink]")
    page.fill(f"{editeur} input[name=ink]", "#cccccc")
    attendre(lambda: page.locator(f"{editeur} .st-problemes li").count() > 0)
    assert "Le texte est trop pâle sur les cartes" in page.inner_text(f"{editeur} .st-problemes")
    assert page.is_disabled(f"{editeur} button.st-enregistrer")
    page.fill(f"{editeur} input[name=ink]", "#222222")
    attendre(lambda: page.locator(f"{editeur} .st-problemes li").count() == 0
             and not page.is_disabled(f"{editeur} button.st-enregistrer"))
    page.click(f"{editeur} button.st-enregistrer")
    attendre(lambda: _var(page, "--ink") == "#222222")
    assert page.get_attribute("#st-style-clair [data-style='perso']", "aria-pressed") == "true"
    assert not erreurs


def test_accent_du_lot_7_garde(ouvrir):
    page, erreurs, _ = ouvrir("reglages?section=affichage", "#st-style-clair")
    _theme(page, "clair")
    _preference(page, "accent", "rose")
    page.reload()
    page.wait_for_selector("#st-style-clair")
    attendre(lambda: _var(page, "--accent") == palettes.ACCENTS["rose"]["clair"][0])
    assert page.locator("#st-accents").count() == 0          # l'accent n'est plus proposé
    page.click("#st-style-clair [data-style='ciel']")
    attendre(lambda: _var(page, "--accent") == _base("clair", "ciel")["accent"])
    page.click("#st-style-clair [data-style='pecule']")
    attendre(lambda: _var(page, "--accent") == _base("clair", "pecule")["accent"])
    assert not erreurs


def test_apparence_au_telephone(ouvrir):
    page, erreurs, _ = ouvrir("reglages?section=affichage", "#st-style-clair")
    page.set_viewport_size({"width": 375, "height": 800})
    page.click("#st-style-sombre [data-style='perso']")
    page.wait_for_selector("#st-perso-sombre input[name=page]")
    page.wait_for_timeout(300)
    assert page.evaluate("document.documentElement.scrollWidth") <= 375
    assert page.locator("#st-style-clair [data-style]").count() == 5
    assert page.locator("#st-style-sombre [data-style]").count() == 5
    assert not erreurs


# --- le Tableau de bord en tuiles -------------------------------------------------------------------------------------

LARGEUR_JS = {"pleine": 12, "deux-tiers": 8, "moitie": 6, "tiers": 4}


def _tuiles(page):
    return page.eval_on_selector_all("#tb-cartes > .tuile", "l => l.map((x) => x.dataset.carte)")


def _vue_api(page):
    return page.evaluate("async () => (await (await fetch('/api/tableau-de-bord/cartes')).json()).vue.tuiles")


def _definir(page, valeur):
    import json
    _preference(page, "tableau_de_bord", json.dumps(valeur))


def _part(page, selecteur):
    """La largeur d'une tuile, en part de la grille (les écarts comptés avec la tuile)."""
    return page.evaluate("""(s) => { const g = document.querySelector('#tb-cartes'); const t = document.querySelector(s);
        const ecart = parseFloat(getComputedStyle(g).columnGap) || 0;
        return (t.getBoundingClientRect().width + ecart) / (g.getBoundingClientRect().width + ecart); }""", selecteur)


def test_vue_0_8_reprise_a_l_identique(ouvrir):
    page, erreurs, _ = ouvrir("tableau-de-bord", "#tb-cartes [data-carte='projection']")
    _definir(page, ["rythme", "douze-mois", "rapprochement"])
    page.reload()
    page.wait_for_selector("#tb-cartes > [data-carte='rapprochement']")
    assert _tuiles(page) == ["rythme", "douze-mois", "rapprochement"]
    for carte, part in (("rythme", 1), ("douze-mois", 8 / 12), ("rapprochement", 4 / 12)):
        assert abs(_part(page, f"#tb-cartes > [data-carte='{carte}']") - part) < 0.01, carte
    assert not erreurs


def test_largeurs_par_defaut_identiques(ouvrir):
    page, erreurs, _ = ouvrir("tableau-de-bord", "#tb-cartes [data-carte='projection']")
    js = dict(page.evaluate("() => import('/static/js/cartes/index.js').then((m) => m.toutes().map((c) => [c.id, c.largeur]))"))
    types = page.evaluate("async () => (await (await fetch('/api/tableau-de-bord/cartes')).json()).types")
    cartes = [t for t in types if t["page"]]
    assert len(cartes) == 28
    for t in cartes:
        assert t["largeur"] == LARGEUR_JS[js[t["type"]]], t["type"]
    assert not erreurs


def test_barre_d_outils(ouvrir):
    page, erreurs, capturer = ouvrir("tableau-de-bord", "#tb-cartes [data-carte='projection']")
    page.click("#tb-modifier")
    tuile = "#tb-cartes > [data-carte='projection']"
    assert page.get_attribute(f"{tuile} .tuile-outils", "role") == "toolbar"
    assert page.inner_text(f"{tuile} [data-valeur='largeur']").endswith("100 %")
    assert page.inner_text(f"{tuile} [data-valeur='hauteur']").endswith("Auto")
    assert page.is_disabled(f"{tuile} [data-outil='largeur+']") and not page.is_disabled(f"{tuile} [data-outil='hauteur-']")
    assert page.get_attribute(f"{tuile} [data-outil='regler']", "aria-label") == "Régler la tuile « Projection du mois »"
    page.click(f"{tuile} [data-outil='avant']")
    attendre(lambda: _tuiles(page)[-2:] == ["projection", "socle-charges"])
    page.click(f"{tuile} [data-outil='largeur-']")
    attendre(lambda: page.inner_text(f"{tuile} [data-valeur='largeur']").endswith("75 %"))
    page.click(f"{tuile} [data-outil='largeur-']")
    attendre(lambda: page.inner_text(f"{tuile} [data-valeur='largeur']").endswith("66 %"))
    # au dixième : depuis « Auto », « + » part de la hauteur que la tuile a à l'écran
    page.click(f"{tuile} [data-outil='hauteur+']")
    attendre(lambda: next(t for t in _vue_api(page) if t["type"] == "projection")["h"] != 0)
    h1 = next(t for t in _vue_api(page) if t["type"] == "projection")["h"]
    assert 0.5 <= h1 <= 8 and round(h1 * 10) == h1 * 10
    page.click(f"{tuile} [data-outil='hauteur-']")
    page.wait_for_selector(f"{tuile} [data-valeur='hauteur']")
    attendre(lambda: next(t for t in _vue_api(page) if t["type"] == "projection")["h"] == round(h1 * 10 - 1) / 10)
    attendre(lambda: page.inner_text(f"{tuile} [data-valeur='hauteur']").endswith(str(round(h1 * 10 - 1) / 10).replace(".", ",").removesuffix(",0")))
    projection = next(t for t in _vue_api(page) if t["type"] == "projection")
    assert projection["w"] == 8
    assert page.locator("#tb-compte").inner_text() == "9 tuiles"   # 0.9.3 : la messagerie Claude en tête
    capturer("tableau-de-bord-edition")
    page.click(f"{tuile} [data-outil='retirer']")
    attendre(lambda: "projection" not in _tuiles(page))
    assert "projection" not in [t["type"] for t in _vue_api(page)]
    assert not erreurs


def test_hauteur_fixe_fait_defiler(ouvrir):
    page, erreurs, _ = ouvrir("tableau-de-bord", "#tb-cartes [data-carte='projection']")
    _definir(page, {"version": 2, "tuiles": [{"type": "douze-mois", "w": 12, "h": 2}]})
    page.reload()
    page.wait_for_selector("#tb-cartes > [data-carte='douze-mois'] #tb-mois")
    mesures = page.evaluate("""() => { const t = document.querySelector('#tb-cartes > .tuile');
        const ecart = parseFloat(getComputedStyle(document.querySelector('#tb-cartes')).rowGap) || 0;
        return {h: t.getBoundingClientRect().height, attendu: 2 * 120 + ecart, defile: t.scrollHeight > t.clientHeight}; }""")
    assert abs(mesures["h"] - mesures["attendu"]) < 1.5
    assert mesures["defile"]
    assert not erreurs


def test_glisser_deposer(ouvrir):
    page, erreurs, _ = ouvrir("tableau-de-bord", "#tb-cartes [data-carte='projection']")
    _definir(page, ["rythme", "excedent", "flux-compte"])
    page.reload()
    page.wait_for_selector("#tb-cartes > [data-carte='flux-compte']")
    page.click("#tb-modifier")
    page.wait_for_selector("#tb-cartes > [data-carte='rythme'] .tuile-outils")
    # les tuiles finies de dessiner : la mise en page ne bouge plus sous la souris
    attendre(lambda: dessine(page, "#tb-g-flux") and dessine(page, "#tb-g-solde") and dessine(page, "#gr-rythme"))
    cible = page.locator("#tb-cartes > [data-carte='excedent']").bounding_box()
    page.drag_and_drop("#tb-cartes > [data-carte='flux-compte'] .tuile-outils", "#tb-cartes > [data-carte='excedent']",
                       target_position={"x": 10, "y": cible["height"] / 2})
    attendre(lambda: _tuiles(page) == ["rythme", "flux-compte", "excedent"])
    page.drag_and_drop("#tb-cartes > [data-carte='rythme'] .tuile-outils", "#tb-cartes > [data-carte='excedent']",
                       target_position={"x": cible["width"] - 10, "y": cible["height"] / 2})
    attendre(lambda: _tuiles(page) == ["flux-compte", "excedent", "rythme"])
    assert [t["type"] for t in _vue_api(page)] == ["flux-compte", "excedent", "rythme"]
    assert not erreurs


def test_titre_et_chiffres_des_indicateurs(ouvrir):
    page, erreurs, _ = ouvrir("tableau-de-bord", "#tb-cartes [data-carte='projection']")
    page.wait_for_selector("#tb-cartes > [data-carte='douze-mois'] #tb-mois")
    avant = page.inner_text("#tb-cartes > [data-carte='douze-mois']")
    page.click("#tb-modifier")
    page.click("#tb-cartes > [data-carte='indicateurs'] [data-outil='regler']")
    page.wait_for_selector("#tb-reglage[open]")
    assert page.get_attribute("#tb-reglage input[name=titre]", "placeholder") == "Indicateurs de l'année"
    page.fill("#tb-reglage input[name=titre]", "Mon année")
    for case in page.locator("#tb-reglage input[name=chiffre]").all():
        if case.get_attribute("value") not in ("solde", "revenus", "depenses"):
            case.uncheck()
    ligne = "#tb-reglage [data-chiffre='solde']"
    page.click(f"{ligne} [data-monter]")
    page.click(f"{ligne} [data-monter]")
    page.click("#tb-reglage button[type=submit]")
    attendre(lambda: page.locator("#tb-cartes > [data-carte='indicateurs'] .tb-tuile").count() == 3)
    ordre = page.eval_on_selector_all("#tb-cartes > [data-carte='indicateurs'] .tb-tuile", "l => l.map((x) => x.dataset.indicateur)")
    assert ordre == ["solde", "revenus", "depenses"]
    assert page.inner_text("#tb-cartes > [data-carte='indicateurs'] .tuile-titre") == "Mon année"
    indicateurs = next(t for t in _vue_api(page) if t["type"] == "indicateurs")
    assert indicateurs["titre"] == "Mon année" and indicateurs["reglages"]["chiffres"] == ["solde", "revenus", "depenses"]
    page.click("#tb-terminer")
    page.wait_for_selector("#tb-modifier")
    page.wait_for_selector("#tb-cartes > [data-carte='douze-mois'] #tb-mois")
    assert page.inner_text("#tb-cartes > [data-carte='douze-mois']") == avant
    # aucun chiffre : le serveur refuse, le dialogue le dit et reste ouvert
    page.click("#tb-modifier")
    page.click("#tb-cartes > [data-carte='indicateurs'] [data-outil='regler']")
    page.wait_for_selector("#tb-reglage[open]")
    for case in page.locator("#tb-reglage input[name=chiffre]").all():
        case.uncheck()
    page.click("#tb-reglage button[type=submit]")
    page.wait_for_selector("#tb-reglage .msg:not([hidden])")
    assert "Indicateurs : au moins un chiffre." in page.inner_text("#tb-reglage .msg")
    erreurs.clear()     # le refus (400) est noté dans la console


def test_meme_carte_deux_fois(ouvrir):
    from outils import dessine
    page, erreurs, _ = ouvrir("tableau-de-bord", "#tb-cartes [data-carte='projection']")
    _definir(page, ["rythme"])
    page.reload()
    page.wait_for_selector("#tb-cartes > [data-carte='rythme']")
    page.click("#tb-modifier")
    page.click("#tb-ajouter")
    page.wait_for_selector("#tb-catalogue[open]")
    page.click("#tb-catalogue [data-ajouter='rythme']")
    attendre(lambda: _tuiles(page) == ["rythme", "rythme"])
    ids = page.eval_on_selector_all("#tb-cartes > .tuile", "l => l.map((x) => x.dataset.tuile)")
    assert len(set(ids)) == 2
    attendre(lambda: page.locator("#tb-cartes > [data-carte='rythme'] canvas").count() >= 2)
    page.click(f"#tb-cartes > [data-tuile='{ids[1]}'] [data-outil='largeur-']")
    attendre(lambda: [t["w"] for t in _vue_api(page)] == [12, 9])
    attendre(lambda: dessine(page, f"#tb-cartes > [data-tuile='{ids[0]}'] #gr-rythme"))
    assert not erreurs


def test_edition_au_telephone(ouvrir):
    page, erreurs, _ = ouvrir("tableau-de-bord", "#tb-cartes [data-carte='projection']")
    page.set_viewport_size({"width": 375, "height": 800})
    page.click("#tb-modifier")
    page.wait_for_selector("#tb-cartes > [data-carte='indicateurs'] .tuile-outils")
    page.wait_for_timeout(300)
    assert page.evaluate("document.documentElement.scrollWidth") <= 375
    outils = page.locator("#tb-cartes > [data-carte='indicateurs'] .tuile-outils [data-outil]")
    for i in range(outils.count()):
        boite = outils.nth(i).bounding_box()
        assert boite["x"] >= 0 and boite["x"] + boite["width"] <= 375 and boite["height"] >= 28
    page.click("#tb-cartes > [data-carte='indicateurs'] [data-outil='regler']")
    page.wait_for_selector("#tb-reglage[open]")
    boite = page.locator("#tb-reglage").bounding_box()
    assert boite["x"] >= 0 and boite["x"] + boite["width"] <= 375
    page.click("#tb-reglage [data-action='annuler']")
    page.click("#tb-cartes > [data-carte='indicateurs'] [data-outil='largeur-']")
    attendre(lambda: page.inner_text("#tb-cartes > [data-carte='indicateurs'] [data-valeur='largeur']").endswith("75 %"))
    assert not erreurs


# --- les tuiles libres ------------------------------------------------------------------------------------------------

def _elements(page):
    return page.evaluate("async () => (await (await fetch('/api/tuiles/elements')).json())")


def _ouvrir_ajout(page, type_):
    page.click("#tb-modifier")
    page.click("#tb-ajouter")
    page.wait_for_selector("#tb-catalogue[open]")
    assert "Tuiles libres" in page.inner_text("#tb-catalogue")
    page.click(f"#tb-catalogue .tb-libres [data-ajouter='{type_}']")
    page.wait_for_selector("#tb-reglage[open]")


def _choisir(page, cle):
    page.click("#tb-reglage [data-ajouter-element]")
    page.wait_for_selector("#tb-element[open]")
    page.click(f'#tb-element [data-cle="{cle}"]')
    page.wait_for_selector("#tb-element", state="detached")
    attendre(lambda: page.locator(f'#tb-reglage [data-cle="{cle}"]').count() == 1)


def _post(page, url, corps):
    return page.evaluate("""([u, c]) => import('/static/js/api.js').then((m) => m.post(u, c))""", [url, corps])


def test_ajouter_une_courbe(ouvrir):
    from outils import series
    page, erreurs, capturer = ouvrir("tableau-de-bord", "#tb-cartes [data-carte='projection']")
    d = _elements(page)
    sous = next(s for s in d["sous_categories"] if s["categorie"] != d["categories"][0]["nom"])
    categorie = d["categories"][0]["nom"]
    _ouvrir_ajout(page, "courbe")
    _choisir(page, f"categorie:{categorie}")
    _choisir(page, f"sous_categorie:{sous['categorie']} › {sous['nom']}")
    page.select_option("#tb-reglage select[name=style]", "barres")
    page.click("#tb-reglage button[type=submit]")
    selecteur = "#tb-cartes > [data-carte='courbe'] .tl-graphique"
    page.wait_for_selector(f"{selecteur} canvas")
    lues = series(page, selecteur)
    assert [(s["nom"], s["type"], s["valeurs"]) for s in lues] == [
        (categorie, "bar", 12), (f"{sous['categorie']} › {sous['nom']}", "bar", 12)]
    assert page.locator("#tb-cartes > [data-carte='courbe'] .tl-legende li").count() == 2
    assert page.inner_text("#tb-cartes > [data-carte='courbe'] h2") == f"{categorie} et {sous['categorie']} › {sous['nom']}"
    tuile = next(t for t in _vue_api(page) if t["type"] == "courbe")
    attendu = _post(page, "/api/tuiles/serie", {"elements": tuile["reglages"]["elements"], "regroupement": "mois",
                                                "periode": "annee", "annee": 2026})
    donnees = page.evaluate(f"""() => echarts.getInstanceByDom(document.querySelector("{selecteur}")).getOption()
        .series.map((s) => s.data)""")
    assert donnees == [s["valeurs"] for s in attendu["series"]]
    page.click("#tb-terminer")
    page.wait_for_selector(f"{selecteur} canvas")
    capturer("tableau-de-bord-courbe")
    assert not erreurs


def test_courbe_libelle_contenant(ouvrir):
    page, erreurs, _ = ouvrir("tableau-de-bord", "#tb-cartes [data-carte='projection']")
    _ouvrir_ajout(page, "courbe")
    page.click("#tb-reglage [data-ajouter-element]")
    page.wait_for_selector("#tb-element[open]")
    page.fill("#tb-element input[name=texte]", "x")
    page.click("#tb-element [data-action=texte]")
    assert "au moins 2 caractères" in page.inner_text("#tb-element .tl-texte .msg")
    page.fill("#tb-element input[name=texte]", "  Carte   Exemple ")
    page.click("#tb-element [data-action=texte]")
    page.wait_for_selector("#tb-element", state="detached")
    page.click("#tb-reglage button[type=submit]")
    page.wait_for_selector("#tb-cartes > [data-carte='courbe'] .tl-graphique canvas")
    tuile = next(t for t in _vue_api(page) if t["type"] == "courbe")
    assert tuile["reglages"]["elements"] == [{"genre": "libelle", "texte": "Carte Exemple"}]
    assert page.inner_text("#tb-cartes > [data-carte='courbe'] h2") == "« Carte Exemple »"
    assert not erreurs


def test_ajout_annule(ouvrir):
    page, erreurs, _ = ouvrir("tableau-de-bord", "#tb-cartes [data-carte='projection']")
    avant = _vue_api(page)
    _ouvrir_ajout(page, "courbe")
    _choisir(page, "ensemble:depenses")
    page.click("#tb-reglage [data-action='annuler']")
    page.wait_for_timeout(300)
    assert _vue_api(page) == avant
    assert "courbe" not in _tuiles(page)
    # sans élément, le serveur refuse : le dialogue le dit et reste ouvert
    page.click("#tb-ajouter")
    page.wait_for_selector("#tb-catalogue[open]")
    page.click("#tb-catalogue .tb-libres [data-ajouter='courbe']")
    page.wait_for_selector("#tb-reglage[open]")
    page.click("#tb-reglage button[type=submit]")
    page.wait_for_selector("#tb-reglage .msg:not([hidden])")
    assert "Courbe ou barres : de 1 à 5 éléments." in page.inner_text("#tb-reglage .msg")
    assert _vue_api(page) == avant
    erreurs.clear()     # le refus (400) est noté dans la console


def test_ajouter_un_chiffre(ouvrir):
    page, erreurs, capturer = ouvrir("tableau-de-bord", "#tb-cartes [data-carte='projection']")
    _ouvrir_ajout(page, "chiffre")
    _choisir(page, "ensemble:depenses")
    page.select_option("#tb-reglage select[name=periode]", "annee")
    page.click("#tb-reglage button[type=submit]")
    page.wait_for_selector("#tb-cartes > [data-carte='chiffre'] .tl-valeur")
    attendu = _post(page, "/api/tuiles/chiffre", {"element": {"genre": "ensemble", "nom": "depenses"}, "periode": "annee"})
    euros = page.evaluate("(v) => import('/static/js/format.js').then((m) => m.euros(v))", attendu["valeur"])
    assert page.inner_text("#tb-cartes > [data-carte='chiffre'] .tl-valeur") == euros
    ecart = page.inner_text("#tb-cartes > [data-carte='chiffre'] .tl-ecart")
    if attendu["evolution"] is None:
        assert ecart == "pas de comparaison"
    else:
        assert ("en hausse" in ecart) == (attendu["evolution"] > 0) and "sur un an" in ecart
    assert page.inner_text("#tb-cartes > [data-carte='chiffre'] h2") == "Dépenses"
    assert page.inner_text("#tb-cartes > [data-carte='chiffre'] .tl-periode").startswith("du 1er janvier au ")
    tuile = next(t for t in _vue_api(page) if t["type"] == "chiffre")
    assert (tuile["w"], tuile["h"]) == (3, 0)
    page.click("#tb-terminer")
    page.wait_for_selector("#tb-cartes > [data-carte='chiffre'] .tl-valeur")
    capturer("tableau-de-bord-chiffre")
    assert not erreurs


def test_tuile_element_introuvable(ouvrir):
    from outils import series
    page, erreurs, _ = ouvrir("tableau-de-bord", "#tb-cartes [data-carte='projection']")
    presente = _elements(page)["categories"][0]["nom"]
    _definir(page, {"version": 2, "tuiles": [{"type": "courbe", "w": 6, "h": 3, "reglages": {"elements": [
        {"genre": "categorie", "nom": "Disparue Exemple"}, {"genre": "categorie", "nom": presente}]}}]})
    page.reload()
    tuile = "#tb-cartes > [data-carte='courbe']"
    page.wait_for_selector(f"{tuile} .tl-introuvable")
    assert "Élément introuvable : Disparue Exemple" in page.inner_text(f"{tuile} .tl-introuvable")
    page.wait_for_selector(f"{tuile} .tl-graphique canvas")
    assert [s["nom"] for s in series(page, f"{tuile} .tl-graphique")] == [presente]
    # la couleur suit l'élément : la présente garde la deuxième teinte
    assert page.evaluate(f"""() => echarts.getInstanceByDom(document.querySelector("{tuile} .tl-graphique"))
        .getOption().series[0].itemStyle.color""") == _var(page, "--serie-2")
    page.click(f"{tuile} .tl-introuvable [data-regler]")
    page.wait_for_selector("#tb-reglage[open]")
    attendre(lambda: page.locator("#tb-reglage .tl-elements li").count() == 2)
    assert not erreurs


def test_reglage_tuile_libre_telephone(ouvrir):
    page, erreurs, _ = ouvrir("tableau-de-bord", "#tb-cartes [data-carte='projection']")
    page.set_viewport_size({"width": 375, "height": 800})
    _ouvrir_ajout(page, "chiffre")
    page.click("#tb-reglage [data-ajouter-element]")
    page.wait_for_selector("#tb-element[open]")
    page.fill("#tb-element input[type=search]", "depens")
    boite = page.locator("#tb-element").bounding_box()
    assert boite["x"] >= 0 and boite["x"] + boite["width"] <= 375
    assert page.locator('#tb-element [data-cle="ensemble:revenus"]').is_hidden()
    page.click('#tb-element [data-cle="ensemble:depenses"]')
    page.wait_for_selector("#tb-element", state="detached")
    page.click("#tb-reglage button[type=submit]")
    page.wait_for_selector("#tb-cartes > [data-carte='chiffre'] .tl-valeur")
    page.wait_for_timeout(300)
    assert page.evaluate("document.documentElement.scrollWidth") <= 375
    assert not erreurs
