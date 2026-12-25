"""Lot 8 « Lire les PDF » dans le navigateur, sur la démo : « Lire un PDF », l'aperçu, le formulaire pré-rempli.
Les PDF sont inventés (tests/pdf/fabrique.py) et écrits dans tmp_path."""
from datetime import date

from outils import attendre

from tests.pdf import fabrique as F


def _eau_suivante():
    """La facture d'eau qui suit la dernière de la démo (index 1469 au 30/11/2026)."""
    remplacer = {"FACTURE du9décembre 2025": "FACTURE du18décembre 2026",
                 "DU 20/06/2025 AU 22/11/2025": "DU 01/12/2026 AU 14/12/2026",
                 "C00EX000001  15  900  960  22/11/2025": "C00EX000001  15  1469  1530  14/12/2026"}
    lignes = []
    for ligne in F.FACTURE_EAU:
        for avant, apres in remplacer.items():
            ligne = ligne.replace(avant, apres)
        lignes.append(ligne)
    return lignes


def _ecrire(tmp_path, nom, lignes):
    chemin = tmp_path / nom
    chemin.write_bytes(F.pdf(lignes))
    return str(chemin)


def _actions(page):
    return page.evaluate("fetch('/api/actions').then((r) => r.json())")


def test_lire_une_facture_d_eau_et_l_enregistrer(ouvrir, tmp_path):
    page, erreurs, capturer = ouvrir("eau", "#ma-factures")
    page.set_input_files("[data-lire-pdf]", _ecrire(tmp_path, "eau.pdf", _eau_suivante()))
    page.wait_for_selector(".lp-document.lp-pret")
    assert "Facture d'eau du 18 décembre 2026" in page.inner_text("#lp-apercu")
    page.screenshot(path=tmp_path / "eau-apercu-pdf.png")
    page.click(".lp-document [data-verifier]")
    page.wait_for_selector("#ma-dialogue[open] #ma-form.lu-depuis-pdf")
    form = "#ma-dialogue #ma-form"
    assert page.input_value(f"{form} [name=date_facture]") == "2026-12-18"
    assert page.input_value(f"{form} [name=index_fin]") == "1530"
    assert page.input_value(f"{form} [name=total_facture]") == "395,00"
    assert page.is_visible(f"{form} [data-champ=index_fin].lu-pdf")
    assert page.is_visible(f"{form} [data-champ=eau].lu-pdf")
    page.screenshot(path=tmp_path / "eau-formulaire-pdf.png")
    page.click(f"{form} button[type=submit]")
    page.wait_for_selector("#ma-dialogue:not([open])", state="attached")
    attendre(lambda: "18/12/2026" in page.inner_text("#ma-factures") or "18 déc" in page.inner_text("#ma-factures"))
    derniere = _actions(page)[0]
    assert derniere["quoi"] == "facture d'eau" and derniere["detail"].endswith("(lue dans un PDF)")
    capturer("eau-apres-pdf")
    assert not erreurs


def test_avis_d_impot_depuis_importer(ouvrir, tmp_path):
    page, erreurs, _ = ouvrir("importer", "#im-depot")
    page.set_input_files("#im-depot input", _ecrire(tmp_path, "avis.pdf", F.AVIS_IMPOT))
    page.wait_for_selector("#im-documents .lp-document.lp-pret")
    assert "Avis d'impôt 2026 sur les revenus 2025" in page.inner_text("#im-documents")
    page.click("#im-documents [data-verifier]")
    page.wait_for_selector("#fi-dialogue[open] #ir-form.lu-depuis-pdf")
    assert "onglet=impot" in page.url
    assert page.input_value("#ir-form [name=annee]") == "2025"
    assert page.input_value("#ir-form [name=revenu_fiscal]") == "74431,00"
    assert page.input_value("#ir-form [name=taux_marginal]") == "30"
    assert page.is_visible("#ir-form [data-champ=salaires_1].lu-pdf")
    page.click("#ir-form button[type=submit]")
    page.wait_for_selector("#fi-dialogue:not([open])", state="attached")
    attendre(lambda: _actions(page)[0]["detail"] == "2025 (lue dans un PDF)")
    assert not erreurs


