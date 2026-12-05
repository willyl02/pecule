"""La taxe foncière et la fiscalité locale du logement : avis, projections, coût annuel, déchets, simulation des
levées, comparaison avec la TEOM (docs/reference/fiscalite.md § 1 et § 2). Données inventées."""
from datetime import date

import pytest

from pecule import fiscalite, referentiels

AUJOURD_HUI = date(2026, 6, 10)
HYP = {"frais_gestion_tf_gemapi": 0.03, "frais_gestion_teom": 0.08, "frais_gestion_tse": 0.09,
       "revalorisation_bases": 0.02, "dechets_forfait_levees": 24, "dechets_prix_levee": 5,
       "dechets_objectif_levees": 20, "dechets_tarif": 160, "teom_taux_avant": 0.10}


def _hyp(conn, **valeurs):
    for cle, valeur in valeurs.items():
        referentiels.enregistrer_hypothese(conn, None, cle=cle, libelle=cle, valeur=valeur, commentaire="")


@pytest.fixture
def base(conn):
    _hyp(conn, **HYP)
    return conn


def _tf(conn, annee, base, avis=None, **taux):
    fiscalite.enregistrer_taxe_fonciere(conn, None, annee=annee, base=base, avis=avis,
                                        taux={"commune": 0.20, "interco": 0.05, **taux})


def _logement(conn):
    """Taxe foncière 2022-2026 (TEOM en 2022 et 2023), redevance déchets à partir de 2024."""
    for annee, b in zip(range(2022, 2027), (200000, 204000, 208000, 212000, 216000), strict=True):
        _tf(conn, annee, b, avis=1, teom=0.10 if annee < 2024 else None)
    fiscalite.enregistrer_dechets(conn, None, annee=2024, tarif=15000, abonnement=14000, regularisation=None,
                                  levees=30)
    fiscalite.enregistrer_dechets(conn, None, annee=2025, tarif=15000, abonnement=15000, regularisation=500,
                                  levees=26)
    fiscalite.enregistrer_dechets(conn, None, annee=2026, tarif=15500, abonnement=15500, regularisation=-300,
                                  levees=22)


def _annees(r):
    return {a["annee"]: a for a in r["annees"]}


# ------------------------------------------------------------------ taxe foncière
def test_exemple_taxe_fonciere(base):
    _tf(base, 2024, 200000, avis=51500)
    [a] = fiscalite.taxe_fonciere(base, AUJOURD_HUI, jusqu_a=2024)["annees"]
    assert a["cotisations"] == {"commune": 40000, "interco": 10000, "teom": None, "tse": None, "gemapi": None}
    assert (a["total_cotisations"], a["frais"], a["total"], a["ecart"], a["statut"], a["saisie"]) == (
        50000, 1500, 51500, 0, "réel", True)


def test_ecart_avec_l_avis(base):
    _tf(base, 2024, 200000, avis=51400)
    assert fiscalite.taxe_fonciere(base, AUJOURD_HUI, jusqu_a=2024)["annees"][0]["ecart"] == 100
    _tf(base, 2024, 200000)   # remplacée : sans avis
    a = fiscalite.taxe_fonciere(base, AUJOURD_HUI, jusqu_a=2024)["annees"][0]
    assert (a["ecart"], a["statut"], a["saisie"]) == (None, "projection", True)


def test_frais_arrondis_a_l_euro(base):
    _tf(base, 2024, 208000, teom=0.10, tse=0.003)
    a = fiscalite.taxe_fonciere(base, AUJOURD_HUI, jusqu_a=2024)["annees"][0]
    assert a["cotisations"]["teom"] == 20800 and a["cotisations"]["tse"] == 600   # 624 € → 6,24 → 6 €
    assert a["frais"] == 3300   # 0,03 × 520 + 0,08 × 208 + 0,09 × 6 = 15,6 + 16,64 + 0,54 = 32,78 → 33 €


def test_annee_manquante_projetee(base):
    _tf(base, 2024, 200000, avis=51500, teom=0.10)
    _tf(base, 2026, 210000, avis=1)
    a = _annees(fiscalite.taxe_fonciere(base, AUJOURD_HUI, jusqu_a=2026))
    assert list(a) == [2024, 2025, 2026]
    assert (a[2025]["base"], a[2025]["statut"], a[2025]["saisie"]) == (204000, "projection", False)
    assert a[2025]["taux"]["teom"] == 0.10 and a[2025]["cotisations"]["commune"] == 40800
    assert a[2025]["evolution_base"] == pytest.approx(0.02)
    assert a[2026]["base"] == 210000 and a[2026]["taux"]["teom"] is None


