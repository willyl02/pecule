"""Les pages du lot 4 (Cartes & PayPal, Surveillance, Épargne) dans un vrai navigateur, sur la base de démonstration :
tout s'affiche, les graphiques sont dessinés, aucune erreur JavaScript, et rien ne déborde sur un téléphone (375 px).
Les captures (clair et sombre, PC et téléphone) vont dans PECULE_CAPTURES s'il est posé."""
import re

from outils import attendre, dessine, series


def couleurs(page, selecteur):
    return page.evaluate("(s) => echarts.getInstanceByDom(document.querySelector(s)).getOption().series"
                         ".map((x) => x.itemStyle.color)", selecteur)


def test_cartes_paypal_s_affiche(ouvrir):
    page, erreurs, capturer = ouvrir("cartes-paypal", "#ca-synthese tbody tr")
    api = page.evaluate("async () => (await fetch('/api/cartes?annee=2026')).json()")
    assert page.get_attribute("#ca-vues button[data-vue='cartes']", "aria-pressed") == "true"

    # Une ligne par carte, avec son état du détail
    lignes = page.locator("#ca-synthese tbody tr")
    assert lignes.count() == 2
    assert [l.get_attribute("data-detail") for l in lignes.all()] == [x["detail"] for x in api["synthese"]["lignes"]]
    # Le rapprochement : douze mois ; un écart non nul porte une icône et le mot « écart »
    mois = page.locator("#ca-rapprochement tbody tr")
    assert mois.count() == 12
    ecarts = [m for m in api["rapprochement"]["mois"] if m["ecart"]]
    assert ecarts   # décembre : les achats de novembre ne sont pas encore prélevés
    for m, ligne in zip(api["rapprochement"]["mois"], mois.all()):
        assert ("écart" in ligne.inner_text()) == bool(m["ecart"])
        assert (ligne.locator(".ca-ecart svg").count() == 1) == bool(m["ecart"])

    # Mois par mois : une pile par mois, une teinte par carte (dans l'ordre des comptes)
    attendre(lambda: dessine(page, "#ca-g-mois"))
    barres = series(page, "#ca-g-mois")
    assert [s["nom"] for s in barres] == api["cartes"] and all(s["type"] == "bar" for s in barres)
    assert len(set(couleurs(page, "#ca-g-mois"))) == 2
    assert page.locator("#ca-legende li").count() == 2
    # Par catégorie (barres horizontales) et par sous-catégorie
    attendre(lambda: dessine(page, "#ca-g-categories"))
    assert page.evaluate("echarts.getInstanceByDom(document.querySelector('#ca-g-categories')).getOption()"
                         ".yAxis[0].type") == "category"
    assert 1 <= page.locator("#ca-sous-categories li").count() <= 15
    capturer("cartes")

    # La vue PayPal : tuiles, filtre par nature gardé dans l'adresse
    page.click("#ca-vues button[data-vue='paypal']")
    page.wait_for_selector("#pp-table tbody tr")
    assert "vue=paypal" in page.url
    assert page.locator("#pp-tuiles .tb-tuile").count() >= 3
    page.select_option("#pp-natures select", "Achat")
    attendre(lambda: "nature=Achat" in page.url)
    attendre(lambda: set(page.locator("#pp-table tbody .pp-nature").all_inner_texts()) == {"Achat"})
    assert "vue=paypal" in page.url
    capturer("paypal")
    # Les prélèvements appariés : date bancaire, « J+n » et un lien vers le journal, comme l'explorateur
    page.select_option("#pp-natures select", "Prélèvement bancaire")
    attendre(lambda: "nature=Pr" in page.url)
    page.wait_for_selector("#pp-table tbody a")
    lien = page.locator("#pp-table tbody a").first.get_attribute("href")
    assert re.fullmatch(r"#/journal\?texte=[^&]+&mois=(1[0-2]|[1-9])", lien)
    assert re.search(r"J\+\d", page.inner_text("#pp-table tbody"))
    # Recharger garde la vue et la nature
    page.reload()
    page.wait_for_selector("#pp-table tbody tr")
    assert page.input_value("#pp-natures select") == "Prélèvement bancaire"
    assert erreurs == []


def test_surveillance_s_affiche(ouvrir):
    page, erreurs, capturer = ouvrir("surveillance", "#sv-non-ventiles")
    api = page.evaluate("async () => (await fetch('/api/surveillance')).json()")
    assert re.search(r"au 30/11/2026, date de la dernière opération du journal", page.inner_text("#sv-au"))
    # Les quatre blocs ont des lignes, et leur nombre dans le titre
    for bloc, nombre in (("#sv-attendues", len(api["attendues"])), ("#sv-ecarts", len(api["ecarts"])),
                         ("#sv-nouveaux", len(api["nouveaux"])), ("#sv-non-ventiles", len(api["non_ventiles"]["lignes"]))):
        assert nombre >= 1, bloc
        assert page.locator(f"{bloc} .su-ligne").count() == nombre, bloc
        assert re.search(rf"\b{nombre}\b", page.inner_text(f"{bloc} h2")), bloc
    # Les liens : la charge, le libellé au journal
    assert page.get_attribute("#sv-attendues .su-ligne a", "href") == "#/charges?texte=Assurance+habitation"
    assert re.search(r"Plusieurs montants : 38,45\s€ / 44,22\s€", page.inner_text("#sv-ecarts"))
    assert page.locator("#sv-ecarts .su-ligne svg").count() >= 1   # un écart : une icône, pas la couleur seule
    lien = page.get_attribute("#sv-nouveaux .su-ligne a", "href")
    assert lien.startswith("#/journal?texte=")
    capturer("surveillance")
    # « Créer une règle » ouvre Reclasser en masse avec le libellé prérempli et son aperçu
    cle = api["non_ventiles"]["lignes"][0]["cle"]
    page.locator("#sv-non-ventiles .su-ligne").first.locator("a", has_text="Créer une règle").click()
    page.wait_for_selector("#reclasser")
    assert page.input_value("#reclasser [name=texte]") == cle
    attendre(lambda: "Aperçu" in page.inner_text("#reclasser .cl-apercu"))
    assert erreurs == []
