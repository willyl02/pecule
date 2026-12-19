"""L'échéancier : quand tombe une charge ou un revenu récurrent (docs/reference/echeancier.md)."""
from datetime import date

import pytest

from pecule import echeancier as E


def _p(nom, occurrences, premier_mois=None, mois_consecutifs=False):
    return {"nom": nom, "occurrences": occurrences, "premier_mois": premier_mois, "mois_consecutifs": mois_consecutifs}


def _mois_dus(r):
    return [m for m in range(1, 13) if E.du(r, m)]


@pytest.mark.parametrize("periodicite, attendus", [
    (_p("Mensuel", 12, 1, True), list(range(1, 13))),
    (_p("Trimestriel", 4, 8), [2, 5, 8, 11]),
    (_p("Semestriel", 2, 1), [1, 7]),
    (_p("Annuel", 1, 3), [3]),
    (_p("Mensuel (10 mois)", 10, 3, True), list(range(3, 13))),
    (_p("Mensuel (4 mois)", 4, 9, True), [9, 10, 11, 12]),
    (_p("5 par an", 5, 1), [1, 2, 3, 4, 5]),
])
def test_tableau_des_mois_dus(periodicite, attendus):
    assert _mois_dus(E.rythme(periodicite)) == attendus


def test_pas_d_une_periodicite():
    assert E.rythme(_p("Trimestriel", 4, 8)) == E.Rythme(occurrences=4, premier_mois=8, pas=3)
    assert E.rythme(_p("Mensuel (4 mois)", 4, 9, True)).pas == 1
    assert E.rythme(_p("5 par an", 5)).pas == 1


def test_periodicite_inconnue_jamais_due():
    r = E.rythme(None)
    assert r.occurrences == 0 and r.pas == 0 and _mois_dus(r) == []


def test_premier_mois_de_la_charge_prioritaire():
    assert _mois_dus(E.rythme(_p("Annuel", 1, 3), premier_mois=10)) == [10]
    assert _mois_dus(E.rythme(_p("Annuel", 1))) == [1]   # ni la charge ni la périodicité : janvier


def test_exemple_assurance_trimestrielle():
    r = E.rythme(_p("Trimestriel", 4), premier_mois=8)
    assert E.du(r, 11) and not E.du(r, 12)


