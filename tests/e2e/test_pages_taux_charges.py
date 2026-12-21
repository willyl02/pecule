"""Le taux de charges fixes (0.17.0), sur la démo : en tête de la page Charges, et sur le Tableau de bord une fois la
tuile ajoutée ; mettre une charge en pause le fait baisser."""
from outils import attendre, dessine, series


def _api(page, url):
    return page.evaluate("async (u) => (await fetch(u)).json()", url)


def test_taux_de_charges_fixes_sur_charges_et_au_tableau_de_bord(ouvrir):
    page, erreurs, capturer = ouvrir("charges", "#tc-taux")
    t = _api(page, "/api/charges/taux")
    assert t["revenus_mode"] == "mediane" and t["revenus"] == t["revenus_mediane"]
    assert t["revenus"] > 0 and 0 < t["taux"] < 1 and t["epargne"] > 0 and t["postes"][0]["mensuel"] > 0
    texte = page.inner_text("#tc-taux")
    assert "%" in texte and "charges fixes par mois" in texte and "versés sur l'épargne" in texte
    assert page.locator("#tc-postes li").count() == min(len(t["postes"]), 7)
    assert any(p["groupe"] == "Crédits" for p in t["postes"])
    # Mois par mois : douze barres et le taux lissé en pointillé
    assert len(t["par_mois"]) == 12 and t["mois_max"]
    attendre(lambda: dessine(page, "#tc-g-mois"))
    assert [x["nom"] for x in series(page, "#tc-g-mois")] == ["Taux du mois", "Taux lissé sur l'année"]
    assert "Le plus chargé" in page.inner_text("#tc-taux")
    capturer("taux-charges")

    # La roue crantée : la moyenne de l'année à la place du mois médian
    page.click("[data-zone='charges-haut'] > [data-carte='taux-charges'] > .tuile-roue")
    page.wait_for_selector("#vue-reglage[open]")
    assert page.input_value("#vue-reglage [name=revenus]") == "mediane"
    page.select_option("#vue-reglage [name=revenus]", "moyenne")
    page.click("#vue-reglage button[type=submit]")
    attendre(lambda: "par mois en moyenne" in page.inner_text("#tc-taux"))

    # Une charge en pause sort du taux
    page.locator("#rc-table tbody tr[data-id]", has_text="Électricité").first.click()
    page.click("#rc-table form.rc-form [data-pause][data-valeur='1']")
    attendre(lambda: _api(page, "/api/charges/taux")["charges"] == t["charges"] - 9600)

    # Au Tableau de bord : « Ajouter une tuile »
    page.goto(page.url.split("#")[0] + "#/tableau-de-bord")
    page.click("#tb-modifier")
    page.click("#tb-ajouter")
    page.click("#tb-catalogue [data-ajouter='taux-charges']")
    page.wait_for_selector("#tb-cartes [data-carte='taux-charges'] #tc-taux")
    assert not erreurs
