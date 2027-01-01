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


def test_api_c_est_voulu_et_reafficher(client, deux_personnes, periodicites):
    ids = [client.post("/api/charges", json={"libelle": "Box internet", "montant": 2999, "periodicite": "Mensuel"},
                       headers=ECRIRE).json()["id"] for _ in range(2)]
    assert client.get("/api/charges").json()[0]["alertes"][0]["verdict"] == "Doublon"
    assert client.post(f"/api/charges/{ids[0]}/voulu", headers=ECRIRE).status_code == 200
    assert all(l["alertes"] == [] for l in client.get("/api/charges").json())
    assert client.post("/api/charges/doublons/reafficher", headers=ECRIRE).json() == {"charges": 1}
    assert client.get("/api/charges").json()[1]["alertes"][0]["autre_id"] == ids[0]


def test_api_mettre_en_pause_puis_reactiver(client, deux_personnes, periodicites):
    i = client.post("/api/charges", json={"libelle": "Abonnement exemple", "montant": 1000, "periodicite": "Mensuel"},
                    headers=ECRIRE).json()["id"]
    assert client.post(f"/api/charges/{i}/pause", json={"pause": True}, headers=ECRIRE).status_code == 200
    assert client.get("/api/charges").json()[0]["suspendue_le"]
    assert client.get("/api/charges/synthese", params={"annee": 2026}).json()["total_annuel"] == 0
    assert client.post(f"/api/charges/{i}/pause", json={"pause": False}, headers=ECRIRE).status_code == 200
    assert client.get("/api/charges").json()[0]["suspendue_le"] is None
    assert client.post(f"/api/charges/{i}/pause", json={"pause": True}).status_code == 403   # sans X-Pecule
    assert client.post("/api/charges/999/pause", json={"pause": True}, headers=ECRIRE).status_code == 400


def test_api_plan_puis_appliquer(client, deux_personnes, periodicites, base):
    for jour in ("2026-01-08", "2026-02-08", "2026-03-08"):
        base.execute("INSERT INTO operations (date, type, categorie, libelle, montant) VALUES"
                     " (?, 'Dépense', 'Télécom', 'BOX EXEMPLE', 2999)", (jour,))
    plan = client.get("/api/charges/recurrences").json()
    assert [x["groupe"]["libelle"] for x in plan["a_creer"]] == ["BOX EXEMPLE"]
    r = client.post("/api/charges/recurrences", json={"libelles": ["BOX EXEMPLE"]}, headers=ECRIRE).json()
    assert r == {"mis_a_jour": 0, "crees": 1, "ignorees": 0}
    assert client.get("/api/charges").json()[0]["libelle"] == "Box Exemple"


def test_api_ajouter_et_lister_les_echelonnes(client, deux_personnes):
    corps = {"marchand": "Magasin Exemple", "montant_total": 10000, "echeances": 3, "premiere_echeance": "2026-01-10",
             "categorie": "Équipement", "sous_categorie": "", "paye_via": "Compte courant"}
    i = client.post("/api/echelonnes", json=corps, headers=ECRIRE).json()["id"]
    r = client.get("/api/echelonnes").json()
    assert r["plans"][0]["id"] == i and r["plans"][0]["montant_echeance"] == 3333
    a = client.get("/api/echelonnes/apercu", params={"montant_total": 10000, "echeances": 3,
                                                     "premiere": "2026-11-20"}).json()
    assert a == {"montant_echeance": 3333, "premiere": 3334, "derniere": "2027-01-20"}
    r = client.post("/api/echelonnes", json={**corps, "echeances": 30}, headers=ECRIRE)
    assert r.status_code == 400 and r.json()["detail"] == "Le nombre d'échéances va de 2 à 24."
    assert client.put(f"/api/echelonnes/{i}", json={"marchand": "Autre"}, headers=ECRIRE).status_code == 200
    assert client.delete(f"/api/echelonnes/{i}", headers=ECRIRE).status_code == 200
    assert client.get("/api/echelonnes").json()["plans"] == []


