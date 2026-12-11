"""Tendances : Pareto, moyenne mobile sur trois mois, règle 50/30/20 (docs/reference/analyse.md § 2).
Données inventées."""
from datetime import date

import pytest

from pecule import referentiels, tendances


def _cat(conn, nom, genre="Dépense", nature=None, sous=()):
    i = referentiels.enregistrer_categorie(conn, None, id=None, nom=nom, type=genre, nature=nature,
                                           budget_variable=True)
    for s in sous:
        referentiels.enregistrer_sous_categorie(conn, None, id=None, categorie_id=i, nom=s)


def _op(conn, jour, categorie, montant, sous="", genre="Dépense", budget=1):
    conn.execute("INSERT INTO operations (date, type, categorie, sous_categorie, libelle, montant, compte, budget)"
                 " VALUES (?, ?, ?, ?, 'X', ?, 'Compte', ?)", (jour, genre, categorie, sous, montant, budget))


@pytest.fixture
def cinq(conn):
    _cat(conn, "Maison", sous=["S1", "S2", "S3", "S4", "S5"])
    for s, m in zip(["S1", "S2", "S3", "S4", "S5"], [50000, 30000, 10000, 6000, 4000]):
        _op(conn, "2026-03-01", "Maison", m, s)
    return conn


def test_pareto_exemple(cinq):
    p = tendances.pareto(cinq, 2026)
    assert [x["sous_categorie"] for x in p["postes"]] == ["S1", "S2", "S3", "S4", "S5"]
    assert [x["rang"] for x in p["postes"]] == [1, 2, 3, 4, 5]
    assert [x["cumul"] for x in p["postes"]] == pytest.approx([0.5, 0.8, 0.9, 0.96, 1.0])
    assert [x["zone"] for x in p["postes"]] == [tendances.ZONES[i] for i in (0, 0, 1, 2, 2)]   # 80 % pile : zone A
    assert p["postes"][1]["part"] == pytest.approx(0.3)
    assert (p["zone_a"], p["postes_positifs"], p["total_30"], p["total_categories"]) == (2, 5, 100000, 100000)


def test_pareto_trente_au_plus(conn):
    noms = [f"P{i:02d}" for i in range(35)]
    _cat(conn, "Divers", sous=noms)
    for n in noms:
        _op(conn, "2026-02-01", "Divers", 100, n)
    p = tendances.pareto(conn, 2026)
    assert len(p["postes"]) == 30 and p["postes_positifs"] == 35 and p["total_30"] == 3000


def test_pareto_par_nom_comme_le_classeur(conn):
    _cat(conn, "Logement", sous=["Assurance"])
    _cat(conn, "Transport", sous=["Assurance"])
    _op(conn, "2026-04-01", "Logement", 10000, "Assurance")
    _op(conn, "2026-04-02", "Transport", 5000, "Assurance")
    assert [x["montant"] for x in tendances.pareto(conn, 2026)["postes"]] == [10000, 5000]
    assert [x["montant"] for x in tendances.pareto(conn, 2026, par_nom=True)["postes"]] == [15000, 15000]


@pytest.fixture
def mois(conn):
    _cat(conn, "Divers")
    _cat(conn, "Salaires", "Revenu")
    for jour, m in (("2026-01-10", 100000), ("2026-02-10", 200000), ("2026-03-10", 300000)):
        _op(conn, jour, "Divers", m)
    _op(conn, "2026-01-27", "Salaires", 250000, genre="Revenu")
    _op(conn, "2026-04-02", "Divers", 99999, budget=0)
    return conn


def test_moyenne_mobile_exemple(mois):
    m = tendances.moyenne_mobile(mois, 2026, date(2026, 12, 2))
    assert [x["moyenne_mobile"] for x in m["mois"][:4]] == [None, None, 200000, 166667]
    assert (m["moyenne_depenses"], m["moyenne_revenus"]) == (200000, 250000)
    janvier, avril = m["mois"][0], m["mois"][3]
    assert janvier["ecart"] == pytest.approx(-0.5) and janvier["solde"] == 150000 and janvier["revenus"] == 250000
    assert avril["ecart"] is None and avril["alerte"] is False


def test_moyenne_mobile_pas_de_mois_futur(mois):
    m = tendances.moyenne_mobile(mois, 2026, date(2026, 5, 10))
    assert m["mois"][4]["moyenne_mobile"] == 100000
    assert all(x["moyenne_mobile"] is None for x in m["mois"][5:])


def test_moyenne_des_mois_actifs(conn):
    _cat(conn, "Divers")
    _op(conn, "2026-01-10", "Divers", 100000)
    _op(conn, "2026-03-10", "Divers", 50000)
    assert tendances.moyenne_mobile(conn, 2026, date(2026, 12, 1))["moyenne_depenses"] == 75000


