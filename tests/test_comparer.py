"""Comparer deux périodes, les dépenses cumulées, la frise du mois."""
from datetime import date

import pytest

from pecule import comparer, frise
from test_a_venir import COMPTE, _loyer, _op, _releve, qui  # noqa: F401

LE = date(2026, 12, 15)


@pytest.fixture
def journal(conn, qui):
    _op(conn, "2026-11-03", "CB MARCHE EXEMPLE 0311", 12000, categorie="Courses")
    _op(conn, "2026-11-20", "CB MARCHE EXEMPLE 2011", 8000, categorie="Courses")
    _op(conn, "2026-11-05", "PRLV LOYER EXEMPLE", 80000)
    _op(conn, "2026-11-06", "CB LIBRAIRIE EXEMPLE", 3000, categorie="Courses")
    _op(conn, "2026-11-28", "VIR LIVRET EXEMPLE", 20000, categorie="Livrets")
    _op(conn, "2026-11-28", "VIR SALAIRE EXEMPLE", 250000, genre="Revenu", categorie="Salaires")
    _op(conn, "2026-10-04", "CB MARCHE EXEMPLE 0410", 15000, categorie="Courses")
    _op(conn, "2026-10-05", "PRLV LOYER EXEMPLE", 80000)
    _op(conn, "2026-10-25", "CB CINEMA EXEMPLE", 2000, categorie="Courses")
    _op(conn, "2026-10-28", "VIR SALAIRE EXEMPLE", 240000, genre="Revenu", categorie="Salaires")
    _op(conn, "2026-09-05", "PRLV LOYER EXEMPLE", 78000)
    _releve(conn, "2026-11-30")
    return qui


def test_un_mois_et_celui_d_avant(conn, journal):
    c = comparer.calculer(conn, LE)                                 # par défaut : le dernier mois complet
    assert (c["nom"], c["autre"]["nom"], c["en_cours"]) == ("novembre 2026", "octobre 2026", False)
    assert c["total"] == {"ici": 103000, "autre": 97000, "ecart": 6000, "part": 6000 / 97000, "nombre": 4}
    assert c["epargne"]["ici"] == 20000                             # l'épargne n'est pas une dépense
    assert [(x["categorie"], x["ecart"]) for x in c["categories"]] == [("Logement", 0), ("Courses", 6000)]
    assert [(x["nom"], x["ici"], x["autre"], x["nombre"]) for x in c["commerces"]] == [
        ("MARCHE EXEMPLE", 20000, 15000, 2), ("LIBRAIRIE EXEMPLE", 3000, 0, 1), ("CINEMA EXEMPLE", 0, 2000, 0),
        ("LOYER EXEMPLE", 80000, 80000, 1)]
    r = comparer.calculer(conn, LE, genre="Revenu")
    assert r["total"]["ecart"] == 10000 and r["categories"][0]["categorie"] == "Salaires"


def test_la_moyenne_ne_compte_que_les_mois_du_journal(conn, journal):
    c = comparer.calculer(conn, LE, avec="moyenne-3")
    assert c["autre"] == {"nom": "moyenne de 2 mois", "du": None, "au": None, "periodes": 2}
    assert c["total"]["autre"] == 87500                             # (97000 + 78000) / 2
    with pytest.raises(ValueError, match="à un mois"):
        comparer.calculer(conn, LE, du="2026-01-01", au="2026-12-31", avec="moyenne-3")


def test_un_mois_en_cours_se_compare_au_meme_jour(conn, journal):
    _op(conn, "2026-12-03", "CB MARCHE EXEMPLE 0312", 5000, categorie="Courses")
    _releve(conn, "2026-12-10")
    c = comparer.calculer(conn, LE, du="2026-12-01", au="2026-12-31")
    assert c["en_cours"] and c["arret"] == "2026-12-10" and c["autre"]["au"] == "2026-11-10"
    assert c["total"]["ici"] == 5000 and c["total"]["autre"] == 95000
    c = comparer.calculer(conn, LE, du="2026-12-01", au="2026-12-31", entier=True)
    assert c["arret"] is None and c["total"]["autre"] == 103000