def test_document_inconnu_message(ouvrir, tmp_path):
    page, erreurs, _ = ouvrir("fiscalite?onglet=locale", "#fl-saisir")
    page.set_input_files("[data-lire-pdf]", [_ecrire(tmp_path, "lettre.pdf", F.LETTRE_QUELCONQUE),
                                            _ecrire(tmp_path, "dechets.pdf", F.ECHEANCIER_DECHETS)])
    page.wait_for_selector(".lp-document.lp-inconnu")
    assert "Ce document n'est pas reconnu : saisis-le à la main." in page.inner_text(".lp-document.lp-inconnu")
    assert page.locator(".lp-document.lp-inconnu [data-verifier]").count() == 0
    assert page.locator(".lp-document.lp-pret [data-verifier]").count() == 2   # l'année et la précédente
    assert not erreurs


def test_annuler_n_ecrit_rien(ouvrir, tmp_path):
    page, erreurs, _ = ouvrir("fiscalite?onglet=taxe-fonciere", "#tf-saisir")
    avant = len(_actions(page))
    page.set_input_files("[data-lire-pdf]", _ecrire(tmp_path, "tf.pdf", F.AVIS_TAXE_FONCIERE))
    page.wait_for_selector(".lp-document.lp-pret")
    page.click(".lp-document [data-verifier]")
    page.wait_for_selector("#fi-dialogue[open] #tf-form.lu-depuis-pdf")
    assert page.input_value("#tf-form [name=base]") == "3120,00"
    assert page.input_value("#tf-form [name=commune]") == "41,2"
    page.click("#tf-form [data-action=fermer]")
    page.wait_for_selector("#fi-dialogue:not([open])", state="attached")
    assert len(_actions(page)) == avant
    assert not erreurs


def test_lecture_au_telephone(ouvrir, tmp_path):
    page, erreurs, _ = ouvrir("electricite", "#ma-factures")
    page.set_viewport_size({"width": 375, "height": 800})
    page.set_input_files("[data-lire-pdf]", [_ecrire(tmp_path, "avoir.pdf", F.AVOIR_ELECTRICITE),
                                            _ecrire(tmp_path, "lettre.pdf", F.LETTRE_QUELCONQUE)])
    page.wait_for_selector(".lp-document.lp-rien")
    assert "rien à enregistrer" in page.inner_text(".lp-document.lp-rien")
    assert page.evaluate("document.documentElement.scrollWidth") <= 375
    assert not erreurs


def test_l_echeancier_de_la_facture_d_eau_met_la_charge_a_jour(ouvrir, tmp_path):
    lignes = [l.replace("{a}", str(date.today().year + 1)) for l in F.FACTURE_EAU_ECHEANCIER]
    lignes = [l.replace("8 juillet 2026", "18 décembre 2026").replace("960  1010  Relevé  18/05/2026", "1469  1530  Relevé  14/12/2026")
              for l in lignes]
    page, erreurs, capturer = ouvrir("eau", "#ma-factures")
    bloc = page.locator("#ma-dialogue[open] #ma-echeancier")

    def lire():
        page.set_input_files("[data-lire-pdf]", _ecrire(tmp_path, "eau.pdf", lignes))
        page.click(".lp-document [data-verifier]")
        bloc.wait_for()

    lire()
    capturer("eau-echeancier")
    page.reload()                       # la capture change de thème, ce qui redessine la page et ferme le formulaire
    page.wait_for_selector("#ma-factures")
    lire()
    assert "599,96" in bloc.inner_text() and "solde de la facture" in bloc.inner_text()
    assert "Eau" in bloc.locator("[name=ech_charge] option:checked").inner_text()
    assert bloc.locator("[data-ech-doublon]:visible").count() == 0
    bloc.locator("[name=poser_echeancier]").uncheck()
    assert not bloc.locator("[name=ech_charge]").is_visible()
    bloc.locator("[name=poser_echeancier]").check()
    page.click("#ma-form button[type=submit]")
    page.wait_for_selector("#ma-dialogue:not([open])", state="attached")
    page.goto(page.url.split("#")[0] + "#/charges")
    etiquette = page.locator(".rc-echeancier")
    etiquette.first.wait_for()
    assert etiquette.count() == 1
    ligne = page.locator("tr", has=etiquette)
    assert "599,96" in ligne.inner_text() and "50,00" in ligne.inner_text()
    ligne.locator("td").first.click()
    page.locator(".rc-aide-echeancier").wait_for()
    capturer("charges-echeancier")
    assert not erreurs


