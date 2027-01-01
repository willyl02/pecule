"""Les tuiles qui glissent de mois en mois (0.15.0), sur la démo (journal à jour fin novembre, décembre en cours) :
les flèches ‹ › de la Projection du mois (mois passé réel, mois à venir projeté) et des deux tuiles annuelles (douze
mois qui glissent, les mois à venir en bande « Prévision ») ; la roue crantée reste dans le coin de sa tuile."""

from outils import attendre, dessine, series



def _libelle(page, carte):
    return page.inner_text(f"[data-carte='{carte}'] .tb-nav-libelle").strip()


def _cliquer(page, carte, sens):
    page.click(f"[data-carte='{carte}'] .tb-nav-btn[data-nav='{sens}']")


def test_projection_et_tuiles_glissent_de_mois_en_mois(ouvrir):
    page, erreurs, capturer = ouvrir("tableau-de-bord", "[data-carte='projection'] .tb-nav-libelle")
    attendre(lambda: dessine(page, "#tb-g-projection") and dessine(page, "#tb-g-flux") and dessine(page, "#tb-g-solde"))

    # La roue crantée dans le coin de la carte, à droite des flèches
    tuile = page.locator(".tuile", has=page.locator("[data-carte='projection']"))
    carte = tuile.locator(".carte-cadre").bounding_box()
    roue = tuile.locator(".tuile-roue").bounding_box()
    fleche = tuile.locator(".tb-nav-btn[data-nav='1']").bounding_box()
    assert carte["y"] <= roue["y"] <= carte["y"] + 12 and fleche["x"] + fleche["width"] <= roue["x"]

    # Projection : décembre en cours, janvier à venir, novembre passé, « Aujourd'hui » revient
    assert _libelle(page, "projection") == "décembre 2026"
    _cliquer(page, "projection", 1)
    attendre(lambda: _libelle(page, "projection") == "janvier 2027")
    assert "Mois à venir" in page.inner_text("#tb-projection")
    attendre(lambda: dessine(page, "#tb-g-projection"))
    _cliquer(page, "projection", -1)
    attendre(lambda: _libelle(page, "projection") == "décembre 2026")
    _cliquer(page, "projection", -1)
    attendre(lambda: _libelle(page, "projection") == "novembre 2026")
    assert "Mois passé" in page.inner_text("#tb-projection")
    assert "Mois terminé" in page.inner_text("#tb-a-venir")
    page.click("[data-carte='projection'] .tb-nav-retour")
    attendre(lambda: _libelle(page, "projection") == "décembre 2026")
    assert page.locator("[data-carte='projection'] .tb-nav-retour").is_hidden()

    # Revenus, dépenses et solde : l'année choisie, puis un mois de plus (janvier 2027 prévu)
    assert _libelle(page, "flux-compte") == "janv. – déc. 2026"
    _cliquer(page, "flux-compte", 1)
    attendre(lambda: _libelle(page, "flux-compte") == "févr. 2026 – janv. 2027")
    attendre(lambda: dessine(page, "#tb-g-flux") and "Solde projeté" in [s["nom"] for s in series(page, "#tb-g-flux")])
    zone = page.evaluate("""() => echarts.getInstanceByDom(document.querySelector('#tb-g-flux')).getOption()
        .series[0].markArea.data[0].map((d) => d.xAxis)""")
    assert zone == ["2027-01", "2027-01"]
    assert _libelle(page, "excedent") == "janv. – déc. 2026"     # chaque tuile glisse seule
    _cliquer(page, "excedent", -1)
    attendre(lambda: _libelle(page, "excedent") == "déc. 2025 – nov. 2026")
    assert not erreurs
    capturer("tuiles-glissantes")   # le changement de thème redessine les tuiles : en dernier


def _glisser(page, carte, dx):
    """Un glissement du doigt sur le corps de la tuile (dx < 0 : vers la gauche)."""
    page.evaluate("""([sel, dx]) => {
      const el = document.querySelector(sel);
      const r = el.getBoundingClientRect();
      const x = r.left + r.width / 2, y = r.top + 60;
      const touche = (cx) => new Touch({ identifier: 1, target: el, clientX: cx, clientY: y });
      el.dispatchEvent(new TouchEvent("touchstart", { bubbles: true, touches: [touche(x)], changedTouches: [touche(x)] }));
      el.dispatchEvent(new TouchEvent("touchend", { bubbles: true, touches: [], changedTouches: [touche(x + dx)] }));
    }""", [f"[data-carte='{carte}'] .carte-corps, [data-carte='{carte}'] .tb-graphique", dx])


