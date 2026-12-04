"""Les pages du lot 2 dans un vrai navigateur, sur la base de démonstration : tout s'affiche, les saisies sont
enregistrées puis relues, aucune erreur JavaScript, et rien ne déborde sur un téléphone (375 px). Les captures
(clair et sombre, PC et téléphone) vont dans PECULE_CAPTURES s'il est posé."""
import os
import re
import time
from pathlib import Path

import pytest

PC, TELEPHONE = {"width": 1280, "height": 900}, {"width": 375, "height": 812}


def _attendre(condition, delai=20):
    limite = time.monotonic() + delai
    while True:
        resultat = condition()
        if resultat:
            return resultat
        assert time.monotonic() < limite, "délai dépassé"
        time.sleep(0.1)


@pytest.fixture
def ouvrir(navigateur, demo, tmp_path):
    """Ouvre une page de la démo sur l'année 2026 ; rend (page, erreurs JS, capturer)."""
    captures = Path(os.environ.get("PECULE_CAPTURES") or tmp_path / "captures")
    captures.mkdir(parents=True, exist_ok=True)
    pages = []

    def _ouvrir(chemin, attendre):
        page = navigateur.new_page(viewport=PC)
        page.set_default_timeout(20000)
        erreurs = []
        page.on("pageerror", lambda e: erreurs.append(str(e)))
        page.on("console", lambda m: erreurs.append(m.text) if m.type == "error" else None)
        page.on("dialog", lambda d: d.accept())
        page.goto(f"{demo}/#/reglages")
        page.wait_for_selector("#annee option", state="attached")
        page.select_option("#annee", "2026")
        page.goto(f"{demo}/#/{chemin}")
        page.wait_for_selector(attendre)
        pages.append(page)

        def capturer(nom):
            for theme in ("light", "dark"):
                page.emulate_media(color_scheme=theme)
                page.wait_for_timeout(200)
                page.screenshot(path=captures / f"{nom}-{theme}-pc.png", full_page=True)
                page.set_viewport_size(TELEPHONE)
                page.wait_for_timeout(250)
                page.screenshot(path=captures / f"{nom}-{theme}-telephone.png", full_page=True)
                largeur = page.evaluate("document.documentElement.scrollWidth")
                assert largeur <= TELEPHONE["width"], f"{nom} : la page déborde sur téléphone ({largeur} px)"
                page.set_viewport_size(PC)
            page.emulate_media(color_scheme="light")

        return page, erreurs, capturer

    yield _ouvrir
    for page in pages:
        page.close()


def _dessine(page, selecteur):
    """Un graphique ECharts est monté dans l'élément et y a dessiné quelque chose."""
    return page.evaluate("""(s) => { const el = document.querySelector(s); const c = el && echarts.getInstanceByDom(el);
        return !!c && c.getOption().series.some((x) => (x.data || []).length > 0) && !!el.querySelector('canvas'); }""",
                         selecteur)


def test_tableau_de_bord_s_affiche(ouvrir):
    page, erreurs, capturer = ouvrir("tableau-de-bord", ".tb-tuiles .tb-tuile")

    # Les indicateurs de l'année, l'épargne estimée renvoyée au lot 4
    tuiles = page.locator(".tb-tuiles .tb-tuile")
    assert tuiles.count() == 9
    assert "lot 4" in page.inner_text(".tb-tuile[data-indicateur=epargne_estimee]")
    # Les douze mois et leur total, d'accord avec la tuile des revenus (deux calculs différents)
    assert page.locator("#tb-mois tbody tr").count() == 12
    total = page.inner_text("#tb-mois tfoot td[data-col=revenus]")
    assert total.strip() and total.strip() == page.inner_text(".tb-tuile[data-indicateur=revenus] .tb-valeur").strip()
    # Les trois graphiques et la projection, dessinés
    for graphique in ("#tb-g-flux", "#tb-g-solde", "#tb-g-socle", "#tb-g-projection"):
        _attendre(lambda: _dessine(page, graphique))
    assert "Point bas" in page.inner_text("#tb-projection")
    assert page.locator("#tb-a-venir li").count() >= 1

    # Rapprochement : un relevé décalé de 10 € donne un écart rouge, relu après rechargement
    rapprochement = page.locator("#tb-rapprochement")
    assert "tb-ecart-nul" in rapprochement.locator(".tb-ecart").get_attribute("class")
    releve = page.input_value("#tb-rapprochement [name=solde_releve]")
    page.fill("#tb-rapprochement [name=solde_releve]", "")
    page.type("#tb-rapprochement [name=solde_releve]", "10,00")
    page.click("#tb-rapprochement [type=submit]")
    _attendre(lambda: "tb-ecart-faux" in (rapprochement.locator(".tb-ecart").get_attribute("class") or ""))
    page.reload()
    page.wait_for_selector("#tb-rapprochement [name=solde_releve]")
    assert page.input_value("#tb-rapprochement [name=solde_releve]") == "10,00"
    assert releve != "10,00"
    lien = page.get_attribute("#tb-rapprochement a.tb-non-pointees", "href")
    assert re.fullmatch(r"#/journal\?compte=[^&]+&pointee=false&annee=toutes", lien)

    # Les encarts « Comment lire » sont repliés
    assert page.locator("details.tb-lire").count() >= 3
    assert page.locator("details.tb-lire[open]").count() == 0

    capturer("tableau-de-bord")
    assert erreurs == []