def test_les_periodes(conn, journal):
    def autre(du, au, avec="avant"):
        a = comparer.calculer(conn, date(2028, 1, 1), du=du, au=au, avec=avec, entier=True)["autre"]
        return a["du"], a["au"], a["nom"]
    assert autre("2026-01-01", "2026-12-31") == ("2025-01-01", "2025-12-31", "2025")
    assert autre("2026-03-01", "2026-03-31") == ("2026-02-01", "2026-02-28", "février 2026")
    assert autre("2026-11-03", "2026-11-09") == ("2026-10-27", "2026-11-02", "du 27 octobre au 2 novembre 2026")
    assert autre("2026-02-01", "2026-02-28", "an-dernier") == ("2025-02-01", "2025-02-28", "février 2025")
    assert autre("2026-10-01", "2026-11-30") == ("2026-08-01", "2026-09-30", "du 1er août au 30 septembre 2026")
    c = comparer.calculer(conn, LE, du="2026-11-01", au="2026-11-30", avec="dates", avec_du="2026-09-01", avec_au="2026-09-30")
    assert c["total"]["autre"] == 78000
    for refus in ({"du": "2026-11-01"}, {"du": "2026-11-09", "au": "2026-11-01"}, {"avec": "dates"}, {"avec": "jamais"},
                  {"genre": "Tous"}):
        with pytest.raises(ValueError):
            comparer.calculer(conn, LE, **refus)


def test_une_base_vide(conn, qui):
    c = comparer.calculer(conn, LE)
    assert c["total"]["ici"] == 0 and c["categories"] == [] and c["nom"] == "décembre 2026"
    assert comparer.calculer(conn, LE, avec="moyenne-3")["autre"]["nom"] == "aucun mois d'avant"
    assert comparer.cumul(conn, LE)["ici"] == [None] * 31


def test_les_depenses_cumulees(conn, journal):
    c = comparer.cumul(conn, LE)
    assert c["mois"] == "2026-11" and c["vus"] == 30 and c["fin_estimee"] is None
    assert (c["ici"][1], c["ici"][2], c["ici"][4], c["ici"][-1]) == (0, 12000, 92000, 103000)
    assert c["avant"][-1] == 97000 and c["moyenne"][-1] == 87500 and c["mois_moyenne"] == 2
    assert comparer.cumul(conn, LE, courantes=True)["ici"][-1] == 23000     # sans le loyer
    _op(conn, "2026-12-03", "CB MARCHE EXEMPLE 0312", 5000, categorie="Courses")
    _releve(conn, "2026-12-10")
    c = comparer.cumul(conn, LE)
    assert c["vus"] == 10 and c["ici"][9] == 5000 and c["ici"][10] is None
    assert c["fin_estimee"] == 5000 + c["moyenne"][-1] - c["moyenne"][9]
    with pytest.raises(ValueError):
        comparer.cumul(conn, LE, mois="2026-13")


def test_la_frise_du_mois(conn, journal):
    _loyer(conn, 5)
    conn.execute("INSERT INTO revenus (libelle, montant, periodicite, jour, categorie, libelle_bancaire)"
                 " VALUES ('Salaire Exemple', 250000, 'Mensuel', 28, 'Salaires', 'SALAIRE EXEMPLE')")
    f = frise.calculer(conn, LE, mois="2026-11")
    vus = {(p["jour"], p["ligne"], p["entree"], p["attendu"]) for p in f["points"]}
    assert {(5, "Charges", False, False), (3, "Achats", False, False), (28, "Épargne", False, False),
            (28, "Revenus", True, False)} <= vus and not any(p["attendu"] for p in f["points"])
    assert not f["soldes"][-1]["prevu"] and f["fin_de_mois"] == f["soldes"][-1]["solde"]
    f = frise.calculer(conn, LE)
    assert {(p["jour"], p["ligne"], p["attendu"]) for p in f["points"]} == {(5, "Charges", True), (28, "Revenus", True)}
    assert f["precedent"] == "2026-11" and f["suivant"] == "2027-01" and f["soldes"][0]["prevu"]
    with pytest.raises(ValueError):
        frise.calculer(conn, LE, mois="2026-13")