def test_an_dernier_glisser_synchroniser_et_alerte_decouvert(ouvrir, tmp_path):
    import sqlite3
    page, erreurs, capturer = ouvrir("tableau-de-bord", "[data-carte='projection'] .tb-nav-libelle")
    attendre(lambda: dessine(page, "#tb-g-projection") and dessine(page, "#tb-g-flux") and dessine(page, "#tb-g-solde"))
    assert page.locator("#tb-alerte .tb-alerte-decouvert").count() == 0   # la démo ne passe pas sous zéro

    # Glisser du doigt vers la gauche : le mois suivant ; janvier 2027 montre en gris janvier 2026
    _glisser(page, "projection", -120)
    attendre(lambda: _libelle(page, "projection") == "janvier 2027")
    attendre(lambda: "Il y a un an" in [s["nom"] for s in series(page, "#tb-g-projection")])
    _glisser(page, "projection", 120)
    attendre(lambda: _libelle(page, "projection") == "décembre 2026")
    _glisser(page, "flux-compte", -120)
    attendre(lambda: _libelle(page, "flux-compte") == "févr. 2026 – janv. 2027")
    attendre(lambda: "Solde il y a un an" in [s["nom"] for s in series(page, "#tb-g-flux")])
    page.click("[data-carte='flux-compte'] .tb-nav-retour")
    attendre(lambda: _libelle(page, "flux-compte") == "janv. – déc. 2026")

    # Tout synchroniser : une flèche fait glisser les trois tuiles
    page.click("[data-carte='projection'] .tb-nav-lien")
    assert page.locator(".tb-nav-lien[aria-pressed='true']").count() == 3
    _cliquer(page, "excedent", 1)
    attendre(lambda: _libelle(page, "projection") == "janvier 2027" and _libelle(page, "flux-compte") == "févr. 2026 – janv. 2027"
             and _libelle(page, "excedent") == "févr. 2026 – janv. 2027")
    page.click("[data-carte='projection'] .tb-nav-retour")
    attendre(lambda: _libelle(page, "projection") == "décembre 2026" and _libelle(page, "excedent") == "janv. – déc. 2026")
    page.click("[data-carte='excedent'] .tb-nav-lien")
    assert page.locator(".tb-nav-lien[aria-pressed='true']").count() == 0

    # Un gros prélèvement en mars : le bandeau prévient et envoie la Projection en mars 2027
    base = sqlite3.connect(tmp_path / "donnees" / "pecule.db")
    base.execute("INSERT INTO charges (libelle, montant, periodicite, jour, premier_mois, projection)"
                 " VALUES ('Travaux Exemple', 9000000, 'Annuel', 10, 3, 1)")
    base.commit()
    base.close()
    page.reload()
    page.wait_for_selector("#tb-sous-titre b")                            # mars est trop loin : rien, sauf si on le demande
    assert page.locator("#tb-alerte .tb-alerte-decouvert").count() == 0
    page.goto(f"{page.url.split('#')[0]}#/reglages?section=alertes")
    assert page.is_checked("#al-form [name=decouvert][value='1']") and page.locator("#al-form [name=genre]:checked").count() == 9
    page.check("#al-form [name=decouvert][value='3']")
    page.wait_for_selector(".toast >> text=Alertes enregistrées")
    capturer("reglages-alertes")
    page.goto(f"{page.url.split('#')[0]}#/tableau-de-bord")
    page.wait_for_selector("#tb-alerte .tb-alerte-decouvert")
    texte = page.inner_text("#tb-alerte")
    assert "10 mars 2027" in texte and "au-delà du découvert autorisé" in texte
    page.click("#tb-alerte button")
    attendre(lambda: _libelle(page, "projection") == "mars 2027")
    capturer("tableau-de-bord-alerte")
    assert not erreurs
