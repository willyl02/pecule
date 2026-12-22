"""API de la prévision annuelle. Années 2020 (toute réalisée) et 2099 (toute à venir) : indépendant du jour."""
ECRIRE = {"X-Pecule": "1"}


def test_api_prevision(client, deux_personnes, base):
    base.execute("INSERT INTO categories (nom, type, budget_variable) VALUES ('Alimentation', 'Dépense', 1)")
    r = client.get("/api/prevision", params={"annee": 2099}).json()
    assert len(r["mois"]) == 12 and {"lignes", "totaux", "synthese"} <= set(r)
    assert client.put("/api/prevision/reglage", json={"annee": 2099, "poste": "budget", "categorie": "Alimentation",
                                                      "valeur": 30000}, headers=ECRIRE).status_code == 200
    assert client.put("/api/prevision/saisie", json={"annee": 2099, "poste": "budget", "categorie": "Alimentation",
                                                     "mois": 3, "valeur": 45000}, headers=ECRIRE).status_code == 200
    ligne = next(x for x in client.get("/api/prevision", params={"annee": 2099}).json()["lignes"]
                 if x["categorie"] == "Alimentation")
    assert ligne["valeurs"][:3] == [30000, 30000, 45000] and ligne["saisies"][2] is True
    r = client.put("/api/prevision/mode", json={"annee": 2099, "mois": 3, "mode": "Réel"}, headers=ECRIRE)
    assert r.status_code == 200 and r.json() == {"saisies_effacees": 1}
    r = client.put("/api/prevision/saisie", json={"annee": 2020, "poste": "budget", "categorie": "Alimentation",
                                                  "mois": 3, "valeur": 1}, headers=ECRIRE)
    assert r.status_code == 400 and "en réel" in r.json()["detail"]
    r = client.put("/api/prevision/reglage", json={"annee": 2099, "poste": "charges", "categorie": "", "valeur": 1},
                   headers=ECRIRE)
    assert r.status_code == 400


def test_api_preparer_l_annee(client, deux_personnes, base):
    base.execute("INSERT INTO categories (nom, type, budget_variable) VALUES ('Alimentation', 'Dépense', 1)")
    client.put("/api/prevision/reglage", json={"annee": 2098, "poste": "budget", "categorie": "Alimentation",
                                               "valeur": 30000}, headers=ECRIRE)
    lire = lambda: client.get("/api/prevision", params={"annee": 2099}).json()["a_preparer"]
    assert lire() == {"depuis": 2098, "budgets": 1, "revenus": 0}
    r = client.post("/api/prevision/preparer", json={"annee": 2099}, headers=ECRIRE)
    assert r.json() == {"budgets": 1, "revenus": 0} and lire() is None
    assert client.post("/api/prevision/preparer", json={"annee": 99}, headers=ECRIRE).status_code == 400


def test_api_et_si(client, deux_personnes, base):
    r = client.post("/api/prevision/et-si", json={"annee": 2099, "libelle": "Prime", "montant": 50000, "du": 6},
                    headers=ECRIRE)
    assert r.status_code == 200
    h = r.json()["id"]
    e = client.get("/api/prevision", params={"annee": 2099}).json()["et_si"]
    assert e["hypotheses"][0]["effet"] == 50000 and e["prevision"]["synthese"]["ecart_fin"] == 50000
    r = client.put(f"/api/prevision/et-si/{h}", json={"annee": 2099, "libelle": "Prime", "montant": 50000, "du": 6,
                                                       "actif": False}, headers=ECRIRE)
    assert r.status_code == 200
    assert client.get("/api/prevision", params={"annee": 2099}).json()["et_si"]["prevision"] is None
    r = client.post("/api/prevision/et-si", json={"annee": 2099, "libelle": "X", "montant": 0, "du": 6}, headers=ECRIRE)
    assert r.status_code == 400 and "pas nul" in r.json()["detail"]
    assert client.delete(f"/api/prevision/et-si/{h}", headers=ECRIRE).status_code == 200
    assert client.get("/api/prevision", params={"annee": 2099}).json()["et_si"]["hypotheses"] == []
