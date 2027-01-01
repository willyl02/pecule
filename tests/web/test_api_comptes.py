"""API de la page Comptes et des virements."""
ECRIRE = {"X-Pecule": "1"}


def test_comptes_et_virements(client, deux_personnes, base):
    for nom in ("Compte Un", "Compte Deux"):
        r = client.post("/api/comptes", headers=ECRIRE, json={"id": None, "nom": nom, "nature": "courant", "decouvert": 0,
                                                             "numero_compte": None, "numero_carte": None})
        assert r.status_code == 200
    un, deux = [c["id"] for c in client.get("/api/mes-comptes/liste").json()]
    assert client.put(f"/api/mes-comptes/{un}/solde", headers=ECRIRE, json={"date": "2026-03-10", "solde": 100000}).status_code == 200
    r = client.post("/api/virements", headers=ECRIRE, json={"de": f"compte:{un}", "vers": f"compte:{deux}", "montant": 2500,
                                                           "date": "2026-03-10", "note": "Essai"})
    id = r.json()["id"]
    vue = client.get("/api/mes-comptes").json()
    assert vue["comptes"][0]["attendu"] == -2500 and vue["virements"][0]["note"] == "Essai" and len(vue["bouts"]) == 2
    base.execute("INSERT INTO operations (date, type, libelle, montant, compte) VALUES ('2026-03-11', 'Dépense', 'EXEMPLE', 2500, 'Compte Un')")
    base.commit()
    op = client.get("/api/virements").json()[0]["cotes"][0]["propositions"][0]["id"]
    assert client.post(f"/api/virements/{id}/operation", headers=ECRIRE, json={"cote": "depart", "operation_id": op}).status_code == 200
    assert client.get("/api/virements").json()[0]["statut"] == "retrouvé"
    assert client.delete(f"/api/virements/{id}/operation/depart", headers=ECRIRE).status_code == 200
    assert client.get(f"/api/mes-comptes/{un}").json()["virements"][0]["statut"] == "attendu"
    assert client.delete(f"/api/virements/{id}", headers=ECRIRE).status_code == 200
    assert client.get("/api/virements").json() == []
    assert client.post("/api/virements", headers=ECRIRE, json={"de": "x", "vers": "y", "montant": 1, "date": "2026-03-10"}).status_code == 400
