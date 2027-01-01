"""Les comptes hors livrets : leur solde, ce qui est attendu, leurs mouvements."""
from datetime import date

import pytest

from pecule import mes_comptes, tableau_de_bord, virements, epargne

AUJOURDHUI = date(2026, 3, 20)


def _op(conn, jour, montant, compte="Compte courant", reglement=None):
    conn.execute("INSERT INTO operations (date, type, libelle, montant, compte, date_reglement) VALUES (?, ?, 'X EXEMPLE', ?, ?, ?)",
                 (jour, "Dépense" if montant < 0 else "Revenu", abs(montant), compte, reglement))


def test_la_liste_sans_les_livrets(conn, foyer):
    noms = [c["nom"] for c in mes_comptes.lister(conn)]
    assert "Compte courant" in noms and "Livret A" not in noms       # un ancien compte « Épargne » vide n'y est pas
    _op(conn, "2026-03-01", 100, "Livret A")
    assert "Livret A" in [c["nom"] for c in mes_comptes.lister(conn)]


def test_solde_connu_a_une_date_puis_suivi(conn, foyer):
    _op(conn, "2026-03-05", -3000)
    _op(conn, "2026-03-15", 10000)
    vue = mes_comptes.vue(conn, AUJOURDHUI)
    c = next(x for x in vue["comptes"] if x["nom"] == "Compte courant")
    assert c["solde"] is None and vue["total"] is None                # pas de solde inventé
    mes_comptes.regler_solde(conn, None, c["id"], date="2026-03-10", solde=50000)
    t = mes_comptes.tableau(conn, c["id"], AUJOURDHUI)
    assert t["compte"]["solde"] == 60000
    assert tableau_de_bord.solde_au(conn, "Compte courant", date(2026, 3, 11)) == 50000
    assert t["courbe"][-1] == {"date": "2026-03-15", "solde": 60000}
    assert [m["montant"] for m in t["mouvements"]] == [10000, 3000]
    assert conn.execute("SELECT count(*) FROM meta WHERE cle = 'compte_rapproche'").fetchone()[0] == 0


def test_les_virements_attendus_changent_le_solde_prevu(conn, foyer):
    _op(conn, "2026-03-05", -3000)
    c = mes_comptes.lister(conn)[0]
    l = epargne.enregistrer_livret(conn, None, id=None, titulaire="Personne A", categorie="Épargne", sous_categorie="Livret")
    mes_comptes.regler_solde(conn, None, c["id"], date="2026-03-20", solde=50000)
    virements.ajouter(conn, None, de=f"livret:{l}", vers=f"compte:{c['id']}", montant=7000, date="2026-03-20")
    x = mes_comptes.tableau(conn, c["id"], AUJOURDHUI)
    assert (x["compte"]["solde"], x["compte"]["attendu"], len(x["virements"])) == (50000, 7000, 1)


def test_une_carte_montre_ce_qui_reste_a_debiter(conn, foyer):
    carte = next(c for c in mes_comptes.lister(conn) if c["nature"] == "carte")
    _op(conn, "2026-02-10", -1000, carte["nom"], "2026-03-04")
    _op(conn, "2026-03-10", -2500, carte["nom"], "2026-04-04")
    x = mes_comptes.tableau(conn, carte["id"], AUJOURDHUI)
    assert x["compte"]["a_debiter"] == 2500 and x["compte"]["solde"] is None
    with pytest.raises(ValueError):
        mes_comptes.regler_solde(conn, None, carte["id"], date="2026-03-10", solde=1)


def test_soldes_refuses(conn, foyer):
    c = mes_comptes.lister(conn)[0]
    for jour, solde in (("hier", 1), ("2026-03-10", None), ("2026-03-10", True)):
        with pytest.raises(ValueError):
            mes_comptes.regler_solde(conn, None, c["id"], date=jour, solde=solde)
    with pytest.raises(ValueError):
        mes_comptes.tableau(conn, 999, AUJOURDHUI)
