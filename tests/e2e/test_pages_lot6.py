"""Lot 6 « Voir clair » dans le navigateur, sur la démo : reste à vivre, 50/30/20 mois par mois, calendrier,
patrimoine, bilan du mois."""
import re

from outils import attendre, dessine, series


def _api(page, url):
    return page.evaluate("async (u) => (await fetch(u)).json()", url)


def _euros(centimes):
    """Le montant tel que l'interface l'écrit (« 1 234,56 »), en expression régulière (espaces insécables)."""
    entier, cents = divmod(abs(centimes), 100)
    groupes = f"{entier:,}".replace(",", r"\s")
    return rf"{'-' if centimes < 0 else ''}{groupes},{cents:02d}"


# --- Tableau de bord : le reste à vivre ------------------------------------------------------------------------------

def test_reste_a_vivre_s_affiche(ouvrir):
    page, erreurs, capturer = ouvrir("tableau-de-bord", "#tb-reste")
    r = _api(page, "/api/tableau-de-bord?annee=2026")["projection"]["reste_a_vivre"]
    texte = page.inner_text("#tb-reste")
    assert "Reste à vivre ce mois-ci" in texte
    assert re.search(_euros(r["montant"]), texte)
    jour, mois = int(r["jusqu_au"][8:10]), r["jusqu_au"][5:7]
    assert f"d'ici le {jour} " in texte or "entièrement relevé" in texte or "sous ce que tu veux garder" in texte
    # le bandeau vient avant les tuiles de l'année
    assert page.evaluate("document.querySelector('#tb-reste').compareDocumentPosition("
                         "document.querySelector('.tb-tuiles')) & Node.DOCUMENT_POSITION_FOLLOWING") > 0
    capturer("reste-a-vivre")
    assert not erreurs


def test_modifier_le_solde_a_garder(ouvrir):
    page, erreurs, _ = ouvrir("tableau-de-bord", "#tb-reste")
    avant = _api(page, "/api/tableau-de-bord?annee=2026")["projection"]["reste_a_vivre"]["montant"]
    page.click("#tb-reste [data-action=plancher]")
    page.fill("#tb-plancher [name=valeur]", "200")
    page.click("#tb-plancher button[type=submit]")
    attendre(lambda: _api(page, "/api/tableau-de-bord?annee=2026")["projection"]["reste_a_vivre"]["montant"]
             == avant - 20000)
    attendre(lambda: re.search(_euros(avant - 20000), page.inner_text("#tb-reste")) is not None)
    [h] = [x for x in _api(page, "/api/hypotheses") if x["cle"] == "solde_plancher"]
    assert (h["libelle"], h["valeur"]) == ("Solde à garder en fin de mois (€)", 200)
    assert re.search(_euros(20000), page.inner_text("#tb-reste"))
    assert not erreurs


# --- Tendances : 50/30/20 mois par mois -------------------------------------------------------------------------------

def test_5030_mois_par_mois(ouvrir):
    page, erreurs, capturer = ouvrir("tendances", "#td-g-5030-mois")
    attendre(lambda: dessine(page, "#td-g-5030-mois"))
    noms = [s["nom"] for s in series(page, "#td-g-5030-mois") if s["type"] == "bar"]
    assert noms == ["Besoin", "Envie", "Épargne", "Non classé"]
    mois = page.evaluate("echarts.getInstanceByDom(document.querySelector('#td-g-5030-mois')).getOption().xAxis[0].data")
    assert len(mois) == 12
    legende = page.inner_text("#td-5030-mois-legende")
    assert all(n in legende for n in ("Besoin", "Envie", "Épargne", "Non classé"))
    capturer("tendances-5030-mois")
    assert not erreurs
