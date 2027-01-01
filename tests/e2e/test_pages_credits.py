"""Les Crédits dans le navigateur, sur la démo : la synthèse (cartes, répartition, frise, rubriques, tableau), les
pages de rubrique (un graphique par crédit, raccord au journal), la saisie et l'import d'un fichier."""
import json

from outils import attendre, dessine


def _api(page, url):
    return page.evaluate("async (u) => (await fetch(u)).json()", url)


def _credit(page, nom):
    return next(c for c in _api(page, "/api/credits")["credits"] if c["nom"] == nom)


def test_synthese_des_credits(ouvrir):
    page, erreurs, capturer = ouvrir("credits", "#cr-tableau")
    # les trois cartes : mes crédits, la répartition en anneaux, la frise
    attendre(lambda: dessine(page, "#cr-ensemble") and dessine(page, "#cr-mensualites"))
    # masquer un type dans une légende resserre l'axe du temps de ce graphique-là (l'immobilier court le plus loin)
    longueur = """(id) => echarts.getInstanceByDom(document.querySelector(id)).getOption().xAxis[0].data.length"""
    avant = page.evaluate(longueur, "#cr-mensualites")
    page.evaluate("""() => echarts.getInstanceByDom(document.querySelector('#cr-mensualites'))
        .dispatchAction({ type: 'legendToggleSelect', name: 'Immobilier' })""")
    attendre(lambda: page.evaluate(longueur, "#cr-mensualites") < avant / 2)
    assert page.evaluate(longueur, "#cr-ensemble") == avant              # l'autre graphique garde sa légende
    page.evaluate("""() => echarts.getInstanceByDom(document.querySelector('#cr-mensualites'))
        .dispatchAction({ type: 'legendToggleSelect', name: 'Immobilier' })""")
    attendre(lambda: page.evaluate(longueur, "#cr-mensualites") == avant)
    attendre(lambda: dessine(page, "#cr-anneau-restant") and dessine(page, "#cr-anneau-mensualites"))
    attendre(lambda: dessine(page, "#cr-frise"))
    assert page.locator("#cr-tuiles .tb-tuile").count() == 5
    types = page.locator("#cr-repartition tbody td:first-child").all_inner_texts()
    assert [t.split(" (")[0] for t in types] == ["Immobilier", "Auto, moto", "Renouvelable"]
    # une carte par rubrique, qui mène à sa page
    assert page.locator(".cr-rubrique").evaluate_all("(l) => l.map((a) => a.getAttribute('href'))") == [
        "#/credits-immobilier", "#/credits-banque", "#/credits-organismes"]
    assert page.locator("#cr-tableau tbody tr").count() == 4
    capturer("credits-synthese")
    page.click("#cr-tableau a:has-text('Réserve d\\'argent')")
    page.wait_for_selector(".cr-credit.cr-vise")
    assert "Réserve d'argent" in page.inner_text(".cr-vise h3")
    assert page.url.endswith("#/credits-organismes?credit=" + str(_credit(page, "Réserve d'argent")["id"]))
    assert not erreurs


def test_pages_de_rubrique(ouvrir):
    page, erreurs, capturer = ouvrir("credits-immobilier", ".cr-credit")
    immo = _credit(page, "Prêt immobilier")
    attendre(lambda: dessine(page, f"[data-graphique='{immo['id']}']"))
    assert page.locator(f".cr-credit[data-id='{immo['id']}'] .cr-paiements li").count() > 0   # échéances du journal
    assert "Voir au journal" in page.locator(f".cr-credit[data-id='{immo['id']}'] .cr-journal").inner_text()
    assert page.locator(".cr-famille h2").count() == 0                       # un seul type : pas de sous-titre
    page.goto(page.url.split("#")[0] + "#/credits-organismes")
    page.wait_for_selector(".cr-utilisation")
    assert page.locator(".cr-famille h2").all_inner_texts() == ["Crédits renouvelables", "Cartes de crédit"]
    assert page.locator(".cr-credit h3").all_inner_texts() == ["Réserve d'argent", "Carte magasin"]
    assert page.locator(".cr-utilisation h4").all_inner_texts() == ["Lave-linge en 10 fois"]
    assert page.locator("#cr-ensemble").count() == 0                       # un seul crédit en cours : sa courbe suffit
    capturer("credits-organismes")
    page.goto(page.url.split("#")[0] + "#/credits-banque")
    page.wait_for_selector(".cr-credit")
    assert page.inner_text("h1") == "Crédits à la consommation · Banque Exemple"
    assert page.locator(".cr-credit h3").all_inner_texts() == ["Prêt auto"]
    assert not erreurs


