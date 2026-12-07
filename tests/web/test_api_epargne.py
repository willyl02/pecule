"""API de la page Épargne : le calcul de l'année, les livrets et leurs soldes."""
import pytest

from pecule import referentiels

ECRIRE = {"X-Pecule": "1"}
CAT = "Épargne & placements"


@pytest.fixture
def couples(base):
    cat = referentiels.enregistrer_categorie(base, None, id=None, nom=CAT, type="Revenu / Dépense", nature="Épargne",
                                             budget_variable=False)
    for nom in ("Livret A", "Livret B"):
        referentiels.enregistrer_sous_categorie(base, None, id=None, categorie_id=cat, nom=nom)
    autre = referentiels.enregistrer_categorie(base, None, id=None, nom="Courses", type="Dépense", nature="Besoin",
                                               budget_variable=True)
    referentiels.enregistrer_sous_categorie(base, None, id=None, categorie_id=autre, nom="Marché")
    return base


def test_api_livret_cycle_complet(client, deux_personnes, couples):
    r = client.get("/api/epargne", params={"annee": 2026}).json()
    assert r["livrets"] == [] and r["sous_categories_epargne"] == [
        {"categorie": CAT, "sous_categorie": "Livret A"}, {"categorie": CAT, "sous_categorie": "Livret B"}]
    corps = {"titulaire": "Personne A", "categorie": CAT, "sous_categorie": "Livret A"}
    id = client.post("/api/livrets", json=corps, headers=ECRIRE).json()["id"]
    r = client.put(f"/api/livrets/{id}/soldes", json={"annee": 2026, "solde_debut": 100000, "solde_releve": 101000},
                   headers=ECRIRE)
    assert r.status_code == 200
    [l] = client.get("/api/epargne", params={"annee": 2026}).json()["livrets"]
    assert (l["solde_debut"], l["solde_releve"], l["origine_debut"]) == (100000, 101000, "saisi")
    r = client.put(f"/api/livrets/{id}", json={**corps, "titulaire": "Personne B"}, headers=ECRIRE)
    assert r.status_code == 200
    assert client.get("/api/epargne", params={"annee": 2026}).json()["livrets"][0]["titulaire"] == "Personne B"
    assert client.delete(f"/api/livrets/{id}", headers=ECRIRE).status_code == 200
    assert client.get("/api/epargne", params={"annee": 2026}).json()["livrets"] == []


def test_api_livret_couple_inconnu_400(client, deux_personnes, couples):
    r = client.post("/api/livrets", json={"titulaire": "Personne A", "categorie": CAT, "sous_categorie": "Plan"},
                    headers=ECRIRE)
    assert r.status_code == 400 and "n'existe pas" in r.json()["detail"]


def test_api_soldes_negatifs_400(client, deux_personnes, couples):
    id = client.post("/api/livrets", json={"titulaire": "Personne A", "categorie": CAT, "sous_categorie": "Livret A"},
                     headers=ECRIRE).json()["id"]
    r = client.put(f"/api/livrets/{id}/soldes", json={"annee": 2026, "solde_debut": -5, "solde_releve": None},
                   headers=ECRIRE)
    assert r.status_code == 400 and "négatif" in r.json()["detail"]


def test_api_solde_a_date(client, deux_personnes, couples):
    id = client.post("/api/livrets", json={"titulaire": "Personne A", "categorie": CAT,
                                           "sous_categorie": "Livret A"}, headers=ECRIRE).json()["id"]
    r = client.put(f"/api/livrets/{id}/solde-a-date", json={"date": "2026-12-10", "solde": 523000}, headers=ECRIRE)
    assert r.status_code == 200
    [x] = client.get("/api/epargne?annee=2026").json()["livrets"]
    assert (x["solde_debut"], x["origine_debut"]) == (523000, "déduit du 10/12")
    assert client.put(f"/api/livrets/{id}/solde-a-date", json={"date": "2026-12-10", "solde": -1},
                      headers=ECRIRE).status_code == 400
    client.put(f"/api/livrets/{id}/solde-a-date", json={"date": "2026-12-10", "solde": None}, headers=ECRIRE)
    assert client.get("/api/epargne?annee=2026").json()["livrets"][0]["soldes_a_date"] == []
