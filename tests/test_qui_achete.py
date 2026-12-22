"""Qui achète quoi : les dépenses de chacun, d'après ses cartes."""
from datetime import date

import pytest

from pecule import personnes, qui_achete
from test_a_venir import CARTE, _op, qui  # noqa: F401

LE = date(2026, 12, 22)


@pytest.fixture
def foyer(conn, qui):
    b = personnes.enregistrer(conn, id=None, nom="Personne B", logins=[], ce_pc=False)
    conn.execute("INSERT INTO comptes (nom, nature, numero_carte, decouvert, ordre) VALUES ('Carte 2222', 'carte',"
                 " '2222', 0, 9)")
    ids = {r["nom"]: r["id"] for r in conn.execute("SELECT id, nom FROM comptes")}
    qui_achete.attribuer(conn, qui, ids[CARTE], qui)
    qui_achete.attribuer(conn, qui, ids["Carte 2222"], b)
    _op(conn, "2026-12-03", "MARCHE EXEMPLE", 6000, compte=CARTE, categorie="Courses")
    _op(conn, "2026-12-04", "MARCHE EXEMPLE", 2000, compte="Carte 2222", categorie="Courses")
    _op(conn, "2026-12-05", "LOYER EXEMPLE", 80000)
    _op(conn, "2026-12-06", "VIR LIVRET", 9000, categorie="Livrets")          # de l'épargne : pas une dépense
    _op(conn, "2026-11-06", "RESTO EXEMPLE", 3000, compte=CARTE, categorie="Sorties")
    return qui, b, ids


def test_un_mois(conn, foyer):
    a, b, _ = foyer
    d = qui_achete.calculer(conn, LE, mois="2026-12")
    assert [(g["id"], g["total"], g["nombre"]) for g in d["groupes"]] == [(a, 6000, 1), (b, 2000, 1), (0, 80000, 1)]
    assert d["total"] == 88000 and d["attribue"]
    courses = next(l for l in d["lignes"] if l["categorie"] == "Courses")
    assert courses["montants"] == {a: 6000, b: 2000} and courses["total"] == 8000
    assert d["groupes"][0]["comptes"] == [CARTE]


def test_une_annee_et_le_mois_par_defaut(conn, foyer):
    assert qui_achete.calculer(conn, LE, annee=2026)["groupes"][0]["total"] == 9000
    assert qui_achete.calculer(conn, LE)["mois"] == "2026-12"


def test_attribuer(conn, foyer):
    a, b, ids = foyer
    with pytest.raises(ValueError):
        qui_achete.attribuer(conn, a, 999, a)
    with pytest.raises(ValueError):
        qui_achete.attribuer(conn, a, ids[CARTE], 999)
    qui_achete.attribuer(conn, a, ids[CARTE], None)
    assert qui_achete.calculer(conn, LE, mois="2026-12")["groupes"][0]["total"] == 0
    personnes.supprimer(conn, b)                                              # la carte redevient commune
    d = qui_achete.calculer(conn, LE, mois="2026-12")
    assert not d["attribue"] and d["groupes"][-1]["total"] == 88000
