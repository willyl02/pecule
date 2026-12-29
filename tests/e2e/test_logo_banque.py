"""Réglages → Logo et site de la banque : l'image importée passe en haut du menu, le raccourci Claude est en bas."""
import struct
import zlib

from outils import attendre


def _png(largeur, hauteur):
    def bloc(genre, d):
        return struct.pack(">I", len(d)) + genre + d + struct.pack(">I", zlib.crc32(genre + d))
    return (b"\x89PNG\r\n\x1a\n" + bloc(b"IHDR", struct.pack(">IIBBBBB", largeur, hauteur, 8, 2, 0, 0, 0))
            + bloc(b"IDAT", zlib.compress((b"\0" + b"\x20\x60\xa0" * largeur) * hauteur)) + bloc(b"IEND", b""))


def test_logo_de_la_banque(ouvrir):
    page, erreurs, capturer = ouvrir("reglages?section=logo", "#lg-ajout")
    haut = page.locator(".rail-tete [data-logo-banque]")
    assert haut.is_hidden()
    assert page.locator(".rail-foot [data-raccourci-claude] + #theme-btn").count() == 1
    page.locator("#lg-ajout [name=fichier]").set_input_files(
        {"name": "banque-exemple.png", "mimeType": "image/png", "buffer": _png(1600, 800)})
    page.locator(".lg-apercu img").wait_for()
    assert page.locator("#lg-ajout [name=nom]").input_value() == "banque exemple"
    page.locator("#lg-ajout [name=nom]").fill("Banque Exemple")
    page.locator("#lg-ajout [type=submit]").click()
    haut.locator("img[alt='Banque Exemple']").wait_for()
    taille = "document.querySelector('.rail-tete [data-logo-banque] img').naturalWidth"
    attendre(lambda: page.evaluate(taille) == 512)                               # réduite avant l'envoi
    ligne = page.locator("[data-logo]")
    ligne.locator("input").fill("Ma banque")
    ligne.locator("input").press("Enter")
    haut.locator("img[alt='Ma banque']").wait_for()
    capturer("logo_banque")
    ligne.locator("[data-afficher]").click()
    attendre(lambda: haut.is_hidden())
    page.once("dialog", lambda b: b.accept())
    ligne.locator("[data-supprimer]").click()
    attendre(lambda: ligne.count() == 0)
    assert erreurs == []


def test_bouton_ma_banque(ouvrir):
    page, erreurs, capturer = ouvrir("tableau-de-bord", "#tb-rapprochement")
    bouton = page.locator("#tb-rapprochement [data-ma-banque]")
    assert bouton.get_attribute("target") is None                                # pas encore d'adresse : vers les réglages
    bouton.click()
    champ = page.locator("#lg-adresse [name=adresse]")
    champ.fill("www.banque-exemple.test/espace")
    page.locator("#lg-adresse [type=submit]").click()
    attendre(lambda: champ.input_value() == "https://www.banque-exemple.test/espace")
    capturer("adresse_banque")
    page.goto(page.url.split("#")[0] + "#/tableau-de-bord")
    page.locator("#tb-rapprochement [data-ma-banque][target=_blank]").wait_for()
    assert bouton.get_attribute("href") == "https://www.banque-exemple.test/espace"
    assert "noopener" in bouton.get_attribute("rel")
    capturer("bouton_ma_banque")
    page.context.route("https://www.banque-exemple.test/**", lambda r: r.fulfill(body="Espace client", content_type="text/html"))
    with page.context.expect_page() as neuve:
        bouton.click()
    assert neuve.value.url == "https://www.banque-exemple.test/espace"
    neuve.value.close()
    # changer de compte garde le bouton
    page.locator("#tb-rapprochement [name=compte]").dispatch_event("change")
    page.wait_for_timeout(500)
    assert bouton.get_attribute("target") == "_blank"
    page.goto(page.url.split("#")[0] + "#/reglages?section=logo")
    champ.fill("")
    page.locator("#lg-adresse [type=submit]").click()
    page.locator(".toast", has_text="retirée").wait_for()
    assert erreurs == []