def test_alerte_au_dela_de_15_pourcent(conn):
    _cat(conn, "Divers")
    _op(conn, "2026-01-10", "Divers", 116000)
    _op(conn, "2026-02-10", "Divers", 84000)
    m = tendances.moyenne_mobile(conn, 2026, date(2026, 12, 1))["mois"]
    assert m[0]["ecart"] == pytest.approx(0.16) and m[0]["alerte"] is True and m[1]["alerte"] is False
    conn.execute("UPDATE operations SET montant = montant - 1000 WHERE montant = 116000")
    conn.execute("UPDATE operations SET montant = montant + 1000 WHERE montant = 84000")
    assert tendances.moyenne_mobile(conn, 2026, date(2026, 12, 1))["mois"][0]["alerte"] is False   # 15 % pile


@pytest.fixture
def natures(conn):
    _cat(conn, "Logement", nature="Besoin")
    _cat(conn, "Sorties", nature="Envie")
    _cat(conn, "Épargne", nature="Épargne")
    _cat(conn, "Paiements non ventilés", "Revenu / Dépense")
    _cat(conn, "Salaires", "Revenu")
    for categorie, m in (("Logement", 50000), ("Sorties", 30000), ("Épargne", 10000),
                         ("Paiements non ventilés", 10000)):
        _op(conn, "2026-06-01", categorie, m)
    return conn


def test_cinquante_trente_vingt_exemple(natures):
    r = tendances.cinquante_trente_vingt(natures, 2026)
    assert [p["nature"] for p in r["parts"]] == ["Besoin", "Envie", "Épargne", "Non classé"]
    assert [p["montant"] for p in r["parts"]] == [50000, 30000, 10000, 10000] and r["total"] == 100000
    assert [p["part"] for p in r["parts"]] == pytest.approx([0.5, 0.3, 0.1, 0.1])
    assert [p["cible"] for p in r["parts"]] == [0.5, 0.3, 0.2, None]
    assert r["parts"][2]["ecart"] == pytest.approx(-0.1) and r["parts"][3]["ecart"] is None
    assert tendances.depenses_par_nature(natures, 2026)["Non classé"][5] == 10000


def test_categorie_de_revenu_hors_50_30_20(natures):
    _op(natures, "2026-06-03", "Salaires", 7000)            # une dépense rangée dans une catégorie de revenu
    _op(natures, "2026-06-04", "Catégorie disparue", 3000)  # absente du référentiel : non classée
    r = tendances.cinquante_trente_vingt(natures, 2026)
    assert r["total"] == 103000 and r["parts"][3]["montant"] == 13000
    # avec la liste du classeur, seules ses catégories comptent
    r = tendances.cinquante_trente_vingt(natures, 2026, categories=["Logement", "Sorties", "Épargne", "Salaires"])
    assert r["total"] == 90000 and r["parts"][3]["montant"] == 0


def test_tendances_annee_vide(natures):
    p = tendances.pareto(natures, 2031)
    assert (p["postes"], p["zone_a"], p["total_30"], p["postes_positifs"]) == ([], 0, 0, 0)
    m = tendances.moyenne_mobile(natures, 2031, date(2026, 12, 1))
    assert m["moyenne_depenses"] == 0 and all(x["ecart"] is None and not x["alerte"] for x in m["mois"])
    r = tendances.cinquante_trente_vingt(natures, 2031)
    assert r["total"] == 0 and all(p["part"] is None and p["ecart"] is None for p in r["parts"])


def test_5030_par_mois(natures):
    _op(natures, "2026-03-02", "Logement", 60000)
    _op(natures, "2026-03-03", "Sorties", 30000)
    _op(natures, "2026-03-04", "Épargne", 10000)
    r = tendances.cinquante_trente_vingt(natures, 2026)
    assert [m["mois"] for m in r["par_mois"]] == list(range(1, 13))
    mars = r["par_mois"][2]
    assert mars["total"] == 100000
    assert [(p["nature"], p["montant"]) for p in mars["parts"]] == [
        ("Besoin", 60000), ("Envie", 30000), ("Épargne", 10000), ("Non classé", 0)]
    assert [p["part"] for p in mars["parts"]] == pytest.approx([0.6, 0.3, 0.1, 0.0])
    # la somme des mois redonne l'année
    for i, p in enumerate(r["parts"]):
        assert sum(m["parts"][i]["montant"] for m in r["par_mois"]) == p["montant"]


def test_5030_mois_vide(natures):
    janvier = tendances.cinquante_trente_vingt(natures, 2026)["par_mois"][0]
    assert janvier["total"] == 0 and all(p["part"] is None and p["montant"] == 0 for p in janvier["parts"])


def test_5030_par_mois_suit_le_filtre(natures):
    r = tendances.cinquante_trente_vingt(natures, 2026, categories=["Logement", "Sorties"])
    juin = r["par_mois"][5]
    assert juin["total"] == 80000 and [p["montant"] for p in juin["parts"]] == [50000, 30000, 0, 0]
