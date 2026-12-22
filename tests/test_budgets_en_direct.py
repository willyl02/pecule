"""Les budgets du mois en direct : ce qui est dépensé, ce qu'il reste, et si le rythme tient jusqu'à la fin du mois."""
from datetime import date

import pytest

from pecule import budgets_en_direct as B
from pecule import prevision
from test_a_venir import _op, qui  # noqa: F401


@pytest.fixture
def budgets(conn, qui):
    conn.execute("INSERT INTO categories (nom, type, nature, budget_variable, ordre) VALUES"
                 " ('Sorties', 'Dépense', 'Envie', 1, 5), ('Transport', 'Dépense', 'Besoin', 1, 6)")
    prevision.regler_poste(conn, qui, 2026, "budget", "Courses", 60000)
    prevision.regler_poste(conn, qui, 2026, "budget", "Sorties", 10000)
    return qui


def _ligne(d, categorie):
    return next(l for l in d["lignes"] if l["categorie"] == categorie)


def test_mois_en_cours(conn, budgets):
    _op(conn, "2026-12-05", "MARCHE EXEMPLE", 42000, categorie="Courses")
    _op(conn, "2026-12-22", "RESTO EXEMPLE", 12500, categorie="Sorties")
    d = B.calculer(conn, date(2026, 12, 22))
    assert (d["mois"], d["statut"], d["au"], d["jours_restants"]) == ("2026-12", "en_cours", "2026-12-22", 9)
    courses = _ligne(d, "Courses")
    assert (courses["budget"], courses["depense"], courses["reste"], courses["etat"]) == (60000, 42000, 18000, "ok")
    assert courses["par_jour"] == 2000                                          # 180 € sur les 9 jours restants
    sorties = _ligne(d, "Sorties")
    assert (sorties["reste"], sorties["etat"], sorties["par_jour"]) == (-2500, "depasse", None)
    assert d["totaux"] == {"budget": 70000, "depense": 54500, "reste": 15500}    # les seules lignes budgétées


def test_trop_vite(conn, budgets):
    _op(conn, "2026-12-08", "MARCHE EXEMPLE", 42000, categorie="Courses")       # 70 % du budget le 8 du mois
    assert _ligne(B.calculer(conn, date(2026, 12, 8)), "Courses")["etat"] == "vite"


def test_sans_budget_la_moyenne_des_derniers_mois(conn, budgets):
    for m in range(6, 12):
        _op(conn, f"2026-{m:02d}-10", "TRAIN EXEMPLE", 3000 + m * 100, categorie="Transport")
    _op(conn, "2026-12-03", "TRAIN EXEMPLE", 5000, categorie="Transport")
    transport = _ligne(B.calculer(conn, date(2026, 12, 22)), "Transport")
    assert (transport["budget"], transport["etat"], transport["depense"]) == (0, "sans", 5000)
    assert transport["moyenne"] == 3850 and transport["reste"] is None


def test_rien_de_releve_ce_mois_ci(conn, budgets):
    _op(conn, "2026-11-30", "MARCHE EXEMPLE", 42000, categorie="Courses")
    d = B.calculer(conn, date(2026, 12, 22))
    assert (d["releve"], _ligne(d, "Courses")["etat"], _ligne(d, "Courses")["par_jour"]) == (0, "attente", None)


def test_mois_passe_et_a_venir(conn, budgets):
    _op(conn, "2026-11-05", "MARCHE EXEMPLE", 59000, categorie="Courses")
    passe = B.calculer(conn, date(2026, 12, 22), (2026, 11))
    assert passe["statut"] == "passe" and passe["jours_restants"] == 0
    assert _ligne(passe, "Courses")["etat"] == "ok" and _ligne(passe, "Courses")["par_jour"] is None
    futur = B.calculer(conn, date(2026, 12, 22), (2027, 1))                      # 2027 reprend les budgets de 2026
    assert futur["statut"] == "a_venir" and _ligne(futur, "Courses")["budget"] == 60000


def test_hors_budget_et_revenus_ignores(conn, budgets):
    conn.execute("INSERT INTO operations (date, type, categorie, libelle, montant, compte, budget) VALUES"
                 " ('2026-12-02', 'Dépense', 'Courses', 'X', 999, 'Compte Exemple', 0),"
                 " ('2026-12-02', 'Revenu', 'Courses', 'REMB', 500, 'Compte Exemple', 1)")
    assert _ligne(B.calculer(conn, date(2026, 12, 22)), "Courses")["depense"] == 0
