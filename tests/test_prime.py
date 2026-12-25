"""« Que faire de cette prime ? » : cagnotte, crédits, épargne, comparés avec leurs chiffres."""
from datetime import date

import pytest

from pecule import credits, epargne, prime, recurrent
from test_a_venir import _releve, qui  # noqa: F401
from test_cagnotte import SALAIRE, _prevoir

LE = date(2026, 12, 22)


def _credit(conn, qui, nom, taux, restant=500000, mensualite=20000, famille="consommation"):
    return credits.enregistrer(conn, qui, nom=nom, famille=famille, restant_du=restant, restant_au="2026-12-01",
                               mensualite=mensualite, taux=taux, prochaine_date="2027-01-05")


@pytest.fixture
def livret(conn, qui):
    conn.execute("INSERT INTO sous_categories (categorie_id, nom) SELECT id, 'Livret Exemple' FROM categories"
                 " WHERE nom = 'Livrets'")
    id = epargne.enregistrer_livret(conn, qui, id=None, titulaire="Personne A", categorie="Livrets",
                                    sous_categorie="Livret Exemple", nom="Livret Exemple", taux=0.02)
    epargne.regler_soldes(conn, qui, id, 2026, solde_debut=100000, solde_releve=None)
    return id


def test_le_credit_le_plus_cher_d_abord(conn, qui, livret):
    _credit(conn, qui, "Pas cher", 0.01)
    _credit(conn, qui, "Cher", 0.09)
    d = prime.comparer(conn, 100000, LE)
    cher, pas_cher = d["credits"]
    assert cher["nom"] == "Cher" and cher["interessant"] and not pas_cher["interessant"]
    assert cher["economie_interets"] > cher["sur_livret"] > 0 and cher["mois_gagnes"] > 0
    assert d["epargne"]["nom"] == "Livret Exemple" and d["epargne"]["interets_un_an"] == 2000
    assert [(x["genre"], x["nom"], x["montant"]) for x in d["conseil"]] == [("credit", "Cher", 100000)]


def test_la_cagnotte_passe_avant(conn, qui, livret):
    _prevoir(conn, "Révision Exemple", 60000, 1)
    _credit(conn, qui, "Cher", 0.09, restant=30000)
    d = prime.comparer(conn, 100000, LE)
    assert d["cagnotte"]["manque"] == 60000
    assert [(x["genre"], x["montant"]) for x in d["conseil"]] == [
        ("cagnotte", 60000), ("credit", 30000), ("epargne", 10000)]              # le crédit est soldé, le reste au livret


def test_indemnites_au_plus(conn, qui, livret):
    _credit(conn, qui, "Maison", 0.03, restant=20000000, mensualite=120000, famille="immobilier")
    _credit(conn, qui, "Perso", 0.05, restant=2000000, mensualite=40000)
    _credit(conn, qui, "Réserve", 0.15, restant=2000000, mensualite=40000, famille="renouvelable")
    d = {c["nom"]: c for c in prime.comparer(conn, 1200000, LE)["credits"]}
    assert d["Maison"]["indemnite_max"] == 18000                     # six mois d'intérêts sur 12 000 € à 3 %
    assert d["Perso"]["indemnite_max"] == 12000 and d["Réserve"]["indemnite_max"] == 0
    assert {c["nom"]: c for c in prime.comparer(conn, 900000, LE)["credits"]}["Perso"]["indemnite_max"] == 0


def test_le_taeg_quand_le_taux_manque(conn, qui, livret):
    credits.enregistrer(conn, qui, nom="Auto", famille="auto", restant_du=500000, restant_au="2026-12-01",
                        mensualite=20000, taeg=0.07, prochaine_date="2027-01-05")
    [auto] = prime.comparer(conn, 100000, LE)["credits"]
    assert auto["taux"] == 0.07 and auto["interessant"]


def test_une_prime_a_venir(conn, qui, livret):
    """La prime de mai garde ce qui tombe après elle, et rembourse en mai, pas aujourd'hui."""
    _releve(conn, "2026-12-21")
    _prevoir(conn, "Révision Exemple", 60000, 1)
    _prevoir(conn, "Vacances Exemple", 40000, 10)
    _credit(conn, qui, "Cher", 0.09, restant=300000)
    id = recurrent.enregistrer(conn, qui, "revenus", id=None, champs=SALAIRE)
    recurrent.enregistrer_mois(conn, qui, id, 2026, [None] * 4 + [350000] + [None] * 6 + [300000])
    aujourdhui, mai = prime.comparer(conn, 150000, LE), prime.comparer(conn, 150000, LE, "2027-05")
    assert aujourdhui["mois"] is None and mai["mois"] == "2027-05"
    assert mai["conseil"][0] == {"genre": "cagnotte", "id": None, "nom": "Cagnotte des dépenses prévues",
                                 "montant": 40000}
    # le solde de mai : cinq mensualités de moins, à l'euro près celui de l'échéancier du crédit
    [fiche] = credits.calculer(conn, LE)["credits"]
    prevu = credits.simuler_anticipe(conn, fiche["id"], montant=1, date="2027-05-28", aujourdhui=LE)["restant_alors"]
    assert mai["credits"][0]["restant"] == prevu < 300000 - 4 * 20000
    assert mai["credits"][0]["restant_aujourdhui"] == aujourdhui["credits"][0]["restant"] == 300000
    solde = next(x for x in prime.comparer(conn, 900000, LE, "2027-05")["conseil"] if x["genre"] == "credit")
    assert solde["montant"] == prevu                                 # solder en mai ne demande que ce qu'il en restera
    assert mai["credits"][0]["economie_interets"] < aujourdhui["credits"][0]["economie_interets"]


def test_sans_credit_ni_livret(conn, qui):
    d = prime.comparer(conn, 50000, LE)
    assert d["credits"] == [] and d["epargne"] is None
    assert [(x["genre"], x["montant"]) for x in d["conseil"]] == [("epargne", 50000)]
    with pytest.raises(ValueError):
        prime.comparer(conn, 0, LE)
