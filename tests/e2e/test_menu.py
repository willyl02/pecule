"""Le menu par thèmes : il s'ouvre, se ferme et s'en souvient ; la page affichée ouvre son thème ; les comptes et les livrets
se déplient ; le fil dit où on est ; la recherche connaît les anciens noms ; au téléphone, il passe par-dessus la page."""
import pytest

from outils import PC, TELEPHONE, attendre
from test_gestes import _a_classer

THEMES = ["Au quotidien", "Mes comptes", "Mon budget", "Crédits", "Comprendre", "Maison et impôts"]


def _ouverts(page):
    return page.eval_on_selector_all("#nav .nav-tete[aria-expanded=true]", "l => l.map((b) => b.dataset.plier)")


def _aller(page, chemin, attendu):
    page.evaluate("(h) => { location.hash = h; }", f"#/{chemin}")
    page.wait_for_selector(attendu)


def _gardes(page):
    return page.evaluate("JSON.parse(localStorage.getItem('pecule-menu-ouverts'))")


def test_les_themes_s_ouvrent_se_ferment_et_s_en_souviennent(ouvrir):
    _a_classer(3)
    page, erreurs, capturer = ouvrir("tableau-de-bord", ".tb-tuiles")
    assert page.eval_on_selector_all("#nav .nav-tete > span:nth-child(2)", "l => l.map((x) => x.textContent)") == THEMES
    assert _ouverts(page) == ["quotidien"] and _gardes(page) is None
    assert page.locator("#fil").is_hidden()                         # le Tableau de bord n'a pas de thème
    assert page.inner_text("#nav a:has-text('À classer') .pastille-n") == "3"
    budget, quotidien = page.locator("#nav [data-plier=budget]"), page.locator("#nav [data-plier=quotidien]")
    assert not page.is_visible("#menu-budget a:has-text('Charges')")
    budget.click()
    page.wait_for_selector("#menu-budget a:has-text('Charges')")
    assert _ouverts(page) == ["quotidien", "budget"]                 # ouvrir l'un ne ferme pas l'autre
    assert not quotidien.locator(".pastille-n").is_visible()
    quotidien.click()
    attendre(lambda: not page.is_visible("#menu-quotidien a:has-text('À classer')"))
    assert quotidien.locator(".pastille-n").inner_text() == "3"      # fermé, il dit ce qui attend dedans
    page.reload()
    page.wait_for_selector(".tb-tuiles")
    assert _ouverts(page) == ["budget"] and quotidien.locator(".pastille-n").inner_text() == "3"
    capturer("menu")
    # au clavier : un bouton, et rien de caché n'est atteint par la tabulation
    budget.focus()
    page.keyboard.press("Space")
    attendre(lambda: _ouverts(page) == [] and not page.is_visible("#menu-budget a:has-text('Charges')"))
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.dataset.plier") == "credits"
    assert erreurs == []


def test_la_page_affichee_ouvre_son_theme(ouvrir):
    page, erreurs, _ = ouvrir("charges", "#rc-table tbody tr[data-id]")
    assert _ouverts(page) == ["quotidien", "budget"] and _gardes(page) is None      # ouvert, sans être retenu
    assert page.get_attribute("#nav a[aria-current=page]", "href") == "#/charges"
    assert page.inner_text("#fil").split("\n") == ["Mon budget", "›", "Charges"]
    page.click("#nav [data-plier=budget]")
    page.keyboard.press("m")                                        # la page se redessine : le thème reste comme on l'a mis
    page.wait_for_selector("#rc-table tbody tr[data-id] .montant:has-text('•••')")
    page.keyboard.press("m")
    assert _ouverts(page) == ["quotidien"] and _gardes(page) == ["quotidien"]
    _aller(page, "revenus", "h1:has-text('Revenus')")
    attendre(lambda: _ouverts(page) == ["quotidien", "budget"])
    _aller(page, "eau", "h1:has-text('Eau')")
    attendre(lambda: _ouverts(page) == ["quotidien", "budget", "maison"])           # rien ne se referme sous la souris
    page.set_viewport_size({"width": 1280, "height": 620})
    _aller(page, "credits", "h1:has-text('Vue d')")                 # un thème du bas se montre en entier, pas sa première ligne
    dernier = page.locator("#menu-credits a").last
    attendre(lambda: dernier.bounding_box()["y"] + dernier.bounding_box()["height"] <= page.locator("#rail-pages").bounding_box()["y"])
    _aller(page, "bilan-annee?annee=2026", "h1:has-text('Bilan de')")
    assert page.inner_text("#fil").split("\n") == ["Comprendre", "›", "Bilan", "›", "Bilan de l'année"]
    assert page.get_attribute("#nav a[aria-current=page]", "href") == "#/bilan"
    _aller(page, "reglages", "h1:has-text('Réglages')")
    attendre(lambda: page.locator("#fil").is_hidden())
    assert page.get_attribute("#rail-pages a[aria-current=page]", "href") == "#/reglages"
    assert erreurs == []


