"""Le bilan de l'année (données inventées)."""
from datetime import date

import pytest

from pecule import bilan_annuel, credits, personnes
from test_a_venir import _loyer
from test_bilan import _cat, _op


@pytest.fixture
def base(conn):
    _cat(conn, "Salaires", "Revenu", None)
    _cat(conn, "Courses", "Dépense", "Besoin")
    _cat(conn, "Sorties", "Dépense", "Envie")
    _cat(conn, "Épargne", "Revenu / Dépense", "Épargne")
    for annee, salaire, courses in ((2025, 200000, 50000), (2026, 220000, 60000)):
        for m in range(1, 13 if annee == 2025 else 4):
            _op(conn, f"{annee}-{m:02d}-02", "Revenu", salaire, "Salaires")
            _op(conn, f"{annee}-{m:02d}-10", "Dépense", courses, "Courses")
    _op(conn, "2025-02-15", "Dépense", 30000, "Sorties", libelle="CONCERT EXEMPLE")
    _op(conn, "2026-02-15", "Dépense", 90000, "Sorties", libelle="VOYAGE EXEMPLE")
    _op(conn, "2026-03-20", "Dépense", 40000, "Épargne", libelle="LIVRET EXEMPLE")
    _op(conn, "2026-03-31", "Dépense", 700000, "Courses", libelle="HORS BUDGET", budget=0)
    return conn


LE = date(2026, 4, 3)


@pytest.fixture
def qui(conn):
    conn.execute("INSERT INTO periodicites (nom, occurrences, mois_consecutifs) VALUES ('Mensuel', 12, 1)")
    return personnes.enregistrer(conn, id=None, nom="Personne A", logins=[], ce_pc=True)


def test_annee_en_cours_face_aux_memes_mois(base):
    b = bilan_annuel.calculer(base, 2026, LE)
    assert (b["au"], b["complet"], b["comparaison"]) == ("2026-03-31", False, {"annee": 2025, "au": "2025-03-31"})
    assert (b["chiffres"]["revenus"], b["chiffres"]["depenses"], b["chiffres"]["verse"]) == (660000, 310000, 40000)
    assert b["chiffres"]["revenus_par_mois"] == 220000
    assert b["chiffres"]["taux_epargne"] == pytest.approx((660000 - 270000) / 660000)
    assert (b["avant"]["revenus"], b["avant"]["depenses"]) == (600000, 180000)      # janvier à mars 2025 seulement
    assert [(l["categorie"], l["montant"], l["avant"], l["ecart"]) for l in b["depenses"]] == [
        ("Courses", 180000, 150000, 30000), ("Sorties", 90000, 30000, 60000), ("Épargne", 40000, 0, 40000)]
    assert [l["montant"] for l in b["revenus"]] == [660000]
    assert [m["mois"] for m in b["mois"]] == ["2026-01", "2026-02", "2026-03"]
    assert (b["meilleur"], b["pire"]) == ("2026-01", "2026-02")
    assert b["plus_grosses"][0]["libelle"] == "VOYAGE EXEMPLE"
    assert all(o["categorie"] != "Épargne" and o["libelle"] != "HORS BUDGET" for o in b["plus_grosses"])


def test_annee_finie_sans_annee_d_avant(base):
    b = bilan_annuel.calculer(base, 2025, LE)
    assert (b["complet"], b["comparaison"], b["avant"]) == (True, None, None)
    assert len(b["mois"]) == 12 and b["depenses"][0]["ecart"] is None


def test_journal_commence_en_cours_d_annee_d_avant(base):
    base.execute("DELETE FROM operations WHERE date < '2025-02-01'")
    assert bilan_annuel.calculer(base, 2026, LE)["comparaison"] is None


def test_annee_bissextile(conn):
    _cat(conn, "Courses", "Dépense", "Besoin")
    _op(conn, "2027-01-05", "Dépense", 100, "Courses")
    _op(conn, "2028-02-29", "Dépense", 100, "Courses")
    assert bilan_annuel.calculer(conn, 2028, date(2028, 3, 1))["comparaison"]["au"] == "2027-02-28"


def test_annee_vide(conn, base):
    assert bilan_annuel.calculer(base, 2024, LE)["mois"] == []
    conn.execute("DELETE FROM operations")
    assert bilan_annuel.calculer(conn, 2026, LE)["mois"] == []


def test_prelevements_qui_ont_bouge(base, qui):
    _loyer(base, 5)
    for jour, montant in (("2025-12-05", 80000), ("2026-01-05", 80000), ("2026-02-05", 82000), ("2026-03-05", 82000)):
        _op(base, jour, "Dépense", montant, "Courses", libelle="LOYER EXEMPLE")
    b = bilan_annuel.calculer(base, 2026, LE)
    assert [(l["avant"], l["apres"], l["ecart"], l["depuis"]) for l in b["prelevements"]] == [
        (80000, 82000, 2000, "2026-02-05")]
    assert all(o["libelle"] != "LOYER EXEMPLE" for o in b["plus_grosses"])         # une charge n'est pas un achat


def test_credits_payes_dans_l_annee(base, qui):
    credits.enregistrer(base, qui, nom="Prêt Exemple", famille="immobilier", capital_emprunte=10000000,
                        restant_du=5000000, restant_au="2026-03-06", mensualite=50000, taux=0.01, jour=5,
                        libelle_bancaire="PRET EXEMPLE")
    for jour in ("2025-12-05", "2026-01-05", "2026-02-05", "2026-03-05"):
        _op(base, jour, "Dépense", 50000, "Courses", libelle="PRET EXEMPLE")
    c = bilan_annuel.calculer(base, 2026, LE)["credits"]
    assert [(l["nom"], l["paye"], l["echeances"]) for l in c["lignes"]] == [("Prêt Exemple", 150000, 3)]
    assert c["restant"] == 5000000


def test_un_achat_en_plusieurs_fois_compte_une_fois(base):
    base.execute("INSERT INTO echelonnes (marchand, montant_total, echeances, premiere_echeance) VALUES"
                 " ('Vélo Exemple', 120000, 4, '2026-01-20')")
    for m in (1, 2, 3):
        _op(base, f"2026-{m:02d}-20", "Dépense", 30000, "Sorties", libelle="CB VELO EXEMPLE")
    grosses = bilan_annuel.calculer(base, 2026, LE)["plus_grosses"]
    assert [(o["libelle"], o["montant"], o["fois"]) for o in grosses[:2]] == [
        ("CB VELO EXEMPLE", 90000, 3), ("VOYAGE EXEMPLE", 90000, 1)]
