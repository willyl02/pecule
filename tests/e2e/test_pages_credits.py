"""Les Crédits (0.11.0) dans le navigateur, sur la démo : sous-sections par type, un graphique par crédit, la carte
de synthèse, le raccord au journal, la saisie et l'import d'un fichier."""
import json

from outils import attendre, dessine


def _api(page, url):
    return page.evaluate("async (u) => (await fetch(u)).json()", url)


def test_credits_de_la_demo(ouvrir):
    page, erreurs, capturer = ouvrir("credits", ".cr-credit")
    d = _api(page, "/api/credits")
    assert page.locator(".cr-famille h2").all_inner_texts() == [
        "Crédits immobiliers", "Prêts personnels", "Crédits renouvelables", "Cartes de crédit"]
    assert page.locator(".cr-credit h3").all_inner_texts() == ["Prêt immobilier", "Prêt auto", "Réserve d'argent",
                                                               "Carte magasin"]
    # un graphique de projection par crédit qui a des échéances à venir
    immo = next(c for f in d["familles"] for c in f["credits"] if c["nom"] == "Prêt immobilier")
    attendre(lambda: dessine(page, f"[data-graphique='{immo['id']}']"))
    assert page.locator(f".cr-credit[data-id='{immo['id']}'] .cr-paiements li").count() > 0   # échéances du journal
    assert "Voir au journal" in page.locator(f".cr-credit[data-id='{immo['id']}'] .cr-journal").inner_text()
    # l'achat en plusieurs fois sous son crédit renouvelable
    assert page.locator(".cr-utilisation h4").all_inner_texts() == ["Lave-linge en 10 fois"]
    # la carte de synthèse en tête : tuiles et projection d'ensemble
    attendre(lambda: dessine(page, "#cr-ensemble"))
    assert page.locator("#cr-tuiles .tb-tuile").count() == 5
    capturer("credits")
    assert not erreurs


def test_ajouter_raccorder_supprimer_un_credit(ouvrir):
    page, erreurs, _ = ouvrir("credits", ".cr-credit")
    page.click("#cr-ajouter")
    page.fill("#cr-form [name=nom]", "Prêt travaux Exemple")
    page.select_option("#cr-form [name=famille]", "consommation")
    assert not page.is_visible("#cr-form [data-parent]")
    page.fill("#cr-form [name=restant_du]", "5 000")
    page.fill("#cr-form [name=mensualite]", "250")
    page.fill("#cr-form [name=taux]", "3,5")
    page.fill("#cr-form [name=jour]", "12")
    page.fill("#cr-form [name=details]", "Type de contrat : Prêt travaux\nGarantie : Aucune")
    page.click("#cr-form button[type=submit]")
    attendre(lambda: "Prêt travaux Exemple" in page.locator(".cr-credit h3").all_inner_texts())
    c = next(x for f in _api(page, "/api/credits")["familles"] for x in f["credits"] if x["nom"] == "Prêt travaux Exemple")
    assert (c["restant_du"], c["mensualite"], c["taux"], c["jour"]) == (500000, 25000, 0.035, 12)
    assert c["details"] == [["Type de contrat", "Prêt travaux"], ["Garantie", "Aucune"]]
    carte = page.locator(f".cr-credit[data-id='{c['id']}']")
    assert "Type de contrat" in carte.locator(".cr-contrat").text_content()
    attendre(lambda: dessine(page, f"[data-graphique='{c['id']}']"))
    # un taux illisible reste dans la fenêtre
    carte.locator("[data-action=modifier]").click()
    page.fill("#cr-form [name=taux]", "beaucoup")
    page.click("#cr-form button[type=submit]")
    attendre(lambda: "Taux nominal illisible" in page.inner_text("#cr-form .ma-erreur"))
    page.click("#cr-form [data-action=fermer]")
    carte.locator("[data-action=supprimer]").click()
    attendre(lambda: page.locator(f".cr-credit[data-id='{c['id']}']").count() == 0)
    assert not erreurs


def test_importer_un_fichier(ouvrir, tmp_path):
    page, erreurs, _ = ouvrir("credits", ".cr-credit")
    fichier = tmp_path / "credits.json"
    fichier.write_text(json.dumps({"credits": [
        {"nom": "Prêt importé Exemple", "famille": "immobilier", "reference": "IMP-1", "restant_du": 1000000,
         "restant_au": "2026-12-01", "mensualite": 50000, "taux": 0.01, "jour": 5},
        {"nom": "Réserve importée", "famille": "renouvelable", "plafond": 200000, "restant_du": 30000,
         "utilisations": [{"nom": "Achat Exemple en 6 fois", "restant_du": 30000, "mensualite": 5000}]},
    ]}), encoding="utf-8")
    page.set_input_files("#cr-fichier", str(fichier))
    attendre(lambda: "Prêt importé Exemple" in page.locator(".cr-credit h3").all_inner_texts())
    assert "Achat Exemple en 6 fois" in page.locator(".cr-utilisation h4").all_inner_texts()
    # réimporter met à jour sans doublon
    page.set_input_files("#cr-fichier", str(fichier))
    page.wait_for_timeout(500)
    assert page.locator(".cr-credit h3").all_inner_texts().count("Prêt importé Exemple") == 1
    assert not erreurs

