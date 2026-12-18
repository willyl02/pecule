"""Lot 10 dans le navigateur, sur la démo : les projets d'épargne (page Épargne et copie au Tableau de bord) et le
« Et si… » de la Prévision."""
import re

from outils import attendre, dessine, series


def _api(page, url):
    return page.evaluate("async (u) => (await fetch(u)).json()", url)


# --- Épargne : les projets -------------------------------------------------------------------------------------------

def test_projets_de_la_demo(ouvrir):
    page, erreurs, capturer = ouvrir("epargne", "#pj-liste")
    d = _api(page, "/api/projets")
    noms = page.locator(".pj-projet h3").all_inner_texts()
    assert noms == [p["nom"] for p in d["projets"]] == ["Vacances d'été", "Coussin de sécurité", "Vélo"]
    velo = page.locator(".pj-projet", has_text="Vélo")
    assert "mis de côté à la main" in velo.inner_text()
    assert re.search(r"par mois pendant \d+ mois pour avril 2027", velo.inner_text())
    # la carte passe avant le patrimoine
    assert page.evaluate("document.querySelector('[data-carte=projets]').compareDocumentPosition("
                         "document.querySelector('[data-carte=patrimoine]')) & Node.DOCUMENT_POSITION_FOLLOWING") > 0
    capturer("projets")
    assert not erreurs


def test_ajouter_modifier_monter_supprimer_un_projet(ouvrir):
    page, erreurs, _ = ouvrir("epargne", "#pj-liste")
    page.click("#pj-ajouter")
    page.fill("#pj-form [name=nom]", "Travaux Exemple")
    page.fill("#pj-form [name=cible]", "3 000")
    page.fill("#pj-form [name=echeance]", "2030-01")
    assert page.is_visible("#pj-form [data-mis]")
    page.fill("#pj-form [name=mis]", "750")
    page.click("#pj-form button[type=submit]")
    attendre(lambda: "Travaux Exemple" in page.locator(".pj-projet h3").all_inner_texts())
    p = next(x for x in _api(page, "/api/projets")["projets"] if x["nom"] == "Travaux Exemple")
    assert (p["cible"], p["mis_de_cote"], p["echeance"], p["livret_id"]) == (300000, 75000, "2030-01", None)
    # rattaché au livret : le champ « déjà mis de côté » disparaît
    page.click(f".pj-projet[data-id='{p['id']}'] [data-action=modifier]")
    livret = _api(page, "/api/projets")["livrets"][0]["id"]
    page.select_option("#pj-form [name=livret]", str(livret))
    assert not page.is_visible("#pj-form [data-mis]")
    page.click("#pj-form button[type=submit]")
    attendre(lambda: next(x for x in _api(page, "/api/projets")["projets"] if x["id"] == p["id"])["livret_id"] == livret)
    page.click(f".pj-projet[data-id='{p['id']}'] [data-action=monter]")
    attendre(lambda: [x["id"] for x in _api(page, "/api/projets")["projets"]].index(p["id"]) == 2)
    page.click(f".pj-projet[data-id='{p['id']}'] [data-action=supprimer]")
    attendre(lambda: p["id"] not in [x["id"] for x in _api(page, "/api/projets")["projets"]])
    assert not erreurs


def test_saisie_refusee_reste_dans_la_fenetre(ouvrir):
    page, erreurs, _ = ouvrir("epargne", "#pj-liste")
    page.click("#pj-ajouter")
    page.fill("#pj-form [name=nom]", "Vélo")                  # existe déjà dans la démo
    page.fill("#pj-form [name=cible]", "100")
    page.click("#pj-form button[type=submit]")
    attendre(lambda: "existe déjà" in page.inner_text("#pj-form .ma-erreur"))
    assert page.is_visible("#pj-dialogue")
    assert not [e for e in erreurs if "400" not in e]


# --- Prévision : « Et si… » ------------------------------------------------------------------------------------------

def test_et_si_dans_la_prevision(ouvrir):
    page, erreurs, capturer = ouvrir("prevision", "#es-form")
    assert page.inner_text("#es-liste") == "Aucune hypothèse pour cette année."
    assert not page.is_visible("#es-comparaison")
    avant = _api(page, "/api/prevision?annee=2026")["synthese"]["fin_annee"]
    page.fill("#es-form [name=libelle]", "Nouvelle voiture")
    page.fill("#es-form [name=montant]", "2 500")
    page.select_option("#es-form [name=du]", "12")
    page.click("#es-form [data-es-valider]")
    page.wait_for_selector("#es-comparaison")
    d = _api(page, "/api/prevision?annee=2026")
    [h] = d["et_si"]["hypotheses"]
    assert (h["libelle"], h["montant"], h["du"], h["au"], h["actif"]) == ("Nouvelle voiture", -250000, 12, 12, True)
    assert d["et_si"]["prevision"]["synthese"]["fin_annee"] == avant - 250000
    assert d["synthese"]["fin_annee"] == avant                  # la prévision elle-même ne bouge pas
    attendre(lambda: dessine(page, "#pv-g"))
    assert "Et si : solde cumulé" in [s["nom"] for s in series(page, "#pv-g")]
    capturer("et-si")
    # décocher : la comparaison disparaît, l'hypothèse reste
    page.uncheck(f"[data-es-actif='{h['id']}']")
    page.wait_for_selector("#es-comparaison", state="detached")
    assert _api(page, "/api/prevision?annee=2026")["et_si"]["hypotheses"][0]["actif"] is False
    # modifier : le formulaire se remplit
    page.click(f"[data-es-modifier='{h['id']}']")
    assert page.input_value("#es-form [name=libelle]") == "Nouvelle voiture"
    page.select_option("#es-form [name=sens]", "1")
    page.click("#es-form [data-es-valider]")
    attendre(lambda: _api(page, "/api/prevision?annee=2026")["et_si"]["hypotheses"][0]["montant"] == 250000)
    page.click(f"[data-es-supprimer='{h['id']}']")
    attendre(lambda: _api(page, "/api/prevision?annee=2026")["et_si"]["hypotheses"] == [])
    assert not erreurs


def test_et_si_montant_illisible(ouvrir):
    page, erreurs, _ = ouvrir("prevision", "#es-form")
    page.fill("#es-form [name=libelle]", "Prime")
    page.fill("#es-form [name=montant]", "beaucoup")
    page.click("#es-form [data-es-valider]")
    attendre(lambda: "Montant illisible" in page.inner_text("#es-form .ma-erreur"))
    assert _api(page, "/api/prevision?annee=2026")["et_si"]["hypotheses"] == []
    assert not erreurs