def test_calendrier_api(client, deux_personnes, periodicites):
    client.post("/api/charges", json={"libelle": "Loyer", "categorie": "Logement", "montant": 70000,
                                      "periodicite": "Mensuel", "jour": 15}, headers=ECRIRE)
    r = client.get("/api/charges/calendrier", params={"mois": "2026-03"})
    assert r.status_code == 200
    m = r.json()
    assert {"mois", "precedent", "suivant", "premier_jour", "jours", "sorties", "entrees", "plus_charge", "sans_jour",
            "frontiere", "en_cours"} <= set(m)
    assert m["mois"] == "2026-03" and m["sorties"] == 70000
    assert client.get("/api/charges/calendrier").status_code == 200


@pytest.mark.parametrize("mois", ["2026-13", "mars", "2026-3"])
def test_calendrier_mois_invalide_400(client, deux_personnes, mois):
    r = client.get("/api/charges/calendrier", params={"mois": mois})
    assert r.status_code == 400 and r.json()["detail"] == "Mois invalide : AAAA-MM."


def test_api_revenu_irregulier_mois_et_reel(client, deux_personnes, periodicites, base):
    corps = {"libelle": "Salaire A", "categorie": "Salaires", "montant": 200000, "periodicite": "Mensuel", "jour": 28,
             "variable": True, "libelle_bancaire": "EMPLOYEUR EXEMPLE"}
    i = client.post("/api/revenus", json=corps, headers=ECRIRE).json()["id"]
    montants = [None] * 11 + [410000]
    assert client.put(f"/api/revenus/{i}/mois", json={"annee": 2026, "montants": montants},
                      headers=ECRIRE).status_code == 200
    assert client.get(f"/api/revenus/{i}/mois", params={"annee": 2026}).json()["montants"] == montants
    ligne = client.get("/api/revenus", params={"annee": 2026}).json()[0]
    assert ligne["variable"] is True and ligne["cout_annuel"] == 11 * 200000 + 410000
    r = client.put(f"/api/revenus/{i}/mois", json={"annee": 2026, "montants": [1]}, headers=ECRIRE)
    assert r.status_code == 400 and "douze" in r.json()["detail"]
    assert client.put(f"/api/revenus/{i}/mois", json={"annee": 2026, "montants": montants}).status_code == 403
    base.execute("INSERT INTO operations (date, type, libelle, montant) VALUES"
                 " ('2020-03-27', 'Revenu', 'VIR EMPLOYEUR EXEMPLE', 205000)")
    reel = client.get(f"/api/revenus/{i}/reel", params={"annee": 2020}).json()
    assert reel["montants"][2] == 205000 and reel["operations"] == 1
    assert client.get("/api/revenus/999/reel", params={"annee": 2020}).status_code == 400


def test_api_taux_de_charges_fixes(client, deux_personnes, periodicites):
    client.post("/api/charges", json={"libelle": "Loyer", "categorie": "Logement", "montant": 70000,
                                      "periodicite": "Mensuel", "jour": 15}, headers=ECRIRE)
    client.post("/api/revenus", json={"libelle": "Salaire", "montant": 200000, "periodicite": "Mensuel"}, headers=ECRIRE)
    t = client.get("/api/charges/taux").json()
    assert (t["charges"], t["revenus"], t["taux"], t["niveau"]) == (70000, 200000, 0.35, "ok")
    assert t["postes"] == [{"groupe": "Logement", "mensuel": 70000, "nombre": 1}]
    assert client.get("/api/charges/taux", params={"revenus": "moyenne"}).json()["revenus_mode"] == "moyenne"
    r = client.get("/api/charges/taux", params={"revenus": "au hasard"})
    assert r.status_code == 400 and "mediane" in r.json()["detail"]