def test_projection_jusqu_a(base):
    _tf(base, 2024, 200000, avis=51500)
    assert [a["annee"] for a in fiscalite.taxe_fonciere(base, AUJOURD_HUI)["annees"]][-1] == 2036
    a = _annees(fiscalite.taxe_fonciere(base, AUJOURD_HUI, jusqu_a=2026))
    assert a[2026]["base"] == 208100   # 204 000 × 1,02 = 208 080 → 2 080,80 € → 2 081 €
    assert fiscalite.taxe_fonciere(base, AUJOURD_HUI)["annees"][0]["evolution_total"] is None


def test_taux_vide_taxe_absente(base):
    _tf(base, 2024, 200000, avis=51500)
    r = fiscalite.taxe_fonciere(base, AUJOURD_HUI, jusqu_a=2024)
    assert r["annees"][0]["cotisations"]["teom"] is None and r["annees"][0]["frais"] == 1500
    utilisees = {c["cle"]: c["utilisee"] for c in r["collectivites"]}
    assert utilisees == {"commune": True, "interco": True, "teom": False, "tse": False, "gemapi": False}
    assert r["collectivites"][2]["libelle"] == "Ordures ménagères (TEOM)"


def test_base_vide_a_completer(base):
    _tf(base, 2024, None, avis=51500)
    a = _annees(fiscalite.taxe_fonciere(base, AUJOURD_HUI, jusqu_a=2025))
    assert (a[2024]["statut"], a[2024]["total"], a[2024]["cotisations"]["commune"]) == ("à compléter", None, None)
    assert (a[2025]["base"], a[2025]["statut"], a[2025]["total"]) == (None, "à compléter", None)


def test_hypothese_absente_signalee(conn):
    _tf(conn, 2024, 200000, avis=51500)
    r = fiscalite.taxe_fonciere(conn, AUJOURD_HUI, jusqu_a=2025)
    assert set(r["hypotheses_manquantes"]) == {"frais_gestion_tf_gemapi", "frais_gestion_teom", "frais_gestion_tse",
                                                "revalorisation_bases"}
    assert r["annees"][0]["frais"] == 0 and r["annees"][1]["base"] == 200000


def test_sans_avis(base):
    r = fiscalite.taxe_fonciere(base, AUJOURD_HUI)
    assert r["annees"] == [] and r["hypotheses_manquantes"] == []


def test_supprimer_taxe_fonciere(base):
    _tf(base, 2024, 200000, avis=51500)
    fiscalite.supprimer_taxe_fonciere(base, None, 2024)
    assert fiscalite.taxe_fonciere(base, AUJOURD_HUI)["annees"] == []
    assert base.execute("SELECT quoi FROM actions ORDER BY id DESC").fetchone()[0] == "avis de taxe foncière supprimé"


# ------------------------------------------------------------------ fiscalité locale
def test_service_dechets_avant_pendant_apres(base):
    _logement(base)
    a = _annees(fiscalite.fiscalite_locale(base, AUJOURD_HUI, jusqu_a=2028))
    assert [a[x]["dechets"] for x in range(2022, 2029)] == [0, 0, 14000, 15500, 15200, 16000, 16000]


def test_part_dechets_par_la_teom(base):
    _logement(base)
    a = _annees(fiscalite.fiscalite_locale(base, AUJOURD_HUI, jusqu_a=2026))
    assert (a[2022]["taxe_fonciere"], a[2022]["total"]) == (73100, 73100)
    assert a[2022]["part_dechets"] == pytest.approx((20000 + 1600) / 73100)
    assert a[2024]["part_dechets"] == pytest.approx(14000 / 67600)


def test_cout_du_logement(base):
    _logement(base)
    r = fiscalite.fiscalite_locale(base, AUJOURD_HUI, jusqu_a=2027)
    a = _annees(r)
    assert (a[2024]["taxe_fonciere"], a[2024]["total"], a[2024]["cout_par_mois"], a[2024]["statut"]) == (
        53600, 67600, 5633, "réel")
    assert a[2027]["statut"] == "projection" and a[2023]["evolution"] is not None
    r = fiscalite.fiscalite_locale(base, AUJOURD_HUI, jusqu_a=2026)
    assert r["evolution"]["euros"] == 70800 - 73100 and r["evolution"]["par_mois"] == -192
    assert r["evolution"]["part"] == pytest.approx(70800 / 73100 - 1)
    assert [f["total"] for f in r["factures"]] == [14000, 15500, 15200]


