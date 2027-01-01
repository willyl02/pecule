"""Tableau de bord : indicateurs, douze mois, solde du compte, rapprochement (docs/reference/tableau-de-bord.md)."""
from datetime import date

import pytest

from pecule import personnes, tableau_de_bord as T


@pytest.fixture
def qui(conn):
    conn.execute("INSERT INTO comptes (nom, nature) VALUES ('Compte courant', 'courant'), ('Carte 1111', 'carte')")
    conn.execute("INSERT INTO periodicites (nom, occurrences, mois_consecutifs) VALUES ('Mensuel', 12, 1)")
    return personnes.enregistrer(conn, id=None, nom="Personne A", logins=[], ce_pc=True)


def _op(conn, jour, genre, montant, *, compte="Compte courant", categorie="Divers", budget=1, pointee=0):
    conn.execute("INSERT INTO operations (date, type, categorie, libelle, montant, compte, budget, pointee)"
                 " VALUES (?, ?, ?, 'X', ?, ?, ?, ?)", (jour, genre, categorie, montant, compte, budget, pointee))


def test_indicateurs_exemple(conn, qui):
    _op(conn, "2026-03-27", "Revenu", 3000000)
    _op(conn, "2026-04-10", "Dépense", 2700000)
    conn.execute("INSERT INTO charges (libelle, montant, periodicite) VALUES ('Socle', 75000, 'Mensuel')")
    i = T.indicateurs(conn, 2026)
    assert (i["revenus"], i["depenses"], i["solde"], i["charges_fixes"], i["reste_a_vivre"]) == (
        3000000, 2700000, 300000, 900000, 175000)
    assert i["taux_epargne"] == pytest.approx(0.1) and i["part_charges_fixes"] == pytest.approx(1 / 3)
    assert i["epargne_estimee"] is None


def test_budget_non_exclu_des_indicateurs(conn, qui):
    _op(conn, "2026-03-03", "Dépense", 50000, budget=0)    # règlement carte groupé
    _op(conn, "2026-02-14", "Dépense", 20000, compte="Carte 1111")
    _op(conn, "2025-12-31", "Dépense", 99999)
    assert T.indicateurs(conn, 2026)["depenses"] == 20000


def test_verse_epargne_par_nature(conn, qui):
    conn.execute("INSERT INTO categories (nom, type, nature) VALUES ('Épargne & placements', 'Dépense', 'Épargne')")
    _op(conn, "2026-01-02", "Dépense", 15000, categorie="Épargne & placements", budget=0)
    _op(conn, "2026-06-02", "Revenu", 4000, categorie="Épargne & placements")
    _op(conn, "2026-06-02", "Dépense", 9000, categorie="Divers")
    assert T.indicateurs(conn, 2026)["verse_epargne"] == 11000


def test_solde_du_compte_exemple(conn, qui):
    T.enregistrer_rapprochement(conn, qui, "Compte courant", 100000, None)
    _op(conn, "2025-12-20", "Revenu", 10000)
    _op(conn, "2026-01-27", "Revenu", 245000)
    _op(conn, "2026-01-05", "Dépense", 205000, budget=0)
    _op(conn, "2026-01-15", "Dépense", 7000, compte="Carte 1111")   # pas le compte suivi
    m = T.douze_mois(conn, 2026, "Compte courant")
    assert [x["solde_compte"] for x in m["mois"]] == [150000] * 12
    assert m["mois"][0]["revenus"] == 245000 and m["mois"][0]["depenses"] == 7000
    assert m["mois"][0]["taux"] == pytest.approx(238000 / 245000) and m["mois"][1]["taux"] is None
    assert m["total"] == {"revenus": 245000, "depenses": 7000, "solde": 238000, "taux": pytest.approx(238000 / 245000),
                          "revenus_a_venir": 0, "depenses_a_venir": 0, "solde_prevu": None, "taux_prevu": None}
    assert T.solde_au(conn, "Compte courant", date(2026, 1, 1)) == 110000


def test_rapprochement_exemple(conn, qui):
    T.enregistrer_rapprochement(conn, qui, "Compte courant", 100000, 138000)
    _op(conn, "2026-01-27", "Revenu", 500000, pointee=1)
    _op(conn, "2026-01-28", "Dépense", 460000, pointee=1)
    _op(conn, "2026-01-29", "Dépense", 1000)
    _op(conn, "2026-01-29", "Dépense", 3000, compte="Carte 1111")
    r = T.rapprochement(conn, "Compte courant")
    assert r == {"compte": "Compte courant", "solde_depart": 100000, "revenus_pointes": 500000,
                 "depenses_pointees": 460000, "solde_theorique": 140000, "solde_releve": 138000, "ecart": 2000,
                 "non_pointees": 1, "banque": None}
    assert T.compte_suivi(conn) == "Compte courant"
    with pytest.raises(ValueError, match="Compte inconnu"):
        T.enregistrer_rapprochement(conn, qui, "Compte fermé", 0, None)


