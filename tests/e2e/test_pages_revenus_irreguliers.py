"""Revenus irréguliers dans le navigateur, sur la démo : la case « salaire irrégulier », la grille des douze mois
préremplie avec le réel des mois finis, l'enregistrement, puis la Prévision qui suit ces montants."""
from datetime import date

from outils import attendre


def _api(page, url):
    return page.evaluate("async (u) => (await fetch(u)).json()", url)


def test_salaire_irregulier_de_la_case_a_la_prevision(ouvrir):
    page, erreurs, capturer = ouvrir("revenus", "#rc-table tbody tr[data-id]")
    revenu = next(r for r in _api(page, "/api/revenus") if r["libelle"] == "Salaire Personne A")
    page.click(f"#rc-table tr[data-id='{revenu['id']}'] td.rc-lib")
    form = page.locator(".rc-edition .rc-form")
    assert form.locator(".rv-mois").is_hidden()
    form.locator("[name=variable]").check()
    assert form.locator(".rv-mois").is_visible()
    attendre(lambda: "retrouvée" in form.locator(".rv-critere").inner_text())
    mois = date.today().month
    remplis = [form.locator(f"[data-mois='{m}']").input_value() for m in range(1, 13)]
    assert any(remplis[:mois - 1]) and not any(remplis[mois - 1:])   # le réel des mois finis, rien après
    form.locator(f"[data-mois='{mois}']").fill("5 432,10")
    form.locator(f"[data-prime-mois='{mois}']").fill("1 000")
    form.locator("button[type=submit]").click()
    attendre(lambda: page.locator(".rc-edition").count() == 0)
    ligne = next(r for r in _api(page, "/api/revenus") if r["id"] == revenu["id"])
    assert ligne["variable"] is True and ligne["mois_prevus"][mois - 1] == 543210
    assert ligne["primes_prevues"][mois - 1] == 100000
    assert "irrégulier" in page.locator(f"#rc-table tr[data-id='{revenu['id']}']").inner_text()
    page.click(f"#rc-table tr[data-id='{revenu['id']}'] td.rc-lib")              # rouverte : la grille enregistrée
    assert form.locator(f"[data-mois='{mois}']").input_value() == "5432,10"
    assert form.locator(f"[data-prime-mois='{mois}']").input_value().startswith("1000")
    page.locator(".rc-edition .rv-mois").scroll_into_view_if_needed()
    capturer("revenu-irregulier")

    prevision = _api(page, f"/api/prevision?annee={date.today().year}")
    salaires = next(x for x in prevision["lignes"] if (x["poste"], x["categorie"]) == ("revenu", "Salaires"))
    assert salaires["suit_revenus"] is True
    page.goto(page.url.split("#")[0] + "#/prevision")
    attendre(lambda: page.locator("tr[data-poste=revenu][data-categorie=Salaires]").count() == 1)
    assert "revenus" in page.locator("tr[data-poste=revenu][data-categorie=Salaires] .pv-reglage-cell").inner_text()
    assert not erreurs
