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


# ================================================================== Fiscalité : taxe foncière et fiscalité locale
def _api(page, url):
    return page.evaluate("async (u) => (await fetch(u)).json()", url)


def test_taxe_fonciere_s_affiche(ouvrir):
    page, erreurs, capturer = ouvrir("fiscalite", "#tf-annees tbody tr")
    vue = _api(page, "/api/fiscalite/taxe-fonciere")
    assert page.inner_text(".fi-onglets [aria-current='page']").strip() == "Taxe foncière"
    lignes = page.locator("#tf-annees tbody tr")
    assert lignes.count() == len(vue["annees"])
    statuts = [a["statut"] for a in vue["annees"]]
    assert statuts[:4] == ["réel"] * 4 and "projection" in statuts
    assert page.locator("#tf-annees tbody tr.fi-projetee").count() == statuts.count("projection")
    assert page.locator("#tf-annees tbody tr:not(.fi-projetee) [data-action='modifier']").count() == 4
    entetes = page.inner_text("#tf-annees thead")
    for c in vue["collectivites"]:
        assert (c["libelle"] in entetes) == c["utilisee"]
    capturer("fiscalite-taxe-fonciere")
    # Sans les deux années où la TEOM existait, sa colonne disparaît
    for annee in (2022, 2023):
        page.evaluate("async (a) => { const r = await fetch(`/api/fiscalite/taxe-fonciere/${a}`, {method: 'DELETE',"
                      " headers: {'X-Pecule': '1'}}); if (!r.ok) throw new Error(r.status); }", annee)
    page.reload()
    page.wait_for_selector("#tf-annees tbody tr")
    assert "Ordures ménagères" not in page.inner_text("#tf-annees thead")
    assert "Commune" in page.inner_text("#tf-annees thead")
    # Un onglet inconnu montre la taxe foncière
    page.goto(page.url.split("#")[0] + "#/fiscalite?onglet=inconnu")
    page.wait_for_selector("#tf-annees tbody tr")
    assert erreurs == []


def test_saisir_un_avis_de_taxe_fonciere(ouvrir):
    page, erreurs, _ = ouvrir("fiscalite", "#tf-annees tbody tr")
    premiere = next(a for a in _api(page, "/api/fiscalite/taxe-fonciere")["annees"] if a["statut"] != "réel")
    page.click("#tf-saisir")
    page.wait_for_selector("#fi-dialogue[open]")
    assert page.input_value("#tf-form [name='annee']") == str(premiere["annee"])
    assert page.input_value("#tf-form [name='commune']") == f"{premiere['taux']['commune'] * 100:g}".replace(".", ",")
    page.fill("#tf-form [name='avis']", "1 400,00")
    page.click("#tf-form button[type='submit']")
    page.wait_for_selector(".toast")
    ligne = f"#tf-annees tr[data-annee='{premiere['annee']}']"
    attendre(lambda: page.locator(f"{ligne} .fi-statut").inner_text() == "réel")
    assert not page.locator("#fi-dialogue[open]").count()
    assert re.search(r"1\s?400,00\s€", page.inner_text(ligne))
    assert erreurs == []


def test_fiscalite_locale_s_affiche(ouvrir):
    page, erreurs, capturer = ouvrir("fiscalite?onglet=locale", "#fl-logement tbody tr")
    vue = _api(page, "/api/fiscalite/locale")
    assert page.inner_text(".fi-onglets [aria-current='page']").strip() == "Fiscalité locale"
    for section in ("#fl-logement", "#fl-factures", "#fl-levees", "#fl-simulation", "#fl-teom"):
        assert page.locator(section).count() == 1
    assert page.locator("#fl-logement tbody tr").count() == len(vue["annees"])
    assert "Depuis" in page.inner_text("#fl-logement tfoot")
    assert page.locator("#fl-factures tbody tr").count() == len(vue["factures"])
    assert page.locator("#fl-levees tbody tr").count() == len(vue["levees"])
    assert page.input_value("#fl-simulation [name='dechets_objectif_levees']") == "10"
    assert page.input_value("#fl-teom [name='teom_taux_avant']") == "10,5"
    assert re.search(r"\d", page.inner_text("#fl-economie"))
    capturer("fiscalite-locale")
    assert erreurs == []