def test_plus_mois_anniversaire_et_mois_court():
    assert E.plus_mois(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert E.plus_mois(date(2026, 1, 31), 2) == date(2026, 3, 31)
    assert E.plus_mois(date(2026, 11, 10), 3) == date(2027, 2, 10)


def test_echelonne_finit_et_ne_revient_pas():
    e = {"montant_total": 24000, "echeances": 4, "premiere_echeance": "2026-11-10"}
    assert E.echeances_echelonne(e) == [(date(2026, 11, 10), 6000), (date(2026, 12, 10), 6000),
                                        (date(2027, 1, 10), 6000), (date(2027, 2, 10), 6000)]


def _charge(conn, libelle, montant, periodicite, *, jour=5, projection=1, prevision=1, premier_mois=None):
    conn.execute("INSERT INTO charges (libelle, categorie, montant, periodicite, jour, projection, prevision,"
                 " premier_mois) VALUES (?, 'Logement', ?, ?, ?, ?, ?, ?)",
                 (libelle, montant, periodicite, jour, projection, prevision, premier_mois))


def test_du_au_mois_respecte_projection_et_prevision(conn):
    conn.execute("INSERT INTO periodicites (nom, occurrences, premier_mois, mois_consecutifs) VALUES"
                 " ('Mensuel', 12, NULL, 1), ('Trimestriel', 4, 2, 0)")
    _charge(conn, "Loyer", 70000, "Mensuel", jour=15)
    _charge(conn, "Assurance", 9000, "Trimestriel", jour=12)               # février, mai, août, novembre
    _charge(conn, "Hors projection", 1000, "Mensuel", projection=0)
    _charge(conn, "Hors prévision", 2000, "Mensuel", prevision=0)
    _charge(conn, "Sans montant", None, "Mensuel")
    _charge(conn, "Périodicité inconnue", 500, "Tous les 3 jours")
    conn.execute("INSERT INTO revenus (libelle, categorie, montant, periodicite, jour, projection) VALUES"
                 " ('Salaire', 'Salaires', 245000, 'Mensuel', 28, 1), ('Prime', 'Salaires', 10000, 'Mensuel', 28, 0)")
    conn.execute("INSERT INTO echelonnes (marchand, montant_total, echeances, premiere_echeance, categorie)"
                 " VALUES ('Magasin Exemple', 30000, 3, '2026-10-20', 'Équipement')")

    def libelles(annee, mois, quoi, pour):
        return sorted(e.libelle for e in E.du_au_mois(conn, annee, mois, quoi=quoi, pour=pour))

    assert libelles(2026, 11, "charges", "projection") == ["Assurance", "Hors prévision", "Loyer",
                                                           "Échelonné : Magasin Exemple (3 fois)"]
    assert libelles(2026, 11, "charges", "prevision") == ["Assurance", "Hors projection", "Loyer",
                                                          "Échelonné : Magasin Exemple (3 fois)"]
    assert libelles(2026, 12, "charges", "prevision") == ["Hors projection", "Loyer",
                                                          "Échelonné : Magasin Exemple (3 fois)"]
    assert libelles(2027, 1, "charges", "prevision") == ["Hors projection", "Loyer"]
    assert libelles(2026, 11, "revenus", "projection") == ["Salaire"]
    echelonne = next(e for e in E.du_au_mois(conn, 2026, 11, quoi="charges", pour="projection")
                     if e.origine == "echelonne")
    assert (echelonne.montant, echelonne.jour, echelonne.categorie) == (10000, 20, "Équipement")
    loyer = next(e for e in E.du_au_mois(conn, 2026, 11, quoi="charges", pour="projection") if e.libelle == "Loyer")
    assert (loyer.origine, loyer.montant, loyer.jour) == ("charge", 70000, 15)


def test_revenu_variable_prend_le_montant_prevu_du_mois(conn):
    conn.execute("INSERT INTO periodicites (nom, occurrences, premier_mois, mois_consecutifs) VALUES"
                 " ('Mensuel', 12, NULL, 1), ('Annuel', 1, 6, 0)")
    conn.execute("INSERT INTO revenus (id, libelle, categorie, montant, periodicite, jour, projection, variable) VALUES"
                 " (1, 'Salaire A', 'Salaires', 200000, 'Mensuel', 28, 1, 1),"
                 " (2, 'Salaire B', 'Salaires', 150000, 'Mensuel', 28, 1, 0),"
                 " (3, 'Prime exemple', 'Salaires', NULL, 'Annuel', 28, 1, 1)")
    conn.execute("INSERT INTO revenus_mois (revenu_id, annee, mois, montant) VALUES"
                 " (1, 2026, 12, 410000), (1, 2026, 8, 0), (1, 2025, 12, 999900), (3, 2026, 11, 30000),"
                 " (2, 2026, 12, 777700)")

    def montants(annee, mois):
        return {e.libelle: e.montant for e in E.du_au_mois(conn, annee, mois, quoi="revenus", pour="projection")}

    assert montants(2026, 12) == {"Salaire A": 410000, "Salaire B": 150000}   # B n'est pas variable
    assert montants(2026, 3) == {"Salaire A": 200000, "Salaire B": 150000}    # sans montant prévu : l'habituel
    assert montants(2026, 8) == {"Salaire B": 150000}                         # 0 prévu : rien ce mois-là
    assert montants(2026, 11) == {"Salaire A": 200000, "Salaire B": 150000, "Prime exemple": 30000}
    assert montants(2026, 6) == {"Salaire A": 200000, "Salaire B": 150000}    # prime : montant vide, rien
    assert montants(2025, 12)["Salaire A"] == 999900