def test_ajouter_modifier_supprimer_un_credit(ouvrir):
    page, erreurs, _ = ouvrir("credits-banque", ".cr-credit")
    page.click("#cr-ajouter")
    assert page.input_value("#cr-form [name=rubrique]") == "banque"
    page.fill("#cr-form [name=nom]", "Prêt travaux Exemple")
    page.select_option("#cr-form [name=famille]", "travaux")
    assert not page.is_visible("#cr-form [data-parent]")
    page.fill("#cr-form [name=restant_du]", "5 000")
    page.fill("#cr-form [name=mensualite]", "250")
    page.fill("#cr-form [name=taux]", "3,5")
    page.fill("#cr-form [name=jour]", "12")
    page.fill("#cr-form [name=details]", "Type de contrat : Prêt travaux\nGarantie : Aucune")
    page.click("#cr-form button[type=submit]")
    attendre(lambda: "Prêt travaux Exemple" in page.locator(".cr-credit h3").all_inner_texts())
    c = _credit(page, "Prêt travaux Exemple")
    assert (c["restant_du"], c["mensualite"], c["taux"], c["jour"], c["famille"], c["rubrique"]) == (
        500000, 25000, 0.035, 12, "travaux", "banque")
    assert c["details"] == [["Type de contrat", "Prêt travaux"], ["Garantie", "Aucune"]]
    carte = page.locator(f".cr-credit[data-id='{c['id']}']")
    assert "Type de contrat" in carte.locator(".cr-contrat").text_content()
    attendre(lambda: dessine(page, f"[data-graphique='{c['id']}']"))
    # un taux illisible reste dans la fenêtre
    carte.locator("[data-action=modifier]").click()
    page.fill("#cr-form [name=taux]", "beaucoup")
    page.click("#cr-form button[type=submit]")
    attendre(lambda: "Taux nominal illisible" in page.inner_text("#cr-form .ma-erreur"))
    # changer de rubrique : le crédit quitte la page
    page.fill("#cr-form [name=taux]", "3,5")
    page.select_option("#cr-form [name=rubrique]", "organisme")
    page.click("#cr-form button[type=submit]")
    attendre(lambda: page.locator(f".cr-credit[data-id='{c['id']}']").count() == 0)
    assert _credit(page, "Prêt travaux Exemple")["rubrique"] == "organisme"
    page.goto(page.url.split("#")[0] + "#/credits-organismes")
    page.wait_for_selector(f".cr-credit[data-id='{c['id']}']")
    page.locator(f".cr-credit[data-id='{c['id']}'] [data-action=supprimer]").click()
    attendre(lambda: page.locator(f".cr-credit[data-id='{c['id']}']").count() == 0)
    assert not erreurs


def test_importer_un_fichier(ouvrir, tmp_path):
    page, erreurs, _ = ouvrir("credits", "#cr-tableau")
    fichier = tmp_path / "credits.json"
    fichier.write_text(json.dumps({"credits": [
        {"nom": "Prêt importé Exemple", "famille": "immobilier", "reference": "IMP-1", "restant_du": 1000000,
         "restant_au": "2026-12-01", "mensualite": 50000, "taux": 0.01, "jour": 5},
        {"nom": "Réserve importée", "famille": "renouvelable", "preteur": "Organisme Exemple", "plafond": 200000,
         "restant_du": 30000,
         "utilisations": [{"nom": "Achat Exemple en 6 fois", "restant_du": 30000, "mensualite": 5000}]},
    ]}), encoding="utf-8")
    page.set_input_files("#cr-fichier", str(fichier))
    attendre(lambda: page.locator("#cr-tableau tbody tr", has_text="Prêt importé Exemple").count() == 1)
    assert _credit(page, "Réserve importée")["rubrique"] == "organisme"
    # réimporter met à jour sans doublon
    page.set_input_files("#cr-fichier", str(fichier))
    page.wait_for_timeout(500)
    assert page.locator("#cr-tableau tbody tr", has_text="Prêt importé Exemple").count() == 1
    assert not erreurs


def test_charge_reliee_a_son_credit(ouvrir):
    """Dans Charges, la charge qui paie un crédit a un lien vers sa fiche ; la fiche renvoie à la charge."""
    page, erreurs, _ = ouvrir("charges", "#rc-tableau tr[data-id]")
    lien = page.locator("#rc-tableau tr[data-id]", has_text="Crédit immobilier").locator("a.rc-credit")
    assert lien.inner_text().strip() == "crédit : Prêt immobilier"
    assert page.locator("#rc-tableau a.rc-credit").count() == 1
    lien.click()
    page.wait_for_selector(".cr-credit.cr-vise")
    assert page.inner_text(".cr-vise h3") == "Prêt immobilier"
    assert "#/credits-immobilier?credit=" in page.url
    page.click(".cr-vise .cr-charges a")
    page.wait_for_selector("#rc-tableau tr[data-id]")
    assert "#/charges?texte=" in page.url
    assert not erreurs


