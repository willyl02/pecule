"""Le résumé du dernier import."""
from datetime import date

import pytest

from pecule import resume_import
from test_a_venir import COMPTE, _loyer, _loyers_passes, _op, _releve, qui  # noqa: F401

LE = date(2026, 12, 22)


@pytest.fixture
def importe(conn, qui):
    _loyer(conn, 5)
    _loyers_passes(conn)
    conn.execute("INSERT INTO charges (libelle, montant, periodicite, jour, categorie, libelle_bancaire) VALUES"
                 " ('Box Exemple', 3000, 'Mensuel', 8, 'Logement', 'BOX EXEMPLE')")
    for m in ("2026-10", "2026-11"):
        _op(conn, f"{m}-08", "PRLV BOX EXEMPLE", 3000)
    _releve(conn, "2026-11-30")
    _releve(conn, "2026-12-20", debut="2026-12-01")
    lot = conn.execute("SELECT max(id) FROM imports").fetchone()[0]
    for jour, genre, categorie, libelle, montant, budget in (
            ("2026-12-05", "Dépense", "Logement", "PRLV LOYER EXEMPLE", 82500, 1),
            ("2026-12-06", "Dépense", "Courses", "MARCHE EXEMPLE", 9000, 1),
            ("2026-12-07", "Dépense", "Courses", "BOUTIQUE NOUVELLE EXEMPLE", 15000, 1),
            ("2026-12-08", "Dépense", "Livrets", "VIR LIVRET", 50000, 1),
            ("2026-12-09", "Dépense", "Autres", "REGLEMENT CARTE", 70000, 0),
            ("2026-12-10", "Revenu", "Salaires", "SALAIRE EXEMPLE", 200000, 1)):
        conn.execute("INSERT INTO operations (date, type, categorie, libelle, montant, compte, budget, import_id)"
                     " VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (jour, genre, categorie, libelle, montant, COMPTE, budget, lot))
    return qui


def test_resume(conn, importe):
    d = resume_import.dernier(conn, LE)
    assert (d["lignes"], d["depenses"], d["revenus"]) == (6, 156500, 200000)
    assert [s["fin"] for s in d["sources"]] == ["2026-12-20"]
    [loyer] = d["mouvements"]
    assert (loyer["avant"], loyer["apres"], loyer["ecart"], loyer["a_jour"]) == (80000, 82500, 2500, False)
    assert [m["libelle"] for m in d["manquants"]] == ["Box Exemple"]
    assert [g["libelle"] for g in d["plus_grosses"]] == ["BOUTIQUE NOUVELLE EXEMPLE", "MARCHE EXEMPLE"]
    assert "BOUTIQUE NOUVELLE EXEMPLE" in [n["libelle"] for n in d["nouveaux"]]


def test_petits_ecarts_ignores(conn, importe):
    conn.execute("UPDATE operations SET montant = 80090 WHERE libelle LIKE '%LOYER%' AND date > '2026-12'")
    assert resume_import.dernier(conn, LE)["mouvements"] == []


def test_a_classer(conn, importe):
    avant = resume_import.dernier(conn, LE)["a_classer"]
    conn.execute("UPDATE operations SET categorie = '', sous_categorie = '' WHERE libelle = 'MARCHE EXEMPLE'")
    assert resume_import.dernier(conn, LE)["a_classer"] == avant + 1


def test_import_repris_du_classeur(conn, importe):
    """Ses opérations ne lui sont pas liées : celles du compte, sur ses dates."""
    conn.execute("UPDATE operations SET import_id = NULL")
    assert resume_import.dernier(conn, LE)["lignes"] == 0                      # un relevé sans ligne nouvelle reste vide
    conn.execute("UPDATE imports SET lignes = 6")
    assert resume_import.dernier(conn, LE)["lignes"] == 6


def test_rien_d_importe(conn, qui):
    assert resume_import.dernier(conn, LE) is None