def test_simulation_recalculee(ouvrir):
    page, erreurs, _ = ouvrir("fiscalite?onglet=locale", "#fl-logement tbody tr")
    avant = page.inner_text("#fl-economie")
    page.fill("#fl-simulation [name='dechets_objectif_levees']", "8")
    page.click("#fl-simulation button[type='submit']")
    page.wait_for_selector(".toast")
    attendre(lambda: page.inner_text("#fl-economie") != avant)
    assert _api(page, "/api/fiscalite/locale")["simulation"]["objectif"] == 8
    commentaires = {h["cle"]: h["commentaire"] for h in _api(page, "/api/hypotheses")}
    assert commentaires["dechets_objectif_levees"]   # le commentaire de l'hypothèse est gardé
    assert erreurs == []


def test_saisir_une_annee_de_dechets(ouvrir):
    page, erreurs, _ = ouvrir("fiscalite?onglet=locale", "#fl-logement tbody tr")
    page.click("#fl-saisir")
    page.wait_for_selector("#fi-dialogue[open]")
    assert page.input_value("#fl-form [name='annee']") == "2027"
    page.fill("#fl-form [name='tarif']", "200,00")
    page.fill("#fl-form [name='abonnement']", "200,00")
    page.fill("#fl-form [name='levees']", "8")
    page.click("#fl-form button[type='submit']")
    page.wait_for_selector(".toast")
    attendre(lambda: page.locator("#fl-factures tr[data-annee='2027']").count() == 1)
    assert page.locator("#fl-levees tr[data-annee='2027']").count() == 1
    assert not page.locator("#fi-dialogue[open]").count()
    assert erreurs == []


# ================================================================== Fiscalité : impôt sur le revenu
def test_impot_s_affiche(ouvrir):
    page, erreurs, capturer = ouvrir("fiscalite?onglet=impot", "#ir-historique tbody tr")
    vue = _api(page, "/api/fiscalite/impot")
    assert page.inner_text(".fi-onglets [aria-current='page']").strip() == "Impôt sur le revenu"
    assert page.locator("#ir-historique tbody tr").count() == len(vue["annees"])
    assert "Évolution" in page.inner_text("#ir-historique tfoot")
    for tableau in ("#ir-rfr", "#ir-bareme", "#ir-source"):
        controles = page.locator(f"{tableau} tbody .ir-controle")
        assert controles.count() == len(vue["annees"])
        assert all(t.strip() == "OK" for t in controles.all_inner_texts())
    assert "Tous les contrôles sont OK" in page.inner_text("#ir-bandeau")
    assert page.locator("#ir-bareme tfoot, #ir-garde tfoot, #ir-heures tfoot").count() == 3
    synthese = page.inner_text("#ir-synthese")
    assert "Impôt net cumulé" in synthese and "Solde moyen" in synthese
    capturer("fiscalite-impot")
    assert erreurs == []


def test_saisir_un_avis_d_impot(ouvrir):
    page, erreurs, _ = ouvrir("fiscalite?onglet=impot", "#ir-historique tbody tr")
    page.click("#ir-saisir")
    page.wait_for_selector("#fi-dialogue[open]")
    assert page.input_value("#ir-form [name='annee']") == "2026"
    for nom, valeur in (("salaires_1", "36 000"), ("revenu_imposable", "32 400"), ("revenu_fiscal", "32 400"),
                        ("impot_net", "1 500"), ("bareme", "1 500"), ("retenue_source", "1 400"), ("solde", "100")):
        page.fill(f"#ir-form [name='{nom}']", valeur)
    page.click("#ir-form button[type='submit']")
    page.wait_for_selector(".toast")
    attendre(lambda: page.locator("#ir-historique tr[data-annee='2026']").count() == 1)
    assert page.locator("#ir-historique tr[data-annee='2026'] .ir-statut").inner_text() == "à payer"
    assert "Tous les contrôles sont OK" in page.inner_text("#ir-bandeau")
    assert _api(page, "/api/fiscalite/impot")["annees"][-1]["avis_en"] == 2027
    assert erreurs == []


def test_avis_en_ecart_signale(ouvrir):
    page, erreurs, _ = ouvrir("fiscalite?onglet=impot", "#ir-historique tbody tr")
    page.click("#ir-historique tr[data-annee='2025'] [data-action='modifier']")
    page.wait_for_selector("#fi-dialogue[open]")
    credit = page.input_value("#ir-form [name='credit_garde']")
    assert credit.startswith("-")
    page.fill("#ir-form [name='credit_garde']", credit[1:])   # le crédit saisi en positif : le barème ne tombe plus juste
    page.click("#ir-form button[type='submit']")
    page.wait_for_selector(".toast")
    attendre(lambda: "1 contrôle en écart" in page.inner_text("#ir-bandeau"))
    assert "écart" in page.inner_text("#ir-bareme tr[data-annee='2025'] .ir-controle")
    page.click("#ir-bandeau [data-action='voir-ecart']")
    assert erreurs == []
