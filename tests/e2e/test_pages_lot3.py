"""Les pages du lot 3 (Comprendre) dans un vrai navigateur, sur la base de démonstration : tout s'affiche, les
graphiques sont dessinés, aucune erreur JavaScript, et rien ne déborde sur un téléphone (375 px). Les captures
(clair et sombre, PC et téléphone) vont dans PECULE_CAPTURES s'il est posé."""
import re

from outils import attendre, dessine, series


def test_analyse_s_affiche(ouvrir):
    page, erreurs, capturer = ouvrir("analyse", "#an-table tbody tr")

    # Catégories × mois : les lignes à zéro sont masquées, chacune a sa petite courbe
    lignes = page.locator("#an-table tbody tr")
    assert lignes.count() >= 3
    assert page.locator("#an-table tbody tr .an-allure svg path").count() == lignes.count()
    assert re.search(r"\d+ catégories? sans montant", page.inner_text("#an-vides"))
    assert page.locator("#an-table thead th").count() == 1 + 12 + 4   # catégorie, 12 mois, total, moyenne, part, allure
    # La carte de chaleur, en une seule teinte
    attendre(lambda: dessine(page, "#an-chaleur"))
    assert [s["type"] for s in series(page, "#an-chaleur")] == ["heatmap"]
    # Le classement des sous-catégories mène à l'explorateur
    lien = page.locator("#an-sous a").first.get_attribute("href")
    assert re.fullmatch(r"#/explorateur\?categorie=[^&]+&sous_categorie=.+", lien)
    capturer("analyse")

    # Les revenus : le tableau est relu
    depenses = page.inner_text("#an-table tbody")
    page.click("#an-type button[data-type='Revenu']")
    attendre(lambda: page.inner_text("#an-table tbody") != depenses)
    assert "Salaires" in page.inner_text("#an-table tbody")
    assert page.get_attribute("#an-type button[data-type='Revenu']", "aria-pressed") == "true"

    # Le détail d'une catégorie : mois par mois, barres empilées des 5 plus lourdes et « Autres » en gris
    page.click("#an-type button[data-type='Dépense']")
    attendre(lambda: "Logement" in page.inner_text("#an-table tbody"))
    page.click("#an-table a:text-is('Logement')")
    page.wait_for_selector("#an-detail-table tbody tr")
    assert "categorie=Logement" in page.url
    attendre(lambda: dessine(page, "#an-g-detail"))
    barres = series(page, "#an-g-detail")
    assert 1 <= len(barres) <= 6 and all(s["type"] == "bar" for s in barres)
    if len(barres) == 6:
        assert barres[-1]["nom"] == "Autres"
    assert page.locator("#an-detail-table tbody tr").count() >= len(barres)
    capturer("analyse-detail")
    # Retour à la vue d'ensemble
    page.click("#an-retour")
    page.wait_for_selector("#an-table tbody tr")
    assert erreurs == []
