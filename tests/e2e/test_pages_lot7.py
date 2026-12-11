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
