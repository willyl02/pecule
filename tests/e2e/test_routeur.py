"""Passer d'une page à l'autre pendant qu'elles chargent, et redessiner une page sous une fenêtre ouverte."""
from outils import attendre


def _aller(page, chemin):
    page.evaluate("(h) => { location.hash = h; }", f"#/{chemin}")


def test_quitter_une_page_pendant_qu_elle_charge(ouvrir):
    """L'ancienne page finit de charger après coup : elle n'écrit plus rien, ni son contenu ni son erreur."""
    page, erreurs, _ = ouvrir("epargne", "#ep-table tbody tr")
    lentes = []
    page.route("**/api/charges/synthese*", lambda r: lentes.append(r))      # retenue jusqu'à ce qu'on soit ailleurs
    _aller(page, "charges")
    attendre(lambda: lentes or page.wait_for_timeout(50))
    _aller(page, "revenus")
    page.wait_for_selector("h1:has-text('Revenus')")
    page.wait_for_selector("#rc-table tbody tr[data-id]")
    lentes[0].continue_()
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(300)
    assert page.inner_text("h1") == "Revenus" and "n'a pas pu s'afficher" not in page.inner_text("#page")
    assert erreurs == []


def test_changer_d_annee_pendant_qu_une_page_charge(ouvrir):
    page, erreurs, _ = ouvrir("epargne", "#ep-table tbody tr")
    lentes = []
    page.route("**/api/epargne?annee=2026", lambda r: lentes.append(r))
    page.keyboard.press("m")                                                # 2026 se redessine, lentement
    attendre(lambda: lentes or page.wait_for_timeout(50))
    page.select_option("#annee", "2027")
    page.wait_for_selector(".tb-tuile:has-text('2027, tous livrets')")
    lentes[0].continue_()
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(300)
    assert page.locator(".tb-tuile:has-text('2027, tous livrets')").count() == 1     # 2026, arrivé après, ne l'a pas remplacé
    assert erreurs == []


def test_une_fenetre_met_sa_page_a_jour_meme_redessinee(ouvrir):
    """Le soir, l'ordinateur passe en sombre pendant qu'une fenêtre est ouverte : la page se redessine dessous, et ce que la
    fenêtre enregistre s'y voit quand même."""
    page, erreurs, _ = ouvrir("epargne", "#ep-table tbody tr")
    page.click("#ep-table .ep-saisie[data-action=solde-a-date]")
    page.evaluate("document.querySelector('#ep-table').dataset.avant = 'oui'")
    page.emulate_media(color_scheme="dark")
    attendre(lambda: page.locator("#ep-table tbody tr").count() and not page.locator("#ep-table[data-avant]").count())
    page.fill("#ep-solde-date [name=solde]", "5 410,00")
    page.click("#ep-solde-date [type=submit]")
    page.wait_for_selector("#ep-table .ep-vu:has-text('410,00')")
    assert erreurs == []
