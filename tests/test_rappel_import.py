"""Le rappel d'import : en retard au-delà du seuil, carte fermée ignorée, « plus tard » pour une seule personne."""
from datetime import date

import pytest

from pecule import rappel_import
from test_a_venir import CARTE, COMPTE, _releve, qui  # noqa: F401

LE = date(2026, 12, 22)


def test_en_retard(conn, qui):
    _releve(conn, "2026-12-10")
    _releve(conn, "2026-12-20", source="Carte 1111")
    d = rappel_import.etat(conn, LE, qui)
    assert d["montrer"] and d["jours"] == 12
    assert [(r["compte"], r["jours"]) for r in d["en_retard"]] == [(COMPTE, 12)]
    assert [r["compte"] for r in d["releves"]] == [COMPTE, CARTE]


def test_a_jour(conn, qui):
    _releve(conn, "2026-12-12")                                               # dix jours : le seuil, pas encore en retard
    d = rappel_import.etat(conn, LE, qui)
    assert not d["montrer"] and d["en_retard"] == [] and d["jours"] == 0


def test_carte_fermee(conn, qui):
    _releve(conn, "2026-12-20")
    _releve(conn, "2026-09-30", source="Carte 1111")
    assert rappel_import.etat(conn, LE, qui)["en_retard"] == []


def test_seuil(conn, qui):
    _releve(conn, "2026-12-10")
    rappel_import.regler(conn, qui, 15)
    assert not rappel_import.etat(conn, LE, qui)["montrer"]
    rappel_import.regler(conn, qui, 0)
    assert not rappel_import.etat(conn, date(2027, 6, 1), qui)["montrer"]
    with pytest.raises(ValueError):
        rappel_import.regler(conn, qui, 7)


def test_plus_tard(conn, qui):
    _releve(conn, "2026-12-01")
    rappel_import.plus_tard(conn, qui, LE)
    assert not rappel_import.etat(conn, LE, qui)["montrer"] and rappel_import.etat(conn, LE)["montrer"]
    assert rappel_import.etat(conn, date(2026, 12, 25), qui)["montrer"]


def test_journal_vide(conn, qui):
    d = rappel_import.etat(conn, LE, qui)
    assert not d["montrer"] and d["releves"] == []