def test_saisir_l_echeancier_d_electricite(ouvrir):
    page, erreurs, capturer = ouvrir("electricite", "#ma-factures")
    page.click("[data-action=echeancier]")
    form = page.locator("#ma-ech-form")
    form.locator("[name=ech_montant]").fill("70")
    form.locator("[name=ech_nombre]").fill("11")
    attendre(lambda: "770,00" in form.locator("[data-ech-apercu]").inner_text())
    form.locator("[name=ech_solde]").fill("30")
    form.locator("[type=submit]").click()
    attendre(lambda: "date de prélèvement du solde" in form.locator(".ma-erreur").inner_text())
    form.locator("[name=ech_solde]").fill("")
    assert "Électricité" in form.locator("[name=ech_charge] option:checked").inner_text()
    capturer("electricite-echeancier")
    if not form.is_visible():              # la capture change de thème, ce qui peut redessiner la page
        page.reload()
        page.click("[data-action=echeancier]")
        form.locator("[name=ech_montant]").fill("70")
    form.locator("[type=submit]").click()
    page.wait_for_selector("#ma-dialogue:not([open])", state="attached")
    attendre(lambda: "70,00" in page.inner_text("#ma-tuiles"))
    page.goto(page.url.split("#")[0] + "#/charges")
    page.locator("tr", has=page.locator(".rc-echeancier")).get_by_text("770,00").wait_for()
    assert not erreurs


def test_la_facture_d_electricite_propose_son_echeancier(ouvrir, tmp_path):
    page, erreurs, capturer = ouvrir("electricite", "#ma-factures")
    page.set_input_files("[data-lire-pdf]", _ecrire(tmp_path, "elec.pdf", F.FACTURE_ELECTRICITE))
    page.click(".lp-document [data-verifier]")
    bloc = page.locator("#ma-dialogue[open] #ma-echeancier")
    bloc.wait_for()
    assert page.input_value("#ma-form [name=reglees]") in ("1100,00", "1 100,00")
    assert "100,00" in bloc.locator("[data-ech-solde-facture]").inner_text()
    assert not bloc.locator("[name=ech_montant]").is_visible()
    bloc.locator("[name=poser_echeancier]").check()
    assert bloc.locator("[name=ech_solde]").input_value() == "100,00"
    capturer("electricite-facture-echeancier")
    assert not erreurs


def test_lire_l_echeancier_d_electricite(ouvrir, tmp_path):
    an = date.today().year + 1
    page, erreurs, capturer = ouvrir("electricite", "#ma-factures")
    lignes = [l.replace("{a}", str(an)) for l in F.ECHEANCIER_ELECTRICITE]

    def lire():
        page.set_input_files("[data-lire-pdf]", _ecrire(tmp_path, "echeancier.pdf", lignes))
        page.click(".lp-document [data-verifier]")
        page.wait_for_selector("#ma-ech-form")
    lire()
    form = page.locator("#ma-ech-form")
    assert "765,50" in form.inner_text() and "Électricité" in form.locator("[name=ech_charge] option:checked").inner_text()
    capturer("electricite-echeancier-pdf")
    if not form.is_visible():              # la capture change de thème, ce qui peut redessiner la page
        page.reload()
        page.wait_for_selector("#ma-factures")
        lire()
    form.locator("[type=submit]").click()
    page.wait_for_selector("#ma-dialogue:not([open])", state="attached")
    page.goto(page.url.split("#")[0] + "#/charges")
    page.locator("tr", has=page.locator(".rc-echeancier")).get_by_text("765,50").wait_for()
    assert not erreurs