def test_renommer_un_credit_plusieurs_fois_et_apres_un_detour(ouvrir):
    """Chaque dessin de la page rebranchait les boutons sans débrancher les anciens : après un enregistrement ou un
    passage sur une autre page de crédits, « Modifier » visait une fenêtre disparue (« showModal » en erreur)."""
    page, erreurs, _ = ouvrir("credits-organismes", ".cr-credit")
    reserve = _credit(page, "Réserve d'argent")
    for nom in ("Réserve du quotidien", "Réserve d'argent"):
        page.locator(f".cr-credit[data-id='{reserve['id']}'] [data-action=modifier]").first.click()
        page.wait_for_selector("#cr-dialogue[open]")
        page.fill("#cr-form [name=nom]", nom)
        page.click("#cr-form button[type=submit]")
        attendre(lambda: any(c["nom"] == nom and c["id"] == reserve["id"]
                             for c in _api(page, "/api/credits")["credits"]))
        page.wait_for_selector("#cr-dialogue:not([open])", state="attached")
        # le dessin suivant remplace la page : attendre qu'il montre le nouveau nom avant de cliquer à nouveau
        attendre(lambda: page.locator(f".cr-credit[data-id='{reserve['id']}'] h3").inner_text() == nom)
    page.click("a[href='#/credits-banque']")
    page.wait_for_selector(".cr-credit")
    page.click("a[href='#/credits-organismes']")
    page.wait_for_selector(f".cr-credit[data-id='{reserve['id']}']")
    page.locator(f".cr-credit[data-id='{reserve['id']}'] [data-action=modifier]").first.click()
    page.wait_for_selector("#cr-dialogue[open]")
    # le choix « achat en plusieurs fois sur » tient dans la fenêtre
    assert page.evaluate("""() => { const s = document.querySelector('#cr-form [name=parent_id]');
        return s.getBoundingClientRect().right <= s.closest('.field').getBoundingClientRect().right + 1; }""")
    page.click("#cr-form [data-action=fermer]")
    assert page.locator(".toast.erreur").count() == 0
    assert not erreurs


def test_remboursement_anticipe_surveille(ouvrir):
    page, erreurs, capturer = ouvrir("credits-banque", ".cr-credit")
    auto = _credit(page, "Prêt auto")
    carte = f".cr-credit[data-id='{auto['id']}']"
    page.click(f"{carte} [data-action=anticiper]")
    page.wait_for_selector("#cr-form-anticipe")
    assert page.is_checked("#cr-form-anticipe [name=surveiller]")
    page.fill("#cr-form-anticipe [name=montant]", "deux mille")
    page.click("#cr-form-anticipe button[type=submit]")
    assert "Montant illisible" in page.inner_text("#cr-form-anticipe .ma-erreur")
    page.fill("#cr-form-anticipe [name=montant]", "1 000")
    page.check("#cr-form-anticipe [name=effet][value=mensualite]")
    page.click("#cr-form-anticipe button[type=submit]")
    page.wait_for_selector(f"{carte} .cr-anticipes li")
    ligne = page.locator(f"{carte} .cr-anticipes li").inner_text()
    assert "1\u00a0000,00" in ligne and "réduit la mensualité" in ligne and "attendu au journal" in ligne
    apres = _credit(page, "Prêt auto")
    assert apres["calcul"]["mensualite_effective"] < auto["calcul"]["mensualite_effective"]   # même fin, mensualité plus basse
    assert apres["calcul"]["fin_estimee"] == auto["calcul"]["fin_estimee"]
    assert "après remboursement anticipé" in page.locator(f"{carte} .cr-chiffres").inner_text()
    capturer("credits-anticipe")
    page.click(f"{carte} [data-action=supprimer-anticipe]")
    page.wait_for_selector(f"{carte} .cr-anticipes", state="detached")
    assert _credit(page, "Prêt auto")["calcul"]["mensualite_effective"] == auto["calcul"]["mensualite_effective"]
    assert page.locator(".toast.erreur").count() == 0
    assert not erreurs


