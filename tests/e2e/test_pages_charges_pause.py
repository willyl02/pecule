"""Une charge mise en pause dans le navigateur, sur la démo : elle passe, grisée, dans le bloc « En pause », sort du
total et de la synthèse, puis « Réactiver » la remet en service telle quelle."""
from outils import attendre


def _api(page, url):
    return page.evaluate("async (u) => (await fetch(u)).json()", url)


def test_mettre_une_charge_en_pause_puis_la_reactiver(ouvrir):
    page, erreurs, capturer = ouvrir("charges", "#rc-table tbody tr[data-id]")
    actives = page.locator("#rc-table tbody tr[data-id]").count()
    assert page.locator("#rc-pauses").is_hidden()                        # rien en pause : pas de bloc
    total = int(page.get_attribute("#rc-table [data-total]", "data-valeur"))
    annee = _api(page, "/api/charges/synthese?annee=2026")["total_annuel"]

    page.locator("#rc-table tbody tr[data-id]", has_text="Électricité").first.click()
    page.click("#rc-table form.rc-form [data-pause][data-valeur='1']")
    attendre(lambda: page.locator("#rc-table tbody tr[data-id]").count() == actives - 1)
    assert page.locator("#rc-pauses").is_visible()
    assert "1" in page.inner_text("#rc-pauses summary")
    attendre(lambda: int(page.get_attribute("#rc-table [data-total]", "data-valeur")) == total - 9600 * 12)
    assert _api(page, "/api/charges/synthese?annee=2026")["total_annuel"] == annee - 9600 * 12
    page.click("#rc-pauses summary")
    ligne = page.locator("#rc-table-pause tr.rc-en-pause", has_text="Électricité")
    assert "en pause depuis le" in ligne.inner_text()
    capturer("charges-en-pause")

    # une recherche qui ne trouve que la charge en pause ouvre le bloc
    page.click("#rc-pauses summary")
    page.fill("#rc-filtres [name=texte]", "électricité")
    attendre(lambda: page.locator("#rc-pauses").evaluate("(d) => d.open"))
    page.fill("#rc-filtres [name=texte]", "")

    ligne.locator("[data-pause][data-valeur='0']").click()
    attendre(lambda: page.locator("#rc-table tbody tr[data-id]").count() == actives)
    assert page.locator("#rc-pauses").is_hidden()
    charge = next(c for c in _api(page, "/api/charges") if c["libelle"] == "Électricité")
    assert charge["suspendue_le"] is None and charge["montant"] == 9600 and charge["libelle_bancaire"] == "ENERGIE EXEMPLE"
    assert not erreurs


def test_charge_d_un_credit_echeances_restantes_et_retrait_a_la_fin(ouvrir):
    page, erreurs, capturer = ouvrir("charges", "#rc-table tbody tr[data-id]")
    charge = next(c for c in _api(page, "/api/charges") if c["libelle"] == "Crédit immobilier")
    assert charge["credit"]["echeances"] > 0 and not charge["credit"]["termine"]
    ligne = page.locator("#rc-table tbody tr[data-id]", has_text="Crédit immobilier").first
    assert f"{charge['credit']['echeances']} échéances restantes" in ligne.locator(".rc-echeances").inner_text()
    ligne.click()
    case = page.locator("#rc-table form.rc-form [name=fin_avec_credit]")
    assert "dernière échéance le" in page.inner_text("#rc-table form.rc-form .rc-fin-credit")
    case.check()
    page.click("#rc-table form.rc-form [type=submit]")
    attendre(lambda: next(c for c in _api(page, "/api/charges") if c["libelle"] == "Crédit immobilier")["fin_avec_credit"])
    attendre(lambda: "retirée à la fin" in page.locator("#rc-table tbody tr[data-id]", has_text="Crédit immobilier")
             .first.inner_text())
    # une charge sans crédit n'a pas la case
    page.locator("#rc-table tbody tr[data-id]", has_text="Électricité").first.click()
    assert page.locator("#rc-table form.rc-form [name=fin_avec_credit]").count() == 0
    capturer("charges-credit-echeances")
    assert not erreurs