def test_les_comptes_et_les_livrets_se_deplient(ouvrir):
    page, erreurs, capturer = ouvrir("comptes", "#co-comptes [data-compte]")
    ligne = page.locator("#menu-liste-comptes a").first
    attendre(lambda: ligne.count() == 1)
    assert not ligne.is_visible()
    bouton = page.locator("#nav [data-plier=liste-comptes]")
    assert bouton.get_attribute("aria-label") == "Comptes, un par un" and bouton.get_attribute("aria-expanded") == "false"
    bouton.click()
    ligne.wait_for()
    nom = ligne.inner_text().strip()
    ligne.click()
    page.wait_for_selector(f"h1:has-text('{nom}')")
    assert ligne.get_attribute("aria-current") == "page"
    assert page.inner_text("#fil").split("\n") == ["Mes comptes", "›", "Comptes", "›", nom]
    capturer("menu-compte")
    page.click("#fil a")
    page.wait_for_selector("#co-comptes [data-compte]")
    # arrivé par un lien, la liste s'ouvre seule
    livret = page.evaluate("async () => (await (await fetch('/api/livrets')).json())[0].id")
    assert not page.is_visible("#menu-liste-epargne a")
    _aller(page, f"livret?id={livret}", "#lv-tuiles")
    attendre(lambda: page.is_visible("#menu-liste-epargne a[aria-current=page]"))
    assert erreurs == []


@pytest.mark.parametrize("tape, titre, note, adresse", [
    ("surveillance", "À vérifier", "avant : Surveillance", "#/surveillance"),
    ("fiscalite", "Impôts", "avant : Fiscalité", "#/fiscalite"),
    ("synthese", "Vue d'ensemble", "avant : Synthèse", "#/credits"),
    ("patrimoine", "Patrimoine", "Mes comptes", "#/patrimoine")])
def test_la_recherche_connait_les_anciens_noms(ouvrir, tape, titre, note, adresse):
    page, erreurs, _ = ouvrir("aide", "#aide-chercher")
    page.keyboard.press("Control+k")
    page.fill("#palette-input", tape)
    premier = page.locator("#palette-list li[data-i]").first
    assert (premier.locator("span").inner_text(), premier.locator("small").inner_text()) == (titre, note)
    page.keyboard.press("Enter")
    page.wait_for_function("(a) => location.hash === a", arg=adresse)
    assert erreurs == []


def test_la_recherche_par_theme_et_la_page_d_ouverture(ouvrir):
    page, erreurs, _ = ouvrir("reglages?section=affichage", "#page-ouverture")
    assert page.eval_on_selector_all("#page-ouverture optgroup", "l => l.map((g) => g.label)") == THEMES
    assert "Vue d'ensemble des crédits" in page.locator("#page-ouverture option").all_text_contents()
    assert page.locator("#page-ouverture option[value='fiches-de-paie']").count() == 0        # pas encore là
    page.keyboard.press("Control+k")
    page.fill("#palette-input", "crédits")
    assert page.locator("#palette-list li[data-i]").count() >= 5
    page.fill("#palette-input", "fiches")
    assert page.inner_text("#palette-list li[data-i] >> nth=0") .split("\n") == ["Fiches de paie", "bientôt"]
    page.keyboard.press("Enter")
    page.wait_for_selector(".a-venir")
    assert "arrive bientôt" in page.inner_text(".a-venir") and "jamais les fichiers" in page.inner_text(".a-venir")
    assert page.locator("#nav a[aria-current=page] .nav-bientot").is_visible()
    assert erreurs == []


def test_le_menu_au_telephone(ouvrir):
    page, erreurs, _ = ouvrir("journal", ".journal tr[data-id]")
    page.set_viewport_size(TELEPHONE)
    assert not page.is_visible("#rail") and not page.is_visible("#voile")
    fil, titre = page.locator("#fil").bounding_box(), page.locator("h1").bounding_box()
    assert fil["y"] + fil["height"] <= titre["y"]                    # « Au quotidien › Journal », au-dessus du titre
    page.click("#barre-bas [data-menu]")
    page.wait_for_selector("#rail.open")
    assert page.locator("#nav a[aria-current=page]").bounding_box()["height"] >= 40
    page.click("#nav [data-plier=credits]")                          # ouvrir un thème ne ferme pas le menu
    page.locator("#menu-credits a", has_text="Immobilier").wait_for()
    page.mouse.click(TELEPHONE["width"] - 12, 300)                   # à côté du menu
    page.wait_for_selector("#rail", state="hidden")
    page.click("#menu-btn")
    page.locator("#menu-credits a", has_text="En plusieurs fois").click()
    page.wait_for_selector("h1:has-text('En plusieurs fois')")
    assert not page.is_visible("#rail") and page.evaluate("document.documentElement.scrollWidth") <= TELEPHONE["width"]
    page.set_viewport_size(PC)
    assert erreurs == []


def test_un_theme_du_bas_se_montre_en_s_ouvrant(ouvrir):
    page, erreurs, _ = ouvrir("tableau-de-bord", ".tb-tuiles")
    page.set_viewport_size({"width": 1280, "height": 560})
    for cle in ("budget", "comprendre", "maison"):
        page.click(f"#nav [data-plier={cle}]")
    dernier = page.locator("#menu-maison a").last
    attendre(lambda: dernier.bounding_box()["y"] + dernier.bounding_box()["height"]
             <= page.locator("#rail-pages").bounding_box()["y"])
    avant = page.evaluate("document.querySelector('#nav').scrollTop")
    dernier.click()
    page.wait_for_selector("h1:has-text('Impôts')")
    assert avant > 0 and abs(page.evaluate("document.querySelector('#nav').scrollTop") - avant) < 2     # le menu n'a pas bougé
    assert page.evaluate("scrollY") == 0
    assert erreurs == []
