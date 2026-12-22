"""Le passage à l'année suivante, sur la démo : la Prévision reprend les budgets, « Préparer » les copie pour de bon."""
from datetime import date

from outils import attendre


def _api(page, url):
    return page.evaluate("async (u) => (await fetch(u)).json()", url)


def _salaires(page, id, annee, montants):
    page.evaluate("""async ([id, annee, montants]) => { const r = await fetch(`/api/revenus/${id}/mois`, {method: 'PUT',
        headers: {'X-Pecule': '1', 'Content-Type': 'application/json'}, body: JSON.stringify({annee, montants})});
        if (!r.ok) throw new Error(await r.text()); }""", [id, annee, montants])


def test_preparer_l_annee_suivante(ouvrir):
    annee = date.today().year + 1
    page, erreurs, capturer = ouvrir(f"prevision?annee={annee}", "#pv-preparer")
    d = _api(page, f"/api/prevision?annee={annee}")
    assert d["a_preparer"]["depuis"] == 2026 and d["synthese"]["fin_annee"] != 0
    assert "2026" in page.inner_text("#pv-preparer") and page.locator("#pv-table [data-repris]").count() > 0
    capturer("prevision-annee-suivante")
    page.click("[data-preparer]")
    attendre(lambda: page.locator("#pv-preparer").count() == 0)
    assert page.locator("#pv-table [data-repris]").count() == 0
    apres = _api(page, f"/api/prevision?annee={annee}")
    assert apres["a_preparer"] is None and apres["synthese"] == d["synthese"]          # mêmes montants, à elle
    assert not erreurs


def test_primes_reprises_dans_la_grille(ouvrir):
    page, erreurs, capturer = ouvrir("revenus", "#rc-table tbody tr[data-id]")
    revenu = next(r for r in _api(page, "/api/revenus") if r["libelle"] == "Salaire Personne A")
    cette_annee = date.today().year
    page.click(f"#rc-table tr[data-id='{revenu['id']}'] td.rc-lib")
    form = page.locator(".rc-edition .rc-form")
    form.locator("[name=variable]").check()
    attendre(lambda: "retrouvée" in form.locator(".rv-critere").inner_text())
    _salaires(page, revenu["id"], cette_annee, [None] * 4 + [500000] + [None] * 7)
    assert form.locator("[data-repris]").is_hidden()
    form.locator("[name=annee_mois]").select_option(str(cette_annee + 1))
    attendre(lambda: form.locator("[data-mois='5']").input_value() == "5000,00")
    assert f"repris de {cette_annee}" in form.locator("[data-repris]").inner_text().lower()
    capturer("primes-reprises")
    assert not erreurs
