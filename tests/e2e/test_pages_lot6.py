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
    jour = int(r["jusqu_au"][8:10])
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
    assert "mois=2026-10" in page.url and page.locator("#rc-tableau #rc-table").count() == 1   # la page n'est pas rechargée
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


# --- Épargne : le patrimoine ------------------------------------------------------------------------------------------

def test_patrimoine_s_affiche(ouvrir):
    page, erreurs, capturer = ouvrir("epargne", "#pa-graphique")
    attendre(lambda: dessine(page, "#pa-graphique"))
    mois = page.evaluate("echarts.getInstanceByDom(document.querySelector('#pa-graphique')).getOption().xAxis[0].data")
    assert len(mois) == 11
    assert [s["nom"] for s in series(page, "#pa-graphique")] == ["Comptes", "Livrets", "Biens", "Dettes", "Net"]
    assert page.locator("#pa-tuiles .tb-tuile").count() == 4
    # en tête de page, après les projets d'épargne (lot 10) et « Que faire de cette prime ? »
    assert page.evaluate("[...document.querySelectorAll('#page section.card')].slice(0, 3)"
                         ".map((s) => s.id || s.dataset.carte)") == ["projets", "prime", "ep-patrimoine"]
    assert all(n in page.inner_text("#pa-legende") for n in ("Comptes", "Livrets", "Biens", "Dettes", "Net"))
    capturer("epargne-patrimoine")
    assert not erreurs


def _ajouter(page, nom, genre, jour, valeur):
    page.click("#pa-ajouter")
    page.wait_for_selector("#pa-dialogue[open] #pa-form")
    page.fill("#pa-form [name=nom]", nom)
    page.select_option("#pa-form [name=genre]", genre)
    page.fill("#pa-form [name=date]", jour)
    page.fill("#pa-form [name=valeur]", valeur)
    page.click("#pa-form button[type=submit]")
    attendre(lambda: nom in page.inner_text("#pa-elements"))


def test_ajouter_un_bien_et_une_dette(ouvrir):
    page, erreurs, _ = ouvrir("epargne", "#pa-graphique")
    _ajouter(page, "Maison Exemple", "bien", "2026-01-01", "200 000")
    _ajouter(page, "Prêt Exemple", "dette", "2026-01-01", "120 000")
    page.locator("#pa-elements tbody tr", has_text="Prêt Exemple").locator("[data-action=nouvelle-valeur]").click()
    page.wait_for_selector("#pa-dialogue[open] #pa-form")
    assert page.locator("#pa-form [name=nom]").count() == 0      # nouvelle valeur : la date et la valeur seulement
    page.fill("#pa-form [name=date]", "2026-11-30")
    page.fill("#pa-form [name=valeur]", "115 000")
    page.click("#pa-form button[type=submit]")
    attendre(lambda: re.search(r"115\s000,00", page.inner_text("#pa-elements")) is not None)
    r = _api(page, "/api/patrimoine")           # la démo a des crédits : ils s'ajoutent à la dette saisie ici
    assert (r["actuel"]["biens"], r["actuel"]["dettes"] - r["actuel"]["dont_credits"]) == (20000000, 11500000)
    assert r["actuel"]["dont_credits"] > 0 and "crédits compris" in page.inner_text("#pa-tuiles")
    assert page.locator("#pa-elements tbody tr[data-id]").count() == 2
    assert re.search(r"115\s000,00", page.locator("#pa-elements tbody tr", has_text="Prêt Exemple").inner_text())
    assert not erreurs


def test_supprimer_un_element(ouvrir):
    page, erreurs, _ = ouvrir("epargne", "#pa-graphique")
    page.evaluate("""async () => { const r = await fetch('/api/patrimoine/elements', {method: 'POST',
        headers: {'X-Pecule': '1', 'Content-Type': 'application/json'},
        body: JSON.stringify({nom: 'Voiture Exemple', genre: 'bien', date: '2026-03-01', valeur: 800000})});
        if (!r.ok) throw new Error(await r.text()); }""")
    page.reload()
    page.wait_for_selector("#pa-elements tbody tr")
    page.locator("#pa-elements tbody tr", has_text="Voiture Exemple").locator("[data-action=supprimer]").click()
    attendre(lambda: "Voiture Exemple" not in page.inner_text("#ep-patrimoine"))
    assert _api(page, "/api/patrimoine")["elements"] == []
    assert not erreurs


