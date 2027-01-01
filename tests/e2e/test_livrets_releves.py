"""Les livrets d'après la banque : importer leurs CSV depuis Épargne, saisir le solde affiché avec sa date."""
from outils import attendre

ENTETE = ("Date de comptabilisation;Libelle simplifie;Libelle operation;Reference;Informations complementaires;Type operation;"
          "Categorie;Sous categorie;Debit;Credit;Date operation;Date de valeur;Pointage operation\n")
LIGNES = [("11/12/2026", "VIR SEPA EXEMPLE", "", "+150,00"), ("09/09/2026", "VIREMENT INTERNE EXEMPLE", "-200,00", "")]
CSV = (ENTETE + "".join(f"{j};{n};{n};;;Virement;X;Y;{d};{c};{j};{j};0\n" for j, n, d, c in LIGNES)).encode()


def _fichier(nom, contenu=CSV):
    return {"name": nom, "mimeType": "text/csv", "buffer": contenu}


def test_importer_les_releves_des_livrets(ouvrir):
    page, erreurs, capturer = ouvrir("epargne", "#ep-table tbody tr")
    lire = lambda: page.evaluate("async () => (await (await fetch('/api/epargne?annee=2026')).json()).livrets[0]")
    releve = _fichier("operations_00000000042_01012026_15122026.csv")
    page.set_input_files("#ep-livrets .ep-importer input", [releve, _fichier("notes.csv", b"rien")])
    page.wait_for_selector("#ep-releves [data-fichier='0']")
    assert "n'est pas un relevé reconnu" in page.inner_text("#ep-releves")
    page.fill("#ep-releves [name=solde]", "5 400,00")
    page.click("#ep-releves [type=submit]")
    assert "Choisis le livret" in page.inner_text("#ep-releves .ma-erreur")
    page.select_option("#ep-releves [name=livret]", index=1)
    assert page.inner_text("#ep-releves .ma-erreur") == ""
    capturer("livrets-releves-dialogue")
    page.set_viewport_size({"width": 375, "height": 800})
    assert page.evaluate("() => { const d = document.querySelector('#ep-releves'); return d.scrollWidth <= d.clientWidth; }")
    page.set_viewport_size({"width": 1280, "height": 900})
    page.click("#ep-releves [type=submit]")
    page.wait_for_selector("#ep-table .ep-banque")
    livret = lire()
    assert (livret["versements"], livret["retraits"], livret["solde_estime"]) == (15000, 20000, 540000)
    assert livret["soldes_vus"] == [{"date": "2026-12-15", "solde": 540000}]
    capturer("livrets-releves-tableau")
    # la fois suivante, le livret est reconnu à son numéro
    page.set_input_files("#ep-livrets .ep-importer input", [releve])
    page.wait_for_selector("#ep-releves [data-fichier='0']")
    assert page.input_value("#ep-releves [name=livret]") == str(livret["id"])
    page.click("#ep-releves [data-action=fermer]")
    # un clic sur le solde estimé : celui de la banque, avec sa date
    page.click("#ep-table .ep-saisie[data-action=solde-a-date]")
    page.fill("#ep-solde-date [name=solde]", "5 410,00")
    page.fill("#ep-solde-date [name=date]", "2026-12-14")
    capturer("livrets-solde-banque")
    page.click("#ep-solde-date [data-action=retirer-solde]")
    attendre(lambda: lire()["soldes_vus"] == [])
    page.locator("#ep-dialogue").wait_for(state="detached")
    page.goto(page.url.split("#")[0] + f"#/livret?id={livret['id']}")
    page.click("#lv-solde")
    page.fill("#ep-solde-date [name=solde]", "5 410,00")
    page.click("#ep-solde-date [type=submit]")
    attendre(lambda: lire()["solde_estime"] == 541000)
    # relevés retirés : les mouvements reviennent du journal
    page.locator("#ep-dialogue").wait_for(state="detached")
    page.click("#lv-solde")
    page.once("dialog", lambda d: d.accept())
    page.click("#ep-solde-date [data-action=oublier]")
    attendre(lambda: lire()["releve_jusqu_au"] is None)
    assert erreurs == []
