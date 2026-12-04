ECRIRE = {"X-Pecule": "1"}


def test_api_referentiels_aller_retour(client, deux_personnes):
    r = client.post("/api/categories", json={"nom": "Courses", "type": "Dépense", "nature": "Besoin",
                                             "budget_variable": True}, headers=ECRIRE)
    assert r.status_code == 200
    c = r.json()["id"]
    sc = client.post("/api/sous-categories", json={"categorie_id": c, "nom": "Épicerie"}, headers=ECRIRE).json()["id"]
    cats = client.get("/api/categories").json()
    assert cats[0]["nom"] == "Courses" and cats[0]["sous_categories"][0]["id"] == sc
    assert cats[0]["operations"] == 0
    assert client.delete(f"/api/sous-categories/{sc}", headers=ECRIRE).status_code == 200
    assert client.delete(f"/api/categories/{c}", headers=ECRIRE).status_code == 200
    assert client.get("/api/categories").json() == []

    r = client.post("/api/comptes", json={"nom": "Carte 1111", "nature": "carte", "numero_carte": "1111",
                                          "decouvert": 0}, headers=ECRIRE)
    assert r.status_code == 200
    assert client.get("/api/comptes").json()[0]["numero_carte"] == "1111"

    r = client.post("/api/periodicites", json={"nom": "Mensuel", "occurrences": 12, "premier_mois": None,
                                               "mois_consecutifs": True}, headers=ECRIRE)
    p = r.json()["id"]
    assert client.get("/api/periodicites").json()[0]["mois_consecutifs"] is True
    assert client.delete(f"/api/periodicites/{p}", headers=ECRIRE).status_code == 200

    client.post("/api/hypotheses", json={"cle": "revalorisation_bases", "libelle": "Revalorisation des bases",
                                         "valeur": 0.02, "commentaire": ""}, headers=ECRIRE)
    assert client.get("/api/hypotheses").json()[0]["valeur"] == 0.02
    assert client.delete("/api/hypotheses/revalorisation_bases", headers=ECRIRE).status_code == 200


def test_api_400_si_saisie_refusee(client, deux_personnes):
    r = client.post("/api/categories", json={"nom": "", "type": "Dépense"}, headers=ECRIRE)
    assert r.status_code == 400 and r.json()["detail"]


def test_api_409_si_en_usage(client, deux_personnes, base):
    c = client.post("/api/categories", json={"nom": "Courses", "type": "Dépense"}, headers=ECRIRE).json()["id"]
    for _ in range(3):
        base.execute("INSERT INTO operations (date, type, categorie, libelle, montant) VALUES ('2026-01-05', 'Dépense',"
                     " 'Courses', 'X', 100)")
    assert client.get("/api/categories").json()[0]["operations"] == 3
    r = client.delete(f"/api/categories/{c}", headers=ECRIRE)
    assert r.status_code == 409 and "utilisée par 3 opérations" in r.json()["detail"]
