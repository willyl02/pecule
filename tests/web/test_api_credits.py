"""API des crédits (0.11.0). Données inventées."""
ECRIRE = {"X-Pecule": "1"}


def test_api_credits(client, deux_personnes, base):
    r = client.post("/api/credits", json={"nom": "Prêt Exemple", "famille": "immobilier", "restant_du": 120000,
                                          "mensualite": 10000, "taux": 0.0, "jour": 5,
                                          "details": [["Type", "Exemple"]]}, headers=ECRIRE)
    assert r.status_code == 200, r.text
    id = r.json()["id"]
    d = client.get("/api/credits").json()
    assert d["totaux"]["restant"] == 120000 and d["familles"][0]["credits"][0]["details"] == [["Type", "Exemple"]]
    assert client.post(f"/api/credits/{id}/libelle", json={"libelle_bancaire": "PRET 1"}, headers=ECRIRE).status_code == 200
    assert client.get("/api/credits").json()["familles"][0]["credits"][0]["libelle_bancaire"] == "PRET 1"
    r = client.put(f"/api/credits/{id}", json={"nom": "Prêt Exemple", "famille": "auto"}, headers=ECRIRE)
    assert r.status_code == 400 and "type de crédit" in r.json()["detail"]
    r = client.post("/api/credits/importer", json={"credits": [{"nom": "Prêt Exemple", "famille": "immobilier",
                                                                 "restant_du": 1000}]}, headers=ECRIRE)
    assert r.json() == {"crees": 0, "modifies": 1}
    assert client.delete(f"/api/credits/{id}", headers=ECRIRE).status_code == 200
    assert client.get("/api/credits").json()["totaux"]["nombre"] == 0
