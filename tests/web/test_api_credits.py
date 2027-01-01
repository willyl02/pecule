"""API des crédits (0.11.0). Données inventées."""
ECRIRE = {"X-Pecule": "1"}


def test_api_credits(client, deux_personnes, base):
    r = client.post("/api/credits", json={"nom": "Prêt Exemple", "famille": "immobilier", "restant_du": 120000,
                                          "mensualite": 10000, "taux": 0.0, "jour": 5,
                                          "details": [["Type", "Exemple"]]}, headers=ECRIRE)
    assert r.status_code == 200, r.text
    id = r.json()["id"]
    d = client.get("/api/credits").json()
    assert d["totaux"]["restant"] == 120000 and d["credits"][0]["details"] == [["Type", "Exemple"]]
    assert client.post(f"/api/credits/{id}/libelle", json={"libelle_bancaire": "PRET 1"}, headers=ECRIRE).status_code == 200
    assert client.get("/api/credits").json()["credits"][0]["libelle_bancaire"] == "PRET 1"
    r = client.put(f"/api/credits/{id}", json={"nom": "Prêt Exemple", "famille": "voiture"}, headers=ECRIRE)
    assert r.status_code == 400 and "type de crédit" in r.json()["detail"]
    r = client.post("/api/credits/importer", json={"credits": [{"nom": "Prêt Exemple", "famille": "immobilier",
                                                                 "restant_du": 1000}]}, headers=ECRIRE)
    assert r.json() == {"crees": 0, "modifies": 1}
    assert client.delete(f"/api/credits/{id}", headers=ECRIRE).status_code == 200
    assert client.get("/api/credits").json()["totaux"]["nombre"] == 0


def test_api_remboursement_anticipe(client, deux_personnes):
    i = client.post("/api/credits", json={"nom": "Prêt Exemple", "famille": "consommation", "restant_du": 120000,
                                          "restant_au": "2026-12-01", "mensualite": 10000, "prochaine_date": "2027-01-05"},
                    headers=ECRIRE).json()["id"]
    r = client.post(f"/api/credits/{i}/anticipes", json={"date": "2027-03-10", "montant": 30000, "effet": "duree"},
                    headers=ECRIRE)
    assert r.status_code == 200
    a = r.json()["id"]
    c = client.get("/api/credits").json()["credits"][0]
    assert c["anticipes"][0] | {"operation": None} == {"id": a, "date": "2027-03-10", "montant": 30000, "effet": "duree",
                                                       "surveiller": True, "operation": None, "statut": "attendu",
                                                       "a_confirmer": False}
    assert c["calcul"]["mois_restants"] < 12
    assert client.post(f"/api/credits/{i}/anticipes", json={"date": "2027-03-10", "montant": 0},
                       headers=ECRIRE).status_code == 400
    assert client.post(f"/api/credits/{i}/anticipes", json={"date": "2027-03-10", "montant": 1}).status_code == 403
    assert client.delete(f"/api/credits/anticipes/{a}", headers=ECRIRE).status_code == 200
    assert client.get("/api/credits").json()["credits"][0]["anticipes"] == []


def test_api_utiliser_une_reserve_puis_annuler(client, deux_personnes):
    i = client.post("/api/credits", json={"nom": "Réserve Exemple", "famille": "renouvelable", "plafond": 300000,
                                          "restant_du": 0, "restant_au": "2026-12-01", "mensualite": 5000, "jour": 5},
                    headers=ECRIRE).json()["id"]
    assert client.post(f"/api/credits/{i}/reserve", json={"date": "2026-12-02", "montant": 1}).status_code == 403
    r = client.post(f"/api/credits/{i}/reserve", json={"date": "2026-12-02", "montant": 1000}, headers=ECRIRE)
    assert r.status_code == 400 and "durée" in r.json()["detail"]
    r = client.post(f"/api/credits/{i}/reserve", json={"date": "2026-12-02", "montant": 60000, "duree_mois": 12},
                    headers=ECRIRE)
    assert r.status_code == 200 and r.json()["mode"] == "solde" and r.json()["mensualite"] == 5000
    c = client.get("/api/credits").json()["credits"][0]
    assert c["restant_du"] == 60000 and c["tirages"][0]["dernier"] is True
    assert client.delete(f"/api/credits/tirages/{c['tirages'][0]['id']}", headers=ECRIRE).status_code == 200
    c = client.get("/api/credits").json()["credits"][0]
    assert (c["restant_du"], c["tirages"]) == (0, [])


def test_api_simuler_un_remboursement_anticipe(client, deux_personnes):
    i = client.post("/api/credits", json={"nom": "Prêt Exemple", "famille": "consommation", "restant_du": 120000,
                                          "restant_au": "2026-12-01", "mensualite": 10000, "prochaine_date": "2027-01-05"},
                    headers=ECRIRE).json()["id"]
    r = client.get(f"/api/credits/{i}/simulation", params={"montant": 30000})
    assert r.status_code == 200 and r.json()["duree"]["mois_gagnes"] == 3
    assert client.get("/api/credits").json()["credits"][0]["anticipes"] == []       # rien d'enregistré
    r = client.get(f"/api/credits/{i}/simulation", params={"montant": 0})
    assert r.status_code == 400
    d = client.get("/api/credits").json()
    assert d["liberations"][0]["montant"] == 10000 and "taux" in d["endettement"]
