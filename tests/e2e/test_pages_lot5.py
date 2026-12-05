"""Les pages du lot 5 (Eau, Électricité, Fiscalité) dans un vrai navigateur, sur la base de démonstration : tout
s'affiche, les graphiques sont dessinés, aucune erreur JavaScript, rien ne déborde sur un téléphone (375 px), et les
saisies passent. Les captures (clair et sombre, PC et téléphone) vont dans PECULE_CAPTURES s'il est posé."""
import re

import pytest

from outils import attendre, dessine, series

from pecule.web import navigation


@pytest.fixture(autouse=True)
def lot5_montre(monkeypatch):
    """Les pages du lot 5 sont montrées dans ces tests, avant que le lot soit publié."""
    monkeypatch.setattr(navigation, "LOT_LIVRE", 5)


def _vue(page, compteur):
    return page.evaluate(f"async () => (await fetch('/api/maison/{compteur}')).json()")


def _supprimer(page, compteur, facture):
    page.evaluate("""async ([c, i]) => { const r = await fetch(`/api/maison/${c}/factures/${i}`,
        {method: 'DELETE', headers: {'X-Pecule': '1'}}); if (!r.ok) throw new Error(r.status); }""", [compteur, facture])


def test_eau_s_affiche(ouvrir):
    page, erreurs, capturer = ouvrir("eau", "#ma-factures tbody tr")
    vue = _vue(page, "eau")
    tuiles = page.inner_text("#ma-tuiles")
    for titre in ("Volume sur 12 mois", "Coût sur 12 mois", "Prix moyen", "Coût par mois", "Mensualité en cours",
                  "Payé en 2026", "Dernier relevé"):
        assert titre in tuiles
    assert re.search(r"1\s?469", tuiles) and "30/11/2026" in tuiles and "€ / m³" in tuiles
    # Les factures reçues, puis les projetées (en retrait)
    lignes = page.locator("#ma-factures tbody tr")
    assert lignes.count() == len(vue["factures"])
    statuts = [f["statut"] for f in vue["factures"]]
    assert statuts[:6] == ["réel"] * 6 and set(statuts[6:]) == {"projection"}
    assert page.locator("#ma-factures tbody tr.ma-projetee").count() == statuts.count("projection")
    assert page.locator("#ma-factures tbody tr:not(.ma-projetee) [data-action='modifier']").count() == 6
    # Par année, et les deux graphiques
    assert page.locator("#ma-annees tbody tr").count() == len(vue["par_annee"]["lignes"])
    assert "Total réel" in page.inner_text("#ma-annees tfoot")
    attendre(lambda: dessine(page, "#ma-g-composition"))
    assert [s["nom"] for s in series(page, "#ma-g-composition")] == [b["libelle"] for b in vue["compteur"]["blocs"]]
    attendre(lambda: dessine(page, "#ma-g-rythme"))
    assert [s["nom"] for s in series(page, "#ma-g-rythme")] == ["Factures reçues", "Factures projetées"]
    legendes = [page.inner_text(f"section:has(#{g}) .lg-legende") for g in ("ma-g-composition", "ma-g-rythme")]
    assert all(b["libelle"] in legendes[0] for b in vue["compteur"]["blocs"])
    assert "Factures reçues" in legendes[1] and "Factures projetées" in legendes[1]
    assert page.locator("#ma-hypotheses [name='derive_prix']").input_value() == "3"
    capturer("eau")
    assert erreurs == []


def test_saisir_une_facture_d_eau(ouvrir):
    page, erreurs, _ = ouvrir("eau", "#ma-factures tbody tr")
    prochaine = _vue(page, "eau")["prochaine"]
    page.click("#ma-saisir")
    page.wait_for_selector("#ma-dialogue[open]")
    assert page.input_value("#ma-form [name='fin']") == prochaine["fin"]
    assert page.input_value("#ma-form [name='date_facture']") == prochaine["date_facture"]
    page.fill("#ma-form [name='index_fin']", "1512")
    page.fill("#ma-form [name='eau']", "70,40")
    page.fill("#ma-form [name='assainissement']", "83,60")
    page.click("#ma-form button[type='submit']")
    page.wait_for_selector(".toast")
    attendre(lambda: page.locator(f"#ma-factures tr[data-fin='{prochaine['fin']}'] .ma-statut").inner_text() == "réel")
    assert not page.locator("#ma-dialogue[open]").count()
    ligne = page.inner_text(f"#ma-factures tr[data-fin='{prochaine['fin']}']")
    assert re.search(r"154,00\s€", ligne) and "43" in ligne   # 1 512 − 1 469 m³
    assert erreurs == []


def test_facture_refusee_affiche_le_message(ouvrir):
    page, erreurs, _ = ouvrir("eau", "#ma-factures tbody tr")
    page.click("#ma-saisir")
    page.wait_for_selector("#ma-dialogue[open]")
    page.fill("#ma-form [name='index_fin']", "1512")
    page.click("#ma-form button[type='submit']")
    attendre(lambda: "Saisis au moins un montant de la facture." in page.inner_text("#ma-form .ma-erreur"))
    assert page.locator("#ma-dialogue[open]").count() == 1
    assert [e for e in erreurs if "400" not in e] == []