def test_compte_suivi(conn, qui):
    assert T.compte_suivi(conn) == "Compte courant"     # l'unique compte courant
    T.enregistrer_rapprochement(conn, qui, "Carte 1111", 0, None)
    assert T.compte_suivi(conn) == "Carte 1111"
    conn.execute("DELETE FROM comptes WHERE nom = 'Carte 1111'")
    assert T.compte_suivi(conn) == "Compte courant"


def test_tableau_de_bord_sans_operations_ni_compte(conn):
    i = T.indicateurs(conn, 2026)
    assert (i["revenus"], i["depenses"], i["solde"], i["taux_epargne"], i["part_charges_fixes"]) == (0, 0, 0, None, None)
    assert T.compte_suivi(conn) is None
    m = T.douze_mois(conn, 2026, None)
    assert len(m["mois"]) == 12 and all(x["solde_compte"] is None for x in m["mois"])
    r = T.rapprochement(conn, None)
    assert r["compte"] is None and r["ecart"] is None and r["non_pointees"] == 0


def test_soldes_du_jour_un_point_par_jour_jusqu_au_journal(conn, qui):
    T.enregistrer_rapprochement(conn, qui, "Compte courant", 100000, None)
    _op(conn, "2025-12-20", "Revenu", 10000)
    _op(conn, "2026-01-03", "Dépense", 5000)
    _op(conn, "2026-01-03", "Dépense", 1000, budget=0)
    _op(conn, "2026-02-27", "Revenu", 245000)
    _op(conn, "2026-01-10", "Dépense", 7000, compte="Carte 1111")      # pas le compte suivi
    jours = T.soldes_du_jour(conn, "Compte courant", 2026)
    assert len(jours) == 31 + 27                                        # jusqu'à la dernière date du journal
    assert jours[0] == {"date": "2026-01-01", "solde": 110000}
    assert jours[2] == {"date": "2026-01-03", "solde": 104000}          # en fin de journée
    assert jours[-1] == {"date": "2026-02-27", "solde": 349000}
    assert T.soldes_du_jour(conn, "Compte courant", 2027) == []
    assert len(T.soldes_du_jour(conn, "Compte courant", 2025)) == 365
    assert T.soldes_du_jour(conn, None, 2026) == []


def test_fenetre_de_douze_mois_avec_la_suite_projetee(conn):
    """Les tuiles annuelles glissent : douze mois finissant au mois choisi ; après le mois en cours, la projection
    (revenus récurrents, charges, budgets de la Prévision)."""
    from datetime import date

    from pecule import prevision
    from pecule.tableau_de_bord import fenetre
    conn.execute("INSERT INTO comptes (nom, nature) VALUES ('Compte courant', 'courant')")
    conn.execute("INSERT INTO periodicites (nom, occurrences, mois_consecutifs) VALUES ('Mensuel', 12, 1)")
    conn.execute("INSERT INTO rapprochements (compte, solde_depart) VALUES ('Compte courant', 80000)")
    conn.execute("INSERT INTO operations (date, type, libelle, montant, compte) VALUES"
                 " ('2026-03-03', 'Dépense', 'X', 40000, 'Compte courant'), ('2026-09-10', 'Revenu', 'X', 10000, 'Compte courant')")
    conn.execute("INSERT INTO revenus (libelle, montant, periodicite, jour) VALUES ('Salaire Exemple', 245000, 'Mensuel', 28)")
    conn.execute("INSERT INTO charges (libelle, montant, periodicite, jour) VALUES ('Loyer Exemple', 70000, 'Mensuel', 15)")
    conn.execute("INSERT INTO categories (nom, type, budget_variable, ordre) VALUES ('Courses', 'Dépense', 1, 1)")
    prevision.regler_poste(conn, None, 2026, "budget", "Courses", 30000)
    f = fenetre(conn, 2027, 1, "Compte courant", date(2026, 9, 12))
    assert [m["cle"] for m in f["mois"]][:2] == ["2026-02", "2026-03"] and f["mois"][-1]["cle"] == "2027-01"
    assert [m["prevu"] for m in f["mois"]] == [False] * 8 + [True] * 4
    octo = f["mois"][8]
    assert (octo["revenus"], octo["depenses"], octo["solde"]) == (245000, 100000, 145000)
    assert f["mois"][7]["solde_compte_projete"] == 195000 and octo["solde_compte"] == 340000
    assert (f["precedent"], f["suivant"]) == (True, True)
    assert fenetre(conn, 2026, 3, "Compte courant", date(2026, 9, 12))["precedent"] is False   # le journal commence en mars
    assert fenetre(conn, 2027, 9, "Compte courant", date(2026, 9, 12))["suivant"] is False
    # Le même mois un an plus tôt, pour une courbe grise : rien avant le début du journal.
    assert (f["mois"][-1]["solde_an_dernier"], f["mois"][-1]["solde_compte_an_dernier"]) == (None, None)
    mars = fenetre(conn, 2027, 3, "Compte courant", date(2026, 9, 12))["mois"][-1]
    assert (mars["solde_an_dernier"], mars["solde_compte_an_dernier"]) == (-40000, 40000)
