"""Les routes des budgets du mois, de la cagnotte et de la prime."""
from test_api_epargne import ECRIRE


def test_budgets_du_mois(client, deux_personnes, base):
    base.execute("INSERT INTO categories (nom, type, nature, budget_variable, ordre) VALUES"
                 " ('Courses Exemple', 'Dépense', 'Besoin', 1, 90)")
    base.commit()
    d = client.get("/api/budgets-du-mois?mois=2026-05").json()
    assert d["mois"] == "2026-05" and "Courses Exemple" in {l["categorie"] for l in d["lignes"]}
    assert client.get("/api/budgets-du-mois?mois=mai").status_code == 400


def test_cagnotte(client, deux_personnes, base):
    assert client.put("/api/cagnotte", json={"montant": 12000}, headers=ECRIRE).status_code == 200
    assert client.get("/api/cagnotte").json()["pot"] == 12000
    assert client.put("/api/cagnotte", json={"livret_id": 999}, headers=ECRIRE).status_code == 400
    assert client.put("/api/cagnotte", json={"montant": -5}, headers=ECRIRE).status_code == 400


def test_cagnotte_reglages(client, deux_personnes, base):
    base.execute("INSERT INTO periodicites (nom, occurrences, mois_consecutifs) VALUES ('Annuel', 1, 0)")
    base.execute("INSERT INTO charges (libelle, montant, periodicite, premier_mois) VALUES ('Taxe Exemple', 12000, 'Annuel', 3)")
    base.commit()
    [f] = client.get("/api/cagnotte").json()["factures"]
    assert client.put(f"/api/cagnotte/charges/{f['id']}", json={"incluse": False}, headers=ECRIRE).status_code == 200
    r = client.post("/api/cagnotte/depenses", json={"libelle": "Cadeaux", "montant": 5000, "mois": 12}, headers=ECRIRE)
    assert [x["incluse"] for x in client.get("/api/cagnotte").json()["factures"]] == [False, True]
    assert client.delete(f"/api/cagnotte/depenses/{r.json()['id']}", headers=ECRIRE).status_code == 200
    assert client.put("/api/cagnotte/mode", json={"mode": "primes"}, headers=ECRIRE).status_code == 200
    assert client.put("/api/cagnotte/mode", json={"mode": "x"}, headers=ECRIRE).status_code == 400
    d = client.get("/api/cagnotte").json()
    assert d["mode"] == "primes" and len(d["factures"]) == 1


def test_prime(client, deux_personnes, base):
    d = client.get("/api/prime?montant=100000").json()
    assert d["montant"] == 100000 and sum(c["montant"] for c in d["conseil"]) == 100000
    assert client.get("/api/prime?montant=0").status_code == 400


def test_il_faut_etre_connecte(client):
    assert client.get("/api/cagnotte").status_code in (401, 403)