def test_modifier_les_derives(ouvrir):
    page, erreurs, _ = ouvrir("eau", "#ma-factures tbody tr")
    premiere = page.locator("#ma-factures tbody tr.ma-projetee .ma-total").first
    avant = premiere.inner_text()
    page.fill("#ma-hypotheses [name='derive_prix']", "10")
    page.click("#ma-hypotheses button[type='submit']")
    page.wait_for_selector(".toast")
    attendre(lambda: page.locator("#ma-factures tbody tr.ma-projetee .ma-total").first.inner_text() != avant)
    assert page.locator("#ma-hypotheses [name='derive_prix']").input_value() == "10"
    assert _vue(page, "eau")["hypotheses"]["derive_prix"] == pytest.approx(0.10)
    assert erreurs == []


def test_moins_de_deux_factures_recues(ouvrir):
    """Une seule facture reçue (l'électricité en projette déjà) : une phrase à la place des graphiques ; aucune :
    « Saisis ta première facture »."""
    page, erreurs, _ = ouvrir("electricite", "#ma-factures tbody tr")
    ids = [f["id"] for f in _vue(page, "electricite")["factures"] if f["statut"] == "réel"]
    for i in reversed(ids[1:]):
        _supprimer(page, "electricite", i)
    page.reload()
    page.wait_for_selector("#ma-factures tbody tr")
    assert "Les graphiques viendront avec la deuxième facture." in page.inner_text(".ma-graphiques")
    assert page.locator("#ma-g-composition, #ma-g-rythme, .ma-graphiques .lg-legende").count() == 0
    _supprimer(page, "electricite", ids[0])
    page.reload()
    page.wait_for_selector("#ma-tuiles")
    assert "Saisis ta première facture" in page.inner_text("#ma-tuiles")
    page.click("#ma-tuiles [data-action='saisir']")
    page.wait_for_selector("#ma-dialogue[open]")
    assert page.locator("#ma-form [name='debut'], #ma-form [name='index_depart']").count() == 2
    assert erreurs == []


def test_electricite_deux_cadrans(ouvrir):
    page, erreurs, capturer = ouvrir("electricite", "#ma-factures tbody tr")
    vue = _vue(page, "electricite")
    entetes = page.inner_text("#ma-factures thead")
    assert "Cadran 2" in entetes and "Réglées" in entetes and "Solde" in entetes
    assert "Volume de la dernière facture" in page.inner_text("#ma-tuiles") and "€ / kWh" in page.inner_text("#ma-tuiles")
    recues = [f for f in vue["factures"] if f["statut"] == "réel"]
    lignes = page.locator("#ma-factures tbody tr:not(.ma-projetee)")
    for f, ligne in zip(recues, lignes.all()):
        texte = ligne.inner_text()
        assert ("à payer" in texte) == (f["solde"] > 0) and ("remboursé" in texte) == (f["solde"] < 0)
        if f["index_fin_2"] is not None:   # l'index du second cadran, en chiffres groupés (« 1 300 »)
            assert re.search(f"{f['index_fin_2']:,}".replace(",", r"\s?"), ligne.locator(".ma-cadran2").inner_text())
    assert page.locator("#ma-hypotheses [name='mensualite']").input_value() == "96,00"
    capturer("electricite")
    assert erreurs == []



def test_supprimer_apres_un_redessin_demande_une_fois(ouvrir):
    """Un redessin (ici : enregistrer les hypothèses) ne doit pas empiler les écouteurs de la page."""
    page, erreurs, _ = ouvrir("eau", "#ma-factures tbody tr")
    messages = []
    page.on("dialog", lambda d: messages.append(d.message))
    page.click("#ma-hypotheses button[type='submit']")
    page.wait_for_selector(".toast")
    page.wait_for_function("document.querySelector('.toast') === null", timeout=10000)
    page.locator("#ma-factures tbody tr:not(.ma-projetee) [data-action='supprimer']").last.click()
    attendre(lambda: page.locator("#ma-factures tbody tr:not(.ma-projetee)").count() == 5)
    page.wait_for_timeout(300)
    assert len(messages) == 1
    assert erreurs == []


def test_la_page_eau_quittee_n_agit_plus(ouvrir):
    """Après Eau, un bouton « Supprimer » d'une autre page ne déclenche plus rien côté factures."""
    page, erreurs, _ = ouvrir("eau", "#ma-factures tbody tr")
    avant = len(_vue(page, "eau")["factures"])
    messages = []
    page.on("dialog", lambda d: messages.append(d.message))
    page.evaluate("location.hash = '#/epargne'")
    page.wait_for_selector("[data-action='supprimer'][title='Supprimer le livret']")
    page.locator("[data-action='supprimer'][title='Supprimer le livret']").first.click()
    page.wait_for_timeout(500)
    assert not [m for m in messages if "facture" in m]
    assert len(_vue(page, "eau")["factures"]) == avant
    assert [e for e in erreurs if "facture" in e] == []

