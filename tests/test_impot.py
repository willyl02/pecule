"""L'impôt sur le revenu : avis par année de revenus, contrôles du classeur (tolérance d'un euro), frais de garde,
heures supplémentaires, synthèse (docs/reference/fiscalite.md § 3). Données inventées."""
import pytest

from pecule import impot

EXEMPLE = {"revenu_imposable": 4000000, "revenu_fiscal": 4000000, "impot_net": 240000, "retenue_source": 270000,
           "solde": -30000, "bareme": 300000, "decote": -20000, "credit_garde": -40000, "taux_marginal": 0.11,
           "salaires_1": 2500000, "salaires_2": 1900000, "parts": 3}


def _avis(conn, annee=2024, **champs):
    impot.enregistrer_avis(conn, None, annee=annee, **champs)


def _annee(conn, annee=2024):
    return next(a for a in impot.calculer(conn)["annees"] if a["annee"] == annee)


def test_exemple_fiscalite_md(conn):
    _avis(conn, **EXEMPLE)
    a = _annee(conn)
    assert (a["total_brut"], a["taux_moyen"], a["statut"], a["avis_en"]) == (4400000, pytest.approx(0.06),
                                                                              "remboursé", 2025)
    assert a["source"]["solde_recalcule"] == -30000 and a["source"]["controle"] == {"ok": True, "ecart": 0}
    assert a["source"]["couverture"] == pytest.approx(1.125)
    assert a["bareme"]["controle"] == {"ok": True, "ecart": 0} and a["bareme"]["impot_net"] == 240000
    assert conn.execute("SELECT quoi, detail FROM actions ORDER BY id DESC").fetchone()[:] == (
        "avis d'impôt sur le revenu", "2024")


def test_statuts(conn):
    _avis(conn, 2021, revenu_imposable=1, solde=100)
    _avis(conn, 2022, revenu_imposable=1, solde=-100)
    _avis(conn, 2023, revenu_imposable=1, solde=0)
    _avis(conn, 2024, revenu_imposable=1)
    assert [a["statut"] for a in impot.calculer(conn)["annees"]] == ["à payer", "remboursé", "soldé", "soldé"]


def test_avis_incomplet_a_completer(conn):
    _avis(conn, salaires_1=2500000)
    a = _annee(conn)
    assert (a["statut"], a["total_brut"], a["taux_moyen"]) == ("à compléter", 2500000, None)
    assert a["rfr"]["controle"] is None and a["bareme"]["controle"] is None and a["source"]["controle"] is None
    assert a["heures_sup"]["economie"] is None and a["garde"]["credit"] == 0
    assert impot.calculer(conn)["synthese"]["annees_saisies"] == 0


@pytest.mark.parametrize("bareme, ok", [(240100, True), (239900, True), (240101, False), (239899, False)])
def test_controle_tolere_un_euro(conn, bareme, ok):
    _avis(conn, revenu_imposable=4000000, impot_net=240000, bareme=bareme)
    c = _annee(conn)["bareme"]["controle"]
    assert c == {"ok": ok, "ecart": bareme - 240000}


def test_credits_signes(conn):
    _avis(conn, **EXEMPLE)
    assert _annee(conn)["bareme"]["controle"]["ok"]
    _avis(conn, **{**EXEMPLE, "credit_garde": 40000})   # saisi positif par erreur
    assert _annee(conn)["bareme"]["controle"] == {"ok": False, "ecart": 80000}


def test_rfr_heures_sup_et_prime(conn):
    _avis(conn, revenu_imposable=4000000, revenu_fiscal=4150000, heures_sup_1=100000, heures_sup_2=30000,
          prime_partage=20000, taux_marginal=0.11)
    r = _annee(conn)["rfr"]
    assert (r["ecart"], r["exonere"], r["controle"]) == (150000, 150000, {"ok": True, "ecart": 0})
    h = _annee(conn)["heures_sup"]
    assert (h["exonere"], h["economie"], h["part"]) == (150000, 16500, pytest.approx(150000 / 4150000))
    _avis(conn, revenu_imposable=4000000, heures_sup_1=100000)   # revenu fiscal non saisi : écart vide, compte 0
    r = _annee(conn)["rfr"]
    assert (r["ecart"], r["controle"]) == (None, {"ok": False, "ecart": -100000})


