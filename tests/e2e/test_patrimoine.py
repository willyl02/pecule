"""Le patrimoine avec les crédits repris tout seuls, et sa projection en trois scénarios. Données inventées."""
import re

from outils import attendre, dessine, series

ENVOYER = """async ([chemin, corps]) => { const r = await fetch(chemin, {method: 'POST', headers: {'X-Pecule': '1',
    'Content-Type': 'application/json'}, body: JSON.stringify(corps)}); if (!r.ok) throw new Error(await r.text()); }"""
CREDITS = [{"nom": "Prêt Maison Exemple", "famille": "immobilier", "restant_du": 9000000, "restant_au": "2026-11-15",
            "mensualite": 70000, "jour": 5, "taux": 0.018, "capital_emprunte": 15000000, "debut": "2018-05-05"},
           {"nom": "Prêt Voiture Exemple", "famille": "consommation", "restant_du": 400000, "restant_au": "2026-11-15",
            "mensualite": 20000, "jour": 8, "taux": 0.03, "capital_emprunte": 900000, "debut": "2024-08-08"}]


def _preparer(page, dette=True):
    """Les deux crédits d'ici à la place de ceux de la démo ; `dette` : saisie à la main avant eux, comme avant la 0.35.0."""
    page.evaluate("""async () => { for (const c of (await (await fetch('/api/credits')).json()).credits)
        await fetch(`/api/credits/${c.id}`, {method: 'DELETE', headers: {'X-Pecule': '1'}}); }""")
    if dette:
        page.evaluate(ENVOYER, ["/api/patrimoine/elements", {"nom": "Mon prêt maison", "genre": "dette", "date": "2026-01-01",
                                                             "valeur": 9500000}])
    for c in CREDITS:
        page.evaluate(ENVOYER, ["/api/credits", c])
    page.reload()
    page.wait_for_selector("#pa-graphique canvas")


def test_les_credits_entrent_dans_le_patrimoine(ouvrir):
    page, erreurs, capturer = ouvrir("patrimoine", "#pa-graphique")
    _preparer(page)
    assert "est-ce un crédit de ta page Crédits" in page.inner_text(".pa-question")
    assert page.locator("#pa-credits").count() == 0
    capturer("patrimoine-question")
    page.click(".pa-question [data-est-credit=oui]")
    page.wait_for_selector("#pa-credits")
    assert page.locator(".pa-question").count() == 0
    assert "2 crédits en cours" in page.inner_text("#pa-credits") and re.search(r"94\s000,00", page.inner_text("#pa-credits"))
    assert "comptée par la page Crédits" in page.inner_text(".pa-ailleurs")
    assert "ajoute la maison ou la voiture" in page.inner_text(".pa-note")
    capturer("patrimoine-credits")
    page.click(".pa-ailleurs [data-action=a-part]")          # se raviser : les deux comptent
    attendre(lambda: page.locator(".pa-ailleurs").count() == 0 and page.locator("#pa-credits").count() == 1)
    page.click("#pa-ajouter")
    assert "déjà comptés par la page Crédits" in page.inner_text("#pa-form")
    assert not erreurs


def test_la_projection_en_trois_scenarios(ouvrir):
    page, erreurs, capturer = ouvrir("patrimoine", ".pp-graphique canvas")
    _preparer(page, dette=False)
    carte = page.locator("section[data-carte='projection-patrimoine']")
    attendre(lambda: dessine(page, ".pp-graphique"))
    assert [s["nom"] for s in series(page, ".pp-graphique") if s["nom"] and not s["nom"].startswith("series")] == [
        "En mettant plus", "Comme maintenant", "Prudent", "Jusqu'ici"]
    assert carte.locator("[data-scenario]").count() == 3 and "Dans 5 ans, en novembre 2031" in carte.inner_text()
    assert "se libèrent" in carte.locator(".pp-phrases").inner_text()
    capturer("patrimoine-projection")
    avant = carte.locator("[data-scenario=milieu] .tb-valeur").inner_text()
    carte.locator("[name=liberees]").check()
    attendre(lambda: carte.locator("[data-scenario=milieu] .tb-valeur").inner_text() != avant)
    carte.locator("[name=mensuel]").fill("350")
    carte.locator("[name=mensuel]").press("Enter")
    attendre(lambda: re.search(r"350,00 € par mois", carte.locator("[data-scenario=milieu]").inner_text().replace("\u202f", " ").replace("\xa0", " ")))
    carte.locator("[name=annees]").select_option("10")
    attendre(lambda: "novembre 2036" in carte.inner_text())
    carte.locator(".pp-annees summary").click()
    assert carte.locator(".pp-annees tbody tr").count() == 10
    carte.locator("[name=ecart]").fill("beaucoup")
    carte.locator("[name=ecart]").press("Enter")
    attendre(lambda: "écris un nombre" in carte.locator(".ma-erreur").inner_text())
    page.reload()                                            # les réglages sont gardés
    page.wait_for_selector(".pp-graphique canvas")
    assert page.input_value(".pp-form [name=mensuel]") == "350,00" and page.is_checked(".pp-form [name=liberees]")
    assert not erreurs
