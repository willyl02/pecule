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
