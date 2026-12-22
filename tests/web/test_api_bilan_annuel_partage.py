"""API du bilan de l'année et du partage d'une opération."""
from test_api_epargne import ECRIRE


def _ajouter(client, **champs):
    corps = {"date": "2026-03-10", "type": "Dépense", "libelle": "SUPERMARCHE EXEMPLE", "montant": 10000,
             "categorie": "Courses", **champs}
    return client.post("/api/operations", json=corps, headers=ECRIRE).json()["id"]


def test_partage(client, deux_personnes):
    op = _ajouter(client)
    parts = [{"categorie": "Courses", "montant": 7000}, {"categorie": "Maison", "sous_categorie": "", "montant": 3000}]
    r = client.put(f"/api/operations/{op}/partage", json={"parts": parts}, headers=ECRIRE)
    assert r.status_code == 200 and [p["montant"] for p in r.json()["parts"]] == [7000, 3000]
    assert client.get(f"/api/operations/{op}/partage").json() == r.json()
    assert client.delete(f"/api/operations/{op}", headers=ECRIRE).status_code == 400
    faux = client.put(f"/api/operations/{op}/partage", json={"parts": parts[:1]}, headers=ECRIRE)
    assert faux.status_code == 400 and "deux parts" in faux.json()["detail"]
    seule = client.delete(f"/api/operations/{op}/partage", headers=ECRIRE).json()
    assert (seule["montant"], seule["partage"]) == (10000, None)
    assert client.get("/api/operations").json()["total"] == 1


def test_bilan_annuel(client, deux_personnes):
    assert client.get("/api/bilan-annuel", params={"annee": 2026}).json()["mois"] == []
    _ajouter(client)
    b = client.get("/api/bilan-annuel", params={"annee": 2026}).json()
    assert b["chiffres"]["depenses"] == 10000 and b["annees"] == [2026]