def test_reserves_barre_rembourse_utiliser_et_ajouter(ouvrir):
    page, erreurs, capturer = ouvrir("credits-organismes", ".cr-credit")
    # « Ajouter une réserve » passe devant sur la page des organismes
    assert "btn-accent" in page.get_attribute("#cr-ajouter-reserve", "class")
    assert "btn-accent" not in page.get_attribute("#cr-ajouter", "class")
    reserve = _credit(page, "Réserve d'argent")
    carte = f".cr-credit[data-id='{reserve['id']}']"
    textes = page.locator(f"{carte} > .cr-corps .cr-barre-texte").all_inner_texts()
    assert len(textes) == 2 and "du plafond utilisé" in textes[0] and "remboursé" in textes[1]

    # une réserve par achats en plusieurs fois : l'utilisation devient un achat
    page.click(f"{carte} [data-action=utiliser]")
    page.wait_for_selector("#cr-form-reserve")
    page.fill("#cr-form-reserve [name=montant]", "200")
    page.fill("#cr-form-reserve [name=duree_mois]", "4")
    assert "par mois pendant 4 mois" in page.inner_text("#cr-reserve-apercu")
    page.click("#cr-form-reserve button[type=submit]")
    page.wait_for_selector(f"{carte} .cr-utilisation h4:has-text('Utilisation du')")
    capturer("credits-reserve")
    neuf = next(u for u in _credit(page, "Réserve d'argent")["utilisations"] if u["nom"].startswith("Utilisation du"))
    assert (neuf["restant_du"], neuf["capital_emprunte"]) == (20000, 20000)
    page.click(f".cr-utilisation[data-id='{neuf['id']}'] [data-action=supprimer]")
    page.wait_for_selector(f".cr-utilisation[data-id='{neuf['id']}']", state="detached")

    # une réserve à mensualité propre : ajoutée, utilisée, puis l'utilisation annulée
    page.click("#cr-ajouter-reserve")
    page.wait_for_selector("#cr-form")
    assert page.inner_text("#cr-form h2") == "Ajouter une réserve"
    assert page.input_value("#cr-form [name=famille]") == "renouvelable"
    page.fill("#cr-form [name=nom]", "Réserve test")
    page.fill("#cr-form [name=plafond]", "1 000")
    page.fill("#cr-form [name=restant_du]", "300")
    page.fill("#cr-form [name=restant_au]", page.evaluate("new Date().toISOString().slice(0, 10)"))
    page.fill("#cr-form [name=mensualite]", "30")
    page.fill("#cr-form [name=jour]", "5")
    page.click("#cr-form button[type=submit]")
    attendre(lambda: any(c["nom"] == "Réserve test" for c in _api(page, "/api/credits")["credits"]))
    test = _credit(page, "Réserve test")
    carte = f".cr-credit[data-id='{test['id']}']"
    page.wait_for_selector(f"{carte} [data-action=utiliser]")
    page.click(f"{carte} [data-action=utiliser]")
    page.wait_for_selector("#cr-form-reserve")
    page.fill("#cr-form-reserve [name=montant]", "100")
    page.fill("#cr-form-reserve [name=mensualite]", "40")
    assert "échéances de 40,00" in page.inner_text("#cr-reserve-apercu")
    page.click("#cr-form-reserve button[type=submit]")
    page.wait_for_selector(f"{carte} .cr-tirages li")
    assert _credit(page, "Réserve test")["restant_du"] == 40000
    assert "% remboursé" in page.locator(f"{carte} > .cr-corps").inner_text()
    page.click(f"{carte} [data-action=annuler-tirage]")
    page.wait_for_selector(f"{carte} .cr-tirages", state="detached")
    assert _credit(page, "Réserve test")["restant_du"] == 30000
    page.click(f"{carte} [data-action=supprimer]")
    page.wait_for_selector(carte, state="detached")
    assert page.locator(".toast.erreur").count() == 0
    assert not erreurs