def test_garde_plafond_et_credit_positif(conn):
    _avis(conn, 2023, revenu_imposable=1)
    _avis(conn, 2024, revenu_imposable=1, garde_depenses=300000, garde_retenu=250000, credit_garde=-87500)
    g23, g24 = (a["garde"] for a in impot.calculer(conn)["annees"])
    assert g24 == {"depenses": 300000, "retenu": 250000, "plafond_atteint": True, "credit": 87500, "au_dela": 50000}
    assert (g23["plafond_atteint"], g23["credit"], g23["au_dela"]) == (None, 0, None)
    assert impot.calculer(conn)["totaux"]["garde"] == {"depenses": 300000, "retenu": 250000, "credit": 87500,
                                                       "au_dela": 50000}


def test_economie_heures_sup_somme_exacte(conn):
    _avis(conn, 2023, revenu_imposable=1, heures_sup_1=12345, taux_marginal=0.11)   # 1 357,95 c → 1 358
    _avis(conn, 2024, revenu_imposable=1, heures_sup_1=10005, taux_marginal=0.30)   # 3 001,5 c → 3 002
    r = impot.calculer(conn)
    assert [a["heures_sup"]["economie"] for a in r["annees"]] == [1358, 3002]
    assert r["totaux"]["heures_sup"] == {"exonere": 22350, "economie": 4359}       # 4 359,45 c, pas 4 360
    assert r["synthese"]["economie_cumulee"] == 4359


def test_synthese(conn):
    _avis(conn, 2022, revenu_imposable=3800000, impot_net=220000, retenue_source=200000, solde=20000)
    _avis(conn, 2023, revenu_imposable=3900000, impot_net=230000, retenue_source=250000, solde=-20000)
    _avis(conn, 2024, **EXEMPLE)
    r = impot.calculer(conn)
    s = r["synthese"]
    assert s["evolution_revenu"] == pytest.approx(4000000 / 3800000 - 1)
    assert s["evolution_impot"] == pytest.approx(240000 / 220000 - 1)
    assert s["rapport"] == pytest.approx((240000 / 220000 - 1) / (4000000 / 3800000 - 1))
    assert (s["taux_moyen_premiere"], s["taux_moyen_derniere"]) == (pytest.approx(220000 / 3800000),
                                                                    pytest.approx(0.06))
    assert (s["impot_cumule"], s["retenue_cumulee"], s["credits_garde_cumules"]) == (690000, 720000, 40000)
    assert (s["annees_saisies"], s["annees_remboursees"], s["solde_moyen"]) == (3, 2, -10000)
    assert r["evolution"]["impot_net"] == {"premiere": 220000, "derniere": 240000, "ecart": 20000,
                                           "part": pytest.approx(240000 / 220000 - 1)}
    assert r["totaux"]["bareme"]["impot_net"] == 690000 and r["totaux"]["bareme"]["decote"] == -20000


def test_sans_avis(conn):
    r = impot.calculer(conn)
    assert r["annees"] == [] and r["synthese"]["annees_saisies"] == 0 and r["synthese"]["solde_moyen"] is None


def test_avis_en_par_defaut(conn):
    _avis(conn, 2024, revenu_imposable=1, avis_en=2026)
    assert _annee(conn)["avis_en"] == 2026
    _avis(conn, 2024, revenu_imposable=1)
    assert _annee(conn)["avis_en"] == 2025


def test_champ_inconnu_refuse(conn):
    with pytest.raises(ValueError, match="inconnu"):
        _avis(conn, revenu_imposable=1, nom_du_declarant="x")


def test_supprimer_avis(conn):
    _avis(conn, revenu_imposable=1)
    impot.supprimer_avis(conn, None, 2024)
    assert impot.calculer(conn)["annees"] == []
