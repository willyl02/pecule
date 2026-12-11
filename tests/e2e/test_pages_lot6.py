"""Lot 6 « Voir clair » dans le navigateur, sur la démo : reste à vivre, 50/30/20 mois par mois, calendrier,
patrimoine, bilan du mois."""
import re

from outils import attendre, dessine, series


def _api(page, url):
    return page.evaluate("async (u) => (await fetch(u)).json()", url)


def _euros(centimes):
    """Le montant tel que l'interface l'écrit (« 1 234,56 »), en expression régulière (espaces insécables)."""
    entier, cents = divmod(abs(centimes), 100)
    groupes = f"{entier:,}".replace(",", r"\s")
    return rf"{'-' if centimes < 0 else ''}{groupes},{cents:02d}"


# --- Tableau de bord : le reste à vivre ------------------------------------------------------------------------------

def test_reste_a_vivre_s_affiche(ouvrir):
    page, erreurs, capturer = ouvrir("tableau-de-bord", "#tb-reste")
    r = _api(page, "/api/tableau-de-bord?annee=2026")["projection"]["reste_a_vivre"]
    texte = page.inner_text("#tb-reste")
    assert "Reste à vivre ce mois-ci" in texte
    assert re.search(_euros(r["montant"]), texte)
    jour, mois = int(r["jusqu_au"][8:10]), r["jusqu_au"][5:7]
    assert f"d'ici le {jour} " in texte or "entièrement relevé" in texte or "sous ce que tu veux garder" in texte
    # le bandeau vient avant les tuiles de l'année
    assert page.evaluate("document.querySelector('#tb-reste').compareDocumentPosition("
                         "document.querySelector('.tb-tuiles')) & Node.DOCUMENT_POSITION_FOLLOWING") > 0
    capturer("reste-a-vivre")
    assert not erreurs


def test_modifier_le_solde_a_garder(ouvrir):
    page, erreurs, _ = ouvrir("tableau-de-bord", "#tb-reste")
    avant = _api(page, "/api/tableau-de-bord?annee=2026")["projection"]["reste_a_vivre"]["montant"]
    page.click("#tb-reste [data-action=plancher]")
    page.fill("#tb-plancher [name=valeur]", "200")
    page.click("#tb-plancher button[type=submit]")
    attendre(lambda: _api(page, "/api/tableau-de-bord?annee=2026")["projection"]["reste_a_vivre"]["montant"]
             == avant - 20000)
    attendre(lambda: re.search(_euros(avant - 20000), page.inner_text("#tb-reste")) is not None)
    [h] = [x for x in _api(page, "/api/hypotheses") if x["cle"] == "solde_plancher"]
    assert (h["libelle"], h["valeur"]) == ("Solde à garder en fin de mois (€)", 200)
    assert re.search(_euros(20000), page.inner_text("#tb-reste"))
    assert not erreurs


# --- Tendances : 50/30/20 mois par mois -------------------------------------------------------------------------------

def test_5030_mois_par_mois(ouvrir):
    page, erreurs, capturer = ouvrir("tendances", "#td-g-5030-mois")
    attendre(lambda: dessine(page, "#td-g-5030-mois"))
    noms = [s["nom"] for s in series(page, "#td-g-5030-mois") if s["type"] == "bar"]
    assert noms == ["Besoin", "Envie", "Épargne", "Non classé"]
    mois = page.evaluate("echarts.getInstanceByDom(document.querySelector('#td-g-5030-mois')).getOption().xAxis[0].data")
    assert len(mois) == 12
    legende = page.inner_text("#td-5030-mois-legende")
    assert all(n in legende for n in ("Besoin", "Envie", "Épargne", "Non classé"))
    capturer("tendances-5030-mois")
    assert not erreurs


# --- Charges : le calendrier du mois ---------------------------------------------------------------------------------

def test_calendrier_s_affiche(ouvrir):
    page, erreurs, capturer = ouvrir("charges?mois=2026-11", "#rc-calendrier .rc-cal-grille")
    m = _api(page, "/api/charges/calendrier?mois=2026-11")
    assert "novembre 2026" in page.inner_text("#rc-calendrier h2")
    nombres = page.eval_on_selector_all("#rc-calendrier .rc-cal-grille .rc-cal-jour[data-jour]",
                                        "l => l.map((x) => Number(x.dataset.nb))")
    assert len(nombres) == 30 and sum(nombres) == sum(len(j["echeances"]) for j in m["jours"])
    resume = page.inner_text("#rc-cal-resume")
    assert m["plus_charge"] and f"le {m['plus_charge']['jour']}" in resume
    assert re.search(_euros(m["sorties"]), resume)
    for libelle in m["sans_jour"]:
        assert libelle in page.inner_text("#rc-cal-sans-jour")
    # le premier jour est décalé selon le jour de la semaine
    assert page.locator("#rc-calendrier .rc-cal-grille .rc-cal-vide").count() == m["premier_jour"]
    assert page.locator("#rc-calendrier .rc-cal-legende").count() == 1
    capturer("charges-calendrier")
    assert not erreurs


def test_calendrier_navigation(ouvrir):
    page, erreurs, _ = ouvrir("charges?mois=2026-11", "#rc-calendrier .rc-cal-grille")
    page.click("#rc-calendrier [data-mois='2026-10']")
    attendre(lambda: "octobre 2026" in page.inner_text("#rc-calendrier h2"))
    assert "mois=2026-10" in page.url and page.locator("#rc-tableau table").count() == 1   # la page n'est pas rechargée
    page.click("#rc-calendrier [data-mois='2026-11']")
    attendre(lambda: "novembre 2026" in page.inner_text("#rc-calendrier h2"))
    assert not erreurs


def test_calendrier_detail_d_un_jour(ouvrir):
    page, erreurs, _ = ouvrir("charges?mois=2026-11", "#rc-calendrier .rc-cal-grille")
    m = _api(page, "/api/charges/calendrier?mois=2026-11")
    jour = m["plus_charge"]["jour"]
    page.click(f"#rc-calendrier .rc-cal-grille .rc-cal-jour[data-jour='{jour}']")
    detail = page.inner_text("#rc-cal-detail")
    for e in m["jours"][jour - 1]["echeances"]:
        assert e["libelle"] in detail
    assert not erreurs


def test_calendrier_telephone(ouvrir):
    page, erreurs, _ = ouvrir("charges?mois=2026-11", "#rc-calendrier .rc-cal-grille")
    page.set_viewport_size({"width": 375, "height": 800})
    attendre(lambda: page.locator("#rc-calendrier .rc-cal-liste").is_visible())
    assert not page.locator("#rc-calendrier .rc-cal-grille").is_visible()
    m = _api(page, "/api/charges/calendrier?mois=2026-11")
    assert page.locator("#rc-calendrier .rc-cal-liste > li").count() == sum(1 for j in m["jours"] if j["echeances"])
    assert page.evaluate("document.documentElement.scrollWidth") <= 375
    assert not erreurs