def test_levees(base):
    _logement(base)
    l2024 = fiscalite.fiscalite_locale(base, AUJOURD_HUI)["levees"][0]
    assert (l2024["annee"], l2024["levees"], l2024["forfait"], l2024["supplementaires"]) == (2024, 30, 24, 6)
    assert (l2024["cout_supplementaires"], l2024["abonnement"], l2024["cout_reel"]) == (3000, 14000, 17000)
    assert l2024["cout_par_levee"] == pytest.approx(17000 / 30) and l2024["intervalle"] == pytest.approx(365 / 30)


def test_levees_zero(base):
    fiscalite.enregistrer_dechets(base, None, annee=2024, tarif=None, abonnement=14000, regularisation=None,
                                  levees=0)
    [l] = fiscalite.fiscalite_locale(base, AUJOURD_HUI)["levees"]
    assert (l["supplementaires"], l["cout_reel"], l["cout_par_levee"], l["intervalle"]) == (0, 14000, None, None)


def test_simulation_trois_dernieres_annees(base):
    _logement(base)
    fiscalite.enregistrer_dechets(base, None, annee=2023, tarif=None, abonnement=None, regularisation=None,
                                  levees=28)
    s = fiscalite.fiscalite_locale(base, AUJOURD_HUI)["simulation"]
    assert (s["forfait"], s["prix"], s["objectif"], s["tarif"]) == (24, 500, 20, 16000)
    assert (s["annees_moyenne"], s["levees_moyennes"], s["ecart_objectif"], s["economie"]) == (
        [2024, 2025, 2026], 26, 6, 3000)
    assert (s["cout_projete"], s["cout_marginal"], s["frequence"]) == (16000, 500, pytest.approx(18.25))
    s = fiscalite.fiscalite_locale(base, AUJOURD_HUI, comme_le_classeur=True)["simulation"]
    assert (s["annees_moyenne"], s["levees_moyennes"], s["economie"]) == ([2023, 2024, 2025], 28, 4000)


def test_economie_moyenne_fractionnaire(base):
    for annee, levees in ((2024, 30), (2025, 26), (2026, 23)):
        fiscalite.enregistrer_dechets(base, None, annee=annee, tarif=None, abonnement=15000, regularisation=None,
                                      levees=levees)
    s = fiscalite.fiscalite_locale(base, AUJOURD_HUI)["simulation"]
    assert s["levees_moyennes"] == pytest.approx(79 / 3) and s["economie"] == 3167   # 6,333… × 5 € = 31,67 €


def test_simulation_objectif_zero(base):
    _hyp(base, dechets_objectif_levees=0)
    _logement(base)
    s = fiscalite.fiscalite_locale(base, AUJOURD_HUI)["simulation"]
    assert (s["frequence"], s["ecart_objectif"], s["economie"]) == (None, 26, 13000)


def test_simulation_sans_levees(base):
    s = fiscalite.fiscalite_locale(base, AUJOURD_HUI)["simulation"]
    assert (s["annees_moyenne"], s["levees_moyennes"], s["ecart_objectif"], s["economie"]) == ([], None, None, None)
    assert s["cout_projete"] == 16000


def test_teom_theorique(base):
    _logement(base)
    t = fiscalite.fiscalite_locale(base, AUJOURD_HUI, jusqu_a=2028)["teom"]
    assert (t["annee_base"], t["base"], t["taux"], t["cotisation"], t["frais"], t["theorique"]) == (
        2026, 216000, 0.10, 21600, 1700, 23300)
    assert (t["reel"], t["ecart"]) == (15200, -8100)
    t = fiscalite.fiscalite_locale(base, AUJOURD_HUI, jusqu_a=2028, comme_le_classeur=True)["teom"]
    assert (t["reel"], t["ecart"]) == (16000, -7300)


def test_teom_sans_taux(conn):
    _tf(conn, 2024, 200000, avis=1)
    t = fiscalite.fiscalite_locale(conn, AUJOURD_HUI)["teom"]
    assert t["cotisation"] is None and t["ecart"] is None and "teom_taux_avant" in fiscalite.fiscalite_locale(
        conn, AUJOURD_HUI)["hypotheses_manquantes"]


def test_dechets_vides_refuses(base):
    with pytest.raises(ValueError, match="au moins"):
        fiscalite.enregistrer_dechets(base, None, annee=2024, tarif=None, abonnement=None, regularisation=None,
                                      levees=None)
    with pytest.raises(ValueError, match="levées"):
        fiscalite.enregistrer_dechets(base, None, annee=2024, tarif=None, abonnement=None, regularisation=None,
                                      levees=-1)
