"""Les bloqueurs de publicité (uBlock Origin, AdGuard… avec la liste EasyPrivacy) bloquent, sur tous les sites, les
scripts qui portent certains noms de traceurs : « /analyse.js » et « /beacon.js » en font partie. Aucune adresse de
Pécule ne doit porter un tel nom ; et une page qui ne se charge pas le dit, au lieu de se dire « en construction »."""
import re

# Règles génériques d'EasyPrivacy (easyprivacy_general.txt) qui visent des noms qu'une page de Pécule pourrait porter
BLOQUEES = re.compile(r"/(analyse|beacon)\.js(\?|$)")


def _pages_pretes(page, demo):
    menu = page.evaluate("async () => (await fetch('/api/navigation', {headers: {'X-Pecule': '1'}})).json()")
    return [p["id"] for g in menu for p in g["pages"] if p["pret"]]


def test_aucune_page_bloquee_par_un_bloqueur(navigateur, demo):
    page = navigateur.new_page()
    bloquees = []

    def bloquer(route):
        bloquees.append(route.request.url)
        route.abort("blockedbyclient")

    page.route(BLOQUEES, bloquer)
    page.goto(f"{demo}/#/reglages")
    page.wait_for_selector("#annee option", state="attached")
    pages = _pages_pretes(page, demo)
    assert "analyse" in pages
    for id in pages:
        page.goto("about:blank")   # un vrai chargement à chaque page : le routeur importe son module devant nous
        page.goto(f"{demo}/#/{id}", wait_until="networkidle")
        page.wait_for_function("() => !document.querySelector('#page').innerText.includes('Chargement')")
        texte = page.inner_text("#page")
        assert "en cours de construction" not in texte and "n'a pas pu se charger" not in texte, id
    assert bloquees == []
    page.close()


def test_une_page_qui_ne_se_charge_pas_le_dit(navigateur, demo):
    page = navigateur.new_page()
    page.route(re.compile(r"/pages/tendances\.js"), lambda route: route.abort("blockedbyclient"))
    page.goto(f"{demo}/#/tendances")
    page.wait_for_function("() => !document.querySelector('#page').innerText.includes('Chargement')")
    texte = page.inner_text("#page")
    assert "n'a pas pu se charger" in texte and "bloqueur de publicité" in texte
    assert "en cours de construction" not in texte
    page.close()
