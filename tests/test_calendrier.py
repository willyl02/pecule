"""Le calendrier des prélèvements : le mois en échéances, jour par jour (spec lot 6 § 6.2). Données inventées."""
from datetime import date

import pytest

from pecule import calendrier


@pytest.fixture
def base(conn):
    conn.execute("INSERT INTO comptes (nom, nature) VALUES ('Compte Exemple', 'courant'), ('Carte Exemple', 'carte')")
    conn.execute("INSERT INTO periodicites (nom, occurrences, mois_consecutifs) VALUES ('Mensuel', 12, 1)")
    conn.execute("INSERT INTO charges (libelle, categorie, sous_categorie, montant, periodicite, jour) VALUES"
                 " ('Loyer Exemple', 'Logement', 'Loyer', 70000, 'Mensuel', 5),"
                 " ('Assurance Exemple', 'Logement', 'Assurance', 3000, 'Mensuel', 31),"
                 " ('Box Exemple', 'Abonnements', '', 2999, 'Mensuel', NULL)")
    conn.execute("INSERT INTO revenus (libelle, categorie, montant, periodicite, jour) VALUES"
                 " ('Salaire Exemple', 'Salaires', 250000, 'Mensuel', 28)")
    conn.execute("INSERT INTO echelonnes (marchand, montant_total, echeances, premiere_echeance, categorie)"
                 " VALUES ('Magasin Exemple', 30000, 3, '2026-01-15', 'Maison')")
    return conn


def _jour(m, n):
    return m["jours"][n - 1]


def test_echeances_d_un_mois(base):
    base.execute("INSERT INTO revenus (libelle, montant, periodicite, jour) VALUES ('Prime Exemple', 5000, 'Mensuel', 5)")
    m = calendrier.mois(base, 2026, 1, date(2026, 6, 1))
    assert (m["mois"], len(m["jours"]), m["en_cours"]) == ("2026-01", 31, False)
    assert [(e["libelle"], e["genre"], e["montant"]) for e in _jour(m, 5)["echeances"]] == [
        ("Prime Exemple", "revenu", 5000), ("Loyer Exemple", "charge", 70000)]
    assert _jour(m, 5)["echeances"][1]["categorie"] == "Logement"
    assert [(e["genre"], e["montant"]) for e in _jour(m, 15)["echeances"]] == [("echelonne", 10000)]
    assert (_jour(m, 31)["sorties"], _jour(m, 28)["entrees"]) == (3000, 250000)
    assert (m["sorties"], m["entrees"]) == (83000, 255000)
    assert m["plus_charge"] == {"jour": 5, "date": "2026-01-05", "sorties": 70000}


def test_jour_31_en_fevrier(base):
    m = calendrier.mois(base, 2026, 2, date(2026, 6, 1))
    assert len(m["jours"]) == 28
    assert [e["libelle"] for e in _jour(m, 28)["echeances"]] == ["Salaire Exemple", "Assurance Exemple"]


def test_echelonne_seulement_sur_ses_mois(base):
    for mois, attendu in ((1, 1), (2, 1), (3, 1), (4, 0)):
        m = calendrier.mois(base, 2026, mois, date(2026, 6, 1))
        echelonnes = [e for j in m["jours"] for e in j["echeances"] if e["genre"] == "echelonne"]
        assert len(echelonnes) == attendu


def test_charge_sans_jour_a_part(base):
    m = calendrier.mois(base, 2026, 1, date(2026, 6, 1))
    assert m["sans_jour"] == ["Box Exemple"]
    assert all(e["libelle"] != "Box Exemple" for j in m["jours"] for e in j["echeances"])


def test_debits_differes_par_jour_de_reglement(base):
    for montant in (4500, 1500):
        base.execute("INSERT INTO operations (date, type, libelle, montant, compte, date_reglement) VALUES"
                     " ('2025-12-20', 'Dépense', 'ACHAT EXEMPLE', ?, 'Carte Exemple', '2026-01-08')", (montant,))
    m = calendrier.mois(base, 2026, 1, date(2026, 6, 1))
    assert [(e["libelle"], e["genre"], e["montant"]) for e in _jour(m, 8)["echeances"]] == [
        ("Débit différé : Carte Exemple", "debit_differe", 6000)]
    assert m["sorties"] == 89000


def test_jours_releves_et_point_bas(base):
    base.execute("INSERT INTO operations (date, type, libelle, montant, compte) VALUES"
                 " ('2026-01-10', 'Dépense', 'COURSES EXEMPLE', 1000, 'Compte Exemple')")
    m = calendrier.mois(base, 2026, 1, date(2026, 1, 12))
    assert (m["frontiere"], m["en_cours"]) == ("2026-01-10", True)
    assert [j["releve"] for j in m["jours"]][:11] == [True] * 10 + [False]
    bas = [j for j in m["jours"] if j["point_bas"]]
    assert len(bas) == 1 and bas[0]["date"] == "2026-01-15"   # l'échelonné, avant le salaire du 28
    autre = calendrier.mois(base, 2026, 2, date(2026, 1, 12))
    assert not any(j["point_bas"] for j in autre["jours"])


def test_mois_sans_echeance(conn):
    m = calendrier.mois(conn, 2026, 7, date(2026, 7, 1))
    assert all(j["echeances"] == [] for j in m["jours"])
    assert (m["sorties"], m["entrees"], m["plus_charge"], m["sans_jour"]) == (0, 0, None, [])


def test_premier_jour_et_voisins(conn):
    m = calendrier.mois(conn, 2026, 3, date(2026, 1, 1))
    assert (m["premier_jour"], m["precedent"], m["suivant"]) == (6, "2026-02", "2026-04")
    m = calendrier.mois(conn, 2026, 12, date(2026, 1, 1))
    assert (m["precedent"], m["suivant"]) == ("2026-11", "2027-01")
    assert calendrier.mois(conn, 2026, 1, date(2026, 1, 1))["precedent"] == "2025-12"
