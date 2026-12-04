"""API du récurrent : charges, revenus, contrôle doublon, récurrences détectées, échelonnés."""
import pytest

ECRIRE = {"X-Pecule": "1"}


@pytest.fixture
def periodicites(base):
    base.execute("INSERT INTO periodicites (nom, occurrences, premier_mois, mois_consecutifs) VALUES"
                 " ('Mensuel', 12, NULL, 1), ('Trimestriel', 4, 1, 0)")


@pytest.mark.parametrize("quoi", ["charges", "revenus"])
def test_api_charges_et_revenus_crud(client, deux_personnes, periodicites, quoi):
    corps = {"libelle": "Exemple", "categorie": "Logement", "montant": 9000, "periodicite": "Trimestriel", "jour": 12}
    i = client.post(f"/api/{quoi}", json=corps, headers=ECRIRE).json()["id"]
    lignes = client.get(f"/api/{quoi}").json()
    assert [(l["id"], l["cout_annuel"], l["cree_par_nom"]) for l in lignes] == [(i, 36000, "Personne A")]
    assert client.put(f"/api/{quoi}/{i}", json={"montant": 10000}, headers=ECRIRE).status_code == 200
    assert client.get(f"/api/{quoi}").json()[0]["montant"] == 10000
    r = client.put(f"/api/{quoi}/{i}", json={"jour": 40}, headers=ECRIRE)
    assert r.status_code == 400 and "jour" in r.json()["detail"]
    assert client.post(f"/api/{quoi}", json={"libelle": "X"}).status_code == 403   # sans X-Pecule
    assert client.delete(f"/api/{quoi}/{i}", headers=ECRIRE).status_code == 200
    assert client.get(f"/api/{quoi}").json() == []


def test_api_synthese_des_charges(client, deux_personnes, periodicites):
    client.post("/api/charges", json={"libelle": "Loyer", "categorie": "Logement", "montant": 70000,
                                      "periodicite": "Mensuel", "jour": 15}, headers=ECRIRE)
    s = client.get("/api/charges/synthese", params={"annee": 2026}).json()
    assert s["total_annuel"] == 840000 and s["par_categorie"] == [{"categorie": "Logement", "annuel": 840000}]