# --- Bilan du mois -----------------------------------------------------------------------------------------------------

def _ecrire_analyse(mois, texte):
    from pecule import bilan, config, db
    conn = db.connecter(config.chemin_base())
    try:
        bilan.enregistrer_analyse(conn, mois, texte)
    finally:
        conn.close()


def test_bilan_s_affiche(ouvrir):
    page, erreurs, capturer = ouvrir("bilan", "#bi-tuiles")
    b = _api(page, "/api/bilan")
    assert b["mois"] == "2026-11" and "novembre 2026" in page.inner_text(".head")
    tuiles = page.inner_text("#bi-tuiles")
    for cle in ("revenus", "depenses"):
        assert re.search(_euros(b["chiffres"][cle]), tuiles)
    assert "d'habitude" in tuiles
    assert "Bilan du mois" in page.inner_text("#bi-analyse")       # sans analyse : comment la demander
    for carte in ("#bi-ecarts", "#bi-g-natures", "#bi-grosses", "#bi-patrimoine"):
        assert page.locator(carte).count() == 1, carte
    assert page.locator("#bi-grosses tbody tr").count() == len(b["plus_grosses"])
    assert re.search("crédits y est compté.*" + _euros(b["patrimoine"]["dont_credits"]), page.inner_text("#bi-patrimoine"))
    attendre(lambda: dessine(page, "#bi-g-natures"))
    capturer("bilan")
    assert not erreurs


def test_bilan_autre_mois(ouvrir):
    page, erreurs, _ = ouvrir("bilan", "#bi-tuiles")
    page.click(".bi-page [data-mois='2026-10']")
    attendre(lambda: "octobre 2026" in page.inner_text(".head"))
    assert "mois=2026-10" in page.url
    page.select_option("#bi-mois", "2026-09")
    attendre(lambda: "septembre 2026" in page.inner_text(".head"))
    assert not erreurs


def test_bilan_avec_analyse(ouvrir):
    page, erreurs, _ = ouvrir("bilan", "#bi-tuiles")
    _ecrire_analyse("2026-11", "Un mois calme.\n\nDeux pistes :\n- garder le cap\n- revoir les sorties")
    page.reload()
    page.wait_for_selector("#bi-analyse")
    assert page.locator("#bi-analyse .bi-texte p").count() == 2
    assert [x.strip() for x in page.locator("#bi-analyse .bi-texte li").all_inner_texts()] == [
        "garder le cap", "revoir les sorties"]
    assert "Écrite par Claude le" in page.inner_text("#bi-analyse")
    assert not erreurs


def test_analyse_html_echappee(ouvrir):
    page, erreurs, _ = ouvrir("bilan", "#bi-tuiles")
    _ecrire_analyse("2026-11", "Un <b>x</b> & <script>alert(1)</script>")
    page.reload()
    page.wait_for_selector("#bi-analyse .bi-texte")
    assert "Un <b>x</b> & <script>alert(1)</script>" in page.inner_text("#bi-analyse .bi-texte")
    assert page.locator("#bi-analyse .bi-texte b, #bi-analyse script").count() == 0
    assert not erreurs


def test_supprimer_l_analyse(ouvrir):
    page, erreurs, _ = ouvrir("bilan", "#bi-tuiles")
    _ecrire_analyse("2026-11", "Un mois calme.")
    page.reload()
    page.wait_for_selector("#bi-analyse .bi-texte")
    page.click("#bi-analyse [data-action='supprimer-analyse']")
    attendre(lambda: _api(page, "/api/bilan")["analyse"] is None)
    attendre(lambda: page.locator("#bi-analyse .bi-texte").count() == 0)
    assert not erreurs


def test_menu_bilan(ouvrir):
    page, erreurs, _ = ouvrir("bilan", "#bi-tuiles")
    suivant = page.evaluate("""() => { const g = [...document.querySelectorAll('#nav .nav-group')]
        .find((x) => x.textContent.trim() === 'Comprendre'); return g.nextElementSibling.getAttribute('href'); }""")
    assert suivant == "#/bilan"
    page.set_viewport_size({"width": 375, "height": 800})
    page.wait_for_timeout(300)
    assert page.evaluate("document.documentElement.scrollWidth") <= 375
    assert not erreurs
