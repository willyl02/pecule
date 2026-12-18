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


def test_api_livret_type_taux_et_titulaires(client, deux_personnes, couples):
    corps = {"titulaire": "Enfant Exemple", "categorie": CAT, "sous_categorie": "Livret A", "type": "Livret enfant",
             "taux": 0.035}
    assert client.post("/api/livrets", json=corps, headers=ECRIRE).status_code == 200
    r = client.get("/api/epargne", params={"annee": 2026}).json()
    [l] = r["livrets"]
    assert (l["type"], l["taux_propre"]) == ("Livret enfant", 0.035)
    assert r["titulaires_connus"] == ["Enfant Exemple", "Personne A", "Personne B"]
    assert r["types"][0] == "Livret A"
    r = client.post("/api/livrets", json={**corps, "sous_categorie": "Livret B", "type": "Inventé"}, headers=ECRIRE)
    assert r.status_code == 400 and "Type de livret inconnu" in r.json()["detail"]


def test_api_livret_nom_et_nouvelle_sous_categorie(client, deux_personnes, couples):
    corps = {"titulaire": "Enfant Exemple", "categorie": CAT, "sous_categorie": "Livret A Enfant", "type": "Livret A",
             "nom": "Livret Exemple", "nouvelle_sous_categorie": True}
    assert client.post("/api/livrets", json=corps, headers=ECRIRE).status_code == 200
    r = client.get("/api/epargne", params={"annee": 2026}).json()
    assert r["livrets"][0]["nom"] == "Livret Exemple"
    assert {"categorie": CAT, "sous_categorie": "Livret A Enfant"} in r["sous_categories_epargne"]
    assert r["categories_epargne"] == [CAT]
    r = client.post("/api/livrets", json=corps, headers=ECRIRE)
    assert r.status_code == 400 and "existe déjà" in r.json()["detail"]


def test_api_livret_plafond(client, deux_personnes, couples):
    corps = {"titulaire": "Personne A", "categorie": CAT, "sous_categorie": "Livret A", "plafond": 1000000}
    assert client.post("/api/livrets", json=corps, headers=ECRIRE).status_code == 200
    r = client.get("/api/epargne", params={"annee": 2026}).json()
    assert (r["livrets"][0]["plafond"], r["livrets"][0]["reste_plafond"]) == (1000000, 1000000)
    assert r["plafonds_usuels"]["Livret A"] == 2295000


def test_api_liste_et_tableau_d_un_livret(client, deux_personnes, couples):
    corps = {"titulaire": "Personne A", "categorie": CAT, "sous_categorie": "Livret A", "nom": "Livret Exemple"}
    id = client.post("/api/livrets", json=corps, headers=ECRIRE).json()["id"]
    assert client.get("/api/livrets").json() == [
        {"id": id, "nom": "Livret Exemple", "titulaire": "Personne A", "type": None}]
    t = client.get(f"/api/livrets/{id}/tableau", params={"annee": 2026, "versement": 5000}).json()
    assert t["livret"]["nom"] == "Livret Exemple" and t["versement_mensuel"] == 5000 and len(t["projection"]) == 10
    r = client.get("/api/livrets/999/tableau", params={"annee": 2026})
    assert r.status_code == 400 and "n'existe plus" in r.json()["detail"]


# --- les projets d'épargne (lot 10) ---------------------------------------------------------------------------------

def test_api_projets(client, deux_personnes, base):
    r = client.post("/api/projets", json={"nom": "Voiture Exemple", "cible": 800000, "echeance": "2099-06",
                                          "mis_de_cote": 200000}, headers=ECRIRE)
    assert r.status_code == 200
    a = r.json()["id"]
    b = client.post("/api/projets", json={"nom": "Vacances Exemple", "cible": 100000}, headers=ECRIRE).json()["id"]
    d = client.get("/api/projets").json()
    assert [p["nom"] for p in d["projets"]] == ["Voiture Exemple", "Vacances Exemple"]
    assert d["projets"][0]["reste"] == 600000 and d["totaux"]["cible"] == 900000 and d["livrets"] == []
    assert client.post(f"/api/projets/{b}/monter", headers=ECRIRE).status_code == 200
    assert client.get("/api/projets").json()["projets"][0]["id"] == b
    r = client.put(f"/api/projets/{a}", json={"nom": "Voiture Exemple", "cible": 0}, headers=ECRIRE)
    assert r.status_code == 400 and "montant positif" in r.json()["detail"]
    r = client.post("/api/projets", json={"nom": "voiture exemple", "cible": 1}, headers=ECRIRE)
    assert r.status_code == 400 and "existe déjà" in r.json()["detail"]
    assert client.delete(f"/api/projets/{a}", headers=ECRIRE).status_code == 200
    assert [p["id"] for p in client.get("/api/projets").json()["projets"]] == [b]
    assert base.execute("SELECT cree_par FROM projets").fetchone()[0] is not None
