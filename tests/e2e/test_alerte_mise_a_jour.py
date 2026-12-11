"""L'alerte « Une nouvelle version est disponible ! » du bandeau et sa fenêtre (reprises de Foulée)."""
import pytest

from outils import attendre

from pecule import __version__, updates


def _dispo(canal):
    return {"installee": __version__, "disponible": "9.9.9", "retard": True, "canal": canal, "beta": False,
            "nouveautes": ["Une nouveauté inventée", "Une autre"], "publiee_le": "2026-12-01",
            "message": "Version 9.9.9 disponible.", "_meilleure": {}}


@pytest.fixture
def nouvelle_version(monkeypatch):
    monkeypatch.setattr(updates, "ALERTE", updates.Alerte(source=_dispo))
    monkeypatch.setattr(updates, "TRAVAIL", updates.Travail())


def test_pas_d_alerte_quand_pecule_est_a_jour(ouvrir):
    page, erreurs, _ = ouvrir("tableau-de-bord", "#tb-cartes [data-carte='projection']")
    page.wait_for_timeout(300)
    assert page.is_hidden("#mj-alerte")
    assert not erreurs


def test_alerte_et_fenetre(ouvrir, nouvelle_version):
    page, erreurs, capturer = ouvrir("tableau-de-bord", "#mj-alerte .mj-pastille")
    pastille = "#mj-alerte .mj-pastille"
    assert page.inner_text(pastille) == "Une nouvelle version est disponible !"
    # en haut à droite, juste avant « Journal à jour au »
    assert page.evaluate("() => document.querySelector('#mj-alerte').nextElementSibling.id") == "badge-journal"
    capturer("alerte-mise-a-jour")
    page.click(pastille)
    page.wait_for_selector("#mj-dialogue[open]")
    texte = page.inner_text("#mj-dialogue")
    assert "Pécule 9.9.9 est disponible" in texte and f"Tu as la version {__version__}" in texte
    assert "publiée le 1er décembre 2026" in texte and "Une nouveauté inventée" in texte
    # depuis le code source : pas d'installation d'ici, la fenêtre dit comment faire
    assert page.locator("#mj-dialogue [data-mj=installer]").count() == 0 and "git pull" in texte
    page.click("#mj-dialogue [data-mj=reglages]")
    page.wait_for_selector("#mj-dialogue", state="hidden")
    attendre(lambda: "section=mises-a-jour" in page.evaluate("location.hash"))
    assert not erreurs


def test_installer_depuis_la_fenetre(ouvrir, nouvelle_version, monkeypatch):
    monkeypatch.setattr(updates, "mode", lambda: "exe")
    lances = []

    def lancer(action, canal):
        lances.append((action, canal))
        updates.TRAVAIL._regler("erreur", "GitHub injoignable : vérifie la connexion Internet.")

    monkeypatch.setattr(updates.TRAVAIL, "lancer", lancer)
    page, erreurs, _ = ouvrir("tableau-de-bord", "#mj-alerte .mj-pastille")
    page.click("#mj-alerte .mj-pastille")
    page.wait_for_selector("#mj-dialogue[open] [data-mj=installer]")
    assert "Une sauvegarde est faite d'abord" in page.inner_text("#mj-dialogue")
    confirmations = []
    page.on("dialog", lambda d: confirmations.append(d.message))   # le banc d'essai accepte la confirmation
    page.click("#mj-dialogue [data-mj=installer]")
    page.wait_for_selector("#mj-dialogue .mj-progression.mj-erreur")
    assert lances == [("installer", "stable")]
    assert confirmations == ["Installer Pécule 9.9.9 maintenant ? Pécule se fermera une minute environ."]
    assert "GitHub injoignable" in page.inner_text("#mj-dialogue .mj-progression")
    assert not page.is_disabled("#mj-dialogue [data-mj=installer]")   # on peut réessayer
    page.keyboard.press("Escape")
    page.wait_for_selector("#mj-dialogue", state="hidden")
    erreurs.clear()


def test_alerte_au_telephone(ouvrir, nouvelle_version):
    page, erreurs, _ = ouvrir("tableau-de-bord", "#mj-alerte .mj-pastille")
    page.set_viewport_size({"width": 375, "height": 800})
    page.wait_for_timeout(300)
    assert page.evaluate("document.documentElement.scrollWidth") <= 375
    boite = page.locator("#mj-alerte .mj-pastille").bounding_box()
    assert boite["x"] >= 0 and boite["x"] + boite["width"] <= 375
    page.click("#mj-alerte .mj-pastille")
    page.wait_for_selector("#mj-dialogue[open]")
    assert page.evaluate("document.documentElement.scrollWidth") <= 375
    assert not erreurs


def test_aide_parle_de_l_alerte(ouvrir):
    page, erreurs, _ = ouvrir("aide", "h1")
    texte = " ".join(page.text_content("#page").split())   # les rubriques de l'Aide sont repliées
    assert "Une nouvelle version est disponible !" in texte and "Installer maintenant" in texte
    assert not erreurs
