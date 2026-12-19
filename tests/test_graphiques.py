"""Graphiques : les six vues (docs/reference/analyse.md § 4). Données inventées."""
import pytest

from pecule import graphiques, referentiels


def _cat(conn, nom, genre="Dépense", nature=None):
    referentiels.enregistrer_categorie(conn, None, id=None, nom=nom, type=genre, nature=nature, budget_variable=True)


def _op(conn, jour, categorie, montant, genre="Dépense"):
    conn.execute("INSERT INTO operations (date, type, categorie, libelle, montant, compte, budget)"
                 " VALUES (?, ?, ?, 'X', ?, 'Compte', 1)", (jour, genre, categorie, montant))


@pytest.fixture
def dix(conn):
    """Dix catégories de dépense de 1 000 à 10 000 € (55 000 € en tout)."""
    _cat(conn, "Salaires", "Revenu")
    for i in range(1, 11):
        _cat(conn, f"C{i}", nature="Besoin")
        _op(conn, f"2026-{i:02d}-03", f"C{i}", i * 100000)
    return conn


def test_cascade_retombe_sur_le_solde(dix):
    _op(dix, "2026-01-27", "Salaires", 8000000, "Revenu")
    c = graphiques.vues(dix, 2026)["cascade"]
    assert [m["nom"] for m in c] == ["Revenus", *[f"C{i}" for i in range(10, 2, -1)], "Autres dépenses",
                                     "Solde de l'année"]
    assert (c[0]["debut"], c[0]["fin"]) == (0, 8000000)
    assert (c[1]["debut"], c[1]["fin"], c[1]["montant"]) == (8000000, 7000000, 1000000)
    autres, solde = c[-2], c[-1]
    assert autres["montant"] == 300000 and autres["fin"] == 2500000
    assert (solde["debut"], solde["fin"], solde["montant"]) == (0, 2500000, 2500000)


def test_cascade_en_deficit(dix):
    _op(dix, "2026-01-27", "Salaires", 1000000, "Revenu")
    c = graphiques.vues(dix, 2026)["cascade"]
    assert c[-2]["fin"] == -4500000 and (c[-1]["debut"], c[-1]["fin"]) == (0, -4500000)


def test_socle_huit_plus_lourdes(dix):
    dix.execute("INSERT INTO periodicites (nom, occurrences, mois_consecutifs) VALUES ('Mensuel', 12, 1)")
    for i in range(1, 11):
        dix.execute("INSERT INTO charges (libelle, categorie, montant, periodicite) VALUES (?, ?, ?, 'Mensuel')",
                    (f"Charge {i}", f"C{i}", i * 1000))
    v = graphiques.vues(dix, 2026)
    assert [s["categorie"] for s in v["socle"]] == [f"C{i}" for i in range(10, 2, -1)]
    assert v["socle"][0]["annuel"] == 120000
    total = sum(i * 1000 * 12 for i in range(1, 11))
    assert v["fixe_variable"][0] == {"mois": 1, "depenses": 100000, "socle": round(total / 12)}


def test_part_identifiee_par_nature(conn):
    _cat(conn, "Logement", nature="Besoin")
    _cat(conn, "Paiements non ventilés", "Revenu / Dépense")
    _op(conn, "2026-03-04", "Logement", 80000)
    _op(conn, "2026-03-05", "Paiements non ventilés", 20000)
    mars = graphiques.vues(conn, 2026)["part_identifiee"][2]
    assert mars == {"mois": 3, "depenses": 100000, "non_identifiees": 20000, "identifiees": 80000}


def test_postes_et_rythme(dix):
    divers = referentiels.enregistrer_categorie(dix, None, id=None, nom="Divers", type="Dépense", nature=None,
                                                budget_variable=True)
    for i in range(14):
        referentiels.enregistrer_sous_categorie(dix, None, id=None, categorie_id=divers, nom=f"P{i:02d}")
        dix.execute("INSERT INTO operations (date, type, categorie, sous_categorie, libelle, montant, compte, budget)"
                    " VALUES ('2026-05-05', 'Dépense', 'Divers', ?, 'X', ?, 'Compte', 1)", (f"P{i:02d}", 100 + i))
    v = graphiques.vues(dix, 2026)
    # les opérations de C1 à C10 sont « À classer » (valeur par défaut) : dix postes, puis les deux plus lourds de Divers
    assert len(v["postes"]) == 12 and v["postes"][0] == {"categorie": "C10", "sous_categorie": "À classer",
                                                         "montant": 1000000}
    assert v["postes"][10:] == [{"categorie": "Divers", "sous_categorie": "P13", "montant": 113},
                                {"categorie": "Divers", "sous_categorie": "P12", "montant": 112}]
    assert len(v["rythme"]) == 12 and v["rythme"][9] == {"mois": 10, "revenus": 0, "depenses": 1000000,
                                                         "solde_compte": None, "revenus_a_venir": 0,
                                                         "solde_compte_projete": None}


def test_vues_annee_vide(dix):
    v = graphiques.vues(dix, 2031)
    assert [m["nom"] for m in v["cascade"]] == ["Revenus", "Solde de l'année"]
    assert v["cascade"][-1]["montant"] == 0 and v["postes"] == []
    assert all(m["depenses"] == 0 and m["identifiees"] == 0 for m in v["part_identifiee"])


def test_vues_solde_jour_par_jour(dix):
    from pecule import tableau_de_bord
    compte = dix.execute("SELECT DISTINCT compte FROM operations").fetchone()[0]
    dix.execute("INSERT OR IGNORE INTO comptes (nom, nature) VALUES (?, 'courant')", (compte,))
    tableau_de_bord.enregistrer_rapprochement(dix, None, compte, 0, None)
    jours = graphiques.vues(dix, 2026)["solde_jour"]
    assert jours[0]["date"] == "2026-01-01" and jours[-1]["date"] == "2026-10-03"
    assert jours[-1]["solde"] == -5500000
