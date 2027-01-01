"""La page Comptes : les comptes dans le menu, un virement noté, guetté, confirmé ou refusé."""
from outils import attendre

CREER = """async ([url, corps]) => (await fetch(url, { method: 'POST', headers: { 'X-Pecule': '1', 'Content-Type': 'application/json' },
  body: JSON.stringify(corps) })).json()"""


def test_comptes_et_virements(ouvrir):
    page, erreurs, capturer = ouvrir("comptes", "#co-comptes [data-compte]")
    aller = lambda route: page.goto(page.url.split("#")[0] + "#/" + route)
    api = lambda url: page.evaluate("(u) => fetch(u).then((r) => r.json())", url)
    d = api("/api/mes-comptes")
    attendre(lambda: page.locator("#rail a[href^='#/compte?id=']").count() == len(d["comptes"]))
    assert page.locator("#co-comptes [data-compte], #co-cartes [data-compte]").count() == len(d["comptes"])
    compte = next(c for c in d["comptes"] if c["nature"] == "courant")
    livret = next(b for b in d["bouts"] if b["genre"] == "livret")

    # noté : il attend, et la fiche du compte l'annonce
    page.click("#co-virement")
    page.select_option("#vi-form [name=de]", livret["ref"])
    page.select_option("#vi-form [name=vers]", livret["ref"])
    page.fill("#vi-form [name=montant]", "123,45")
    page.fill("#vi-form [name=date]", "2026-11-20")
    page.fill("#vi-form [name=note]", "Vacances")
    page.click("#vi-form [type=submit]")
    page.locator("#vi-form .ma-erreur", has_text="même compte").wait_for()
    page.select_option("#vi-form [name=vers]", f"compte:{compte['id']}")
    capturer("virement-formulaire")
    page.click("#vi-form [type=submit]")
    ligne = page.locator("#co-liste [data-virement]")
    ligne.locator("[data-statut='attendu']").wait_for()
    assert "+123,45" in page.inner_text(f"[data-compte='{compte['id']}']")
    capturer("comptes")

    # une ligne douteuse arrive : proposée dans À vérifier, confirmée là
    page.evaluate(CREER, ["/api/operations", {"date": "2026-11-21", "type": "Revenu", "libelle": "REMISE EXEMPLE", "montant": 12345,
                                              "compte": compte["nom"]}])
    aller("surveillance")
    page.locator("#sv-virements [data-vi=relier]").wait_for()
    capturer("surveillance-virements")
    page.click("#sv-virements [data-vi=ecarter]")
    attendre(lambda: page.locator("[data-vi=relier]").count() == 0)
    page.click("#toasts .toast-action")
    page.locator("#sv-virements [data-vi=relier]").wait_for()
    page.click("#sv-virements [data-vi=relier]")
    attendre(lambda: page.locator("#sv-virements").count() == 0)

    # la page du compte : le virement est retrouvé ; « Pas celle-ci » le remet en attente
    page.click("#nav [data-plier='liste-comptes']")
    page.click(f"#rail a[href='#/compte?id={compte['id']}']")
    page.locator("#co-graphique canvas").wait_for()
    page.click("#co-liste .vi-faits summary")
    page.locator("#co-liste [data-statut='retrouvé']").wait_for()
    capturer("compte")
    page.reload()                                       # la capture a redessiné la page : la liste est repliée
    page.click("#co-liste .vi-faits summary")
    page.click("#co-liste [data-vi=detacher]")
    ligne.locator("[data-statut='attendu']").wait_for()
    page.once("dialog", lambda b: b.accept())
    page.click("#co-liste [data-vi=supprimer]")
    page.locator("#co-liste .vi-vide").wait_for()
    assert erreurs == []


def test_un_nouveau_compte_et_son_solde(ouvrir):
    page, erreurs, capturer = ouvrir("comptes", "#co-comptes [data-compte]")
    page.evaluate(CREER, ["/api/comptes", {"id": None, "nom": "Compte commun", "nature": "courant", "numero_compte": None,
                                           "numero_carte": None, "decouvert": 0}])
    page.reload()
    page.locator("#co-comptes [data-compte]", has_text="Compte commun").click()
    page.fill("#co-solde [name=solde]", "1 250,40")
    page.fill("#co-solde [name=date]", "2026-11-30")
    page.click("#co-solde [type=submit]")
    attendre(lambda: "1 250,40" in page.inner_text("#co-tuiles").replace("\xa0", " ").replace("\u202f", " "))
    capturer("compte-nouveau")
    assert erreurs == []


def test_un_virement_depuis_un_livret(ouvrir):
    page, erreurs, _ = ouvrir("epargne", "#ep-table .ep-lien")
    page.locator("#ep-table .ep-lien").first.click()
    page.click("#lv-virement")
    assert page.input_value("#vi-form [name=de]").startswith("livret:")
    page.click("#vi-form [data-fermer]")
    attendre(lambda: page.locator("#vi-dialogue").count() == 0)
    assert erreurs == []