def test_endettement_fins_anneau_simulateur_et_frise_des_utilisations(ouvrir):
    """0.16.0 : le taux d'endettement et les fins de crédit sur la synthèse, l'anneau de chaque crédit, le
    simulateur de remboursement anticipé (rien d'enregistré) et la frise des utilisations d'une réserve."""
    page, erreurs, capturer = ouvrir("credits", "#cr-tableau")
    page.wait_for_selector("#cr-endettement")
    assert "Taux d'endettement" in page.inner_text("#cr-endettement")
    page.wait_for_selector("#cr-fins li")
    fins = _api(page, "/api/credits")["liberations"]
    assert page.locator("#cr-fins li").count() == len(fins) >= 2
    assert page.locator("#cr-fins li").first.get_attribute("data-mois") == fins[0]["mois"]

    page.goto(page.url.split("#")[0] + "#/credits-immobilier")
    immo = _credit(page, "Prêt immobilier")
    attendre(lambda: dessine(page, f"[data-anneau-graphique='{immo['id']}']"))
    assert "Capital remboursé" in page.inner_text(f"[data-anneau='{immo['id']}']")
    page.click(f".cr-credit[data-id='{immo['id']}'] [data-action='simuler']")
    page.fill("#cr-form-simuler [name=montant]", "10 000")
    page.wait_for_selector("#cr-simulation [data-effet='duree']")
    assert "Intérêts économisés" in page.inner_text("#cr-simulation")
    assert "plus tôt" in page.inner_text("#cr-simulation [data-effet='duree']")
    page.click("#cr-form-simuler button[type=submit]")
    page.wait_for_selector("#cr-form-anticipe")
    assert page.input_value("#cr-form-anticipe [name=montant]") == "10 000"
    page.click("#cr-form-anticipe [data-action='fermer']")
    assert _credit(page, "Prêt immobilier")["anticipes"] == []

    reserve = _credit(page, "Réserve d'argent")
    page.evaluate("""async (id) => { const r = await fetch(`/api/credits/${id}/reserve`, {method: 'POST',
        headers: {'X-Pecule': '1', 'Content-Type': 'application/json'},
        body: JSON.stringify({date: new Date().toISOString().slice(0, 10), montant: 50000, duree_mois: 10})});
        if (!r.ok) throw new Error(await r.text()); }""", reserve["id"])
    page.goto(page.url.split("#")[0] + "#/credits-organismes")
    page.wait_for_selector(f"[data-frise-util='{reserve['id']}'] li")
    assert "500,00" in page.inner_text(f"[data-frise-util='{reserve['id']}']")
    capturer("credits-016")
    assert not erreurs


def test_solder_une_reserve_payee_par_ses_achats(ouvrir):
    """Un anticipé noté sur la réserve baisse l'achat qu'elle paie ; il solde le crédit après un dernier prélèvement :
    la fiche, la frise et la page Charges le disent."""
    page, erreurs, capturer = ouvrir("credits-organismes", ".cr-utilisation")
    aller = lambda route: page.goto(page.url.split("#")[0] + "#/" + route)
    reserve = _credit(page, "Réserve d'argent")
    carte = f".cr-credit[data-id='{reserve['id']}']"
    tete = f"{carte} > .cr-tete"
    page.click(f"{tete} [data-action=anticiper]")
    page.fill("#cr-form-anticipe [name=montant]", "350")
    assert page.locator("#cr-form-anticipe .cr-dernier").is_hidden()
    page.click("#cr-form-anticipe button[type=submit]")
    page.wait_for_selector(f"{carte} .cr-solde-question")
    assert _credit(page, "Réserve d'argent")["calcul"]["restant_estime"] == 5000
    capturer("credits-solde-question")
    page.click(f"{carte} [data-effet=solde_apres]")
    page.wait_for_selector(f"{carte} .cr-solde-question", state="detached")
    chiffres = page.locator(f"{carte} .cr-chiffres").inner_text()
    assert "Dernier prélèvement" in chiffres and "05/01/2027, puis soldé" in chiffres
    aller("charges")
    ligne = page.locator(f"#rc-credits [data-credit='{reserve['id']}']")
    ligne.wait_for()
    assert "Plus qu'un prélèvement" in ligne.inner_text()
    capturer("charges-credits")

    # une seconde fois, soldé tout de suite : il reste sur la frise et sur la page Charges, sans compter
    aller("credits-organismes")
    page.click(f"{carte} [data-action=supprimer-anticipe]")
    page.wait_for_selector(f"{carte} [data-anticipe]", state="detached")
    page.click(f"{tete} [data-action=anticiper]")
    page.fill("#cr-form-anticipe [name=montant]", "405")
    page.check("#cr-form-anticipe [name=effet][value=solde]")
    page.uncheck("#cr-form-anticipe [name=dernier]")
    page.click("#cr-form-anticipe button[type=submit]")
    page.locator(f"{tete} [data-statut='soldé']").wait_for()
    aller("credits")
    attendre(lambda: dessine(page, "#cr-frise"))
    assert "Réserve d'argent" in page.evaluate(
        "() => echarts.getInstanceByDom(document.querySelector('#cr-frise')).getOption().yAxis[0].data")
    assert "Réserve d'argent" in page.inner_text("#cr-frise-note")
    capturer("credits-frise-solde")
    aller("charges")
    page.locator(f"#rc-credits [data-credit='{reserve['id']}'][data-etat='soldé']").wait_for()
    assert not erreurs
