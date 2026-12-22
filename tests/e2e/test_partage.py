"""Partager une opération entre plusieurs catégories depuis le Journal, sur la démo."""
from outils import attendre


def test_partager_une_operation(ouvrir):
    page, erreurs, capturer = ouvrir("journal?categorie=Courses&mois=11", "#j-table tr[data-id]")
    ligne = page.locator("#j-table tr[data-id]").first
    avant = page.locator("#j-table tr[data-id]").count()
    ligne.locator("[data-modifier]").click()
    page.click("[data-partager]")
    parts = page.locator(".pa-part")
    parts.nth(1).locator("[name=categorie]").select_option("Shopping")
    parts.nth(1).locator("[name=montant]").fill("5")
    attendre(lambda: "Le compte est bon" in page.inner_text(".pa-reste"))          # la première part prend le reste
    premier = parts.nth(0).locator("[name=montant]").input_value()
    parts.nth(0).locator("[name=montant]").fill("1")
    attendre(lambda: "à répartir" in page.inner_text(".pa-reste"))
    parts.nth(0).locator("[name=montant]").fill(premier)
    page.click(".pa-form [type=submit]")
    page.wait_for_selector("#j-table .tag:has-text('part de')")
    assert page.locator("#j-table tr[data-id]").count() == avant                  # l'autre part est dans Shopping
    page.goto(page.url.split("#")[0] + "#/journal?categorie=Shopping&mois=11")
    part = page.locator("#j-table tr[data-id]", has_text="part de")
    part.wait_for()
    assert "5,00" in part.inner_text()
    capturer("partage")
    part.locator("[data-modifier]").click()
    assert page.locator("[data-supprimer]").count() == 0
    page.click("[data-partager]")
    page.click("[data-reunir]")
    attendre(lambda: part.count() == 0)
    assert erreurs == []
