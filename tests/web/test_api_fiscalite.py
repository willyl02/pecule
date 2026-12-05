"""API de la fiscalité : taxe foncière, années de déchets, avis d'impôt."""
from pecule import referentiels

ECRIRE = {"X-Pecule": "1"}


def test_taxe_fonciere_saisie_et_lecture(client, deux_personnes, base):
    corps = {"base": 200000, "taux": {"commune": 0.2, "interco": 0.05}, "avis": 51500}
    assert client.put("/api/fiscalite/taxe-fonciere/2024", json=corps, headers=ECRIRE).status_code == 200
    r = client.get("/api/fiscalite/taxe-fonciere").json()
    assert r["annees"][0]["annee"] == 2024 and r["annees"][0]["cotisations"]["commune"] == 40000
    assert client.delete("/api/fiscalite/taxe-fonciere/2024", headers=ECRIRE).status_code == 200
    assert client.get("/api/fiscalite/taxe-fonciere").json()["annees"] == []


def test_taxe_fonciere_refusee_400(client, deux_personnes):
    r = client.put("/api/fiscalite/taxe-fonciere/2024", json={"base": 1, "taux": {"region": 0.1}, "avis": None},
                   headers=ECRIRE)
    assert r.status_code == 400 and "Collectivité inconnue" in r.json()["detail"]


def test_dechets_saisie_et_simulation(client, deux_personnes, base):
    referentiels.enregistrer_hypothese(base, None, cle="dechets_tarif", libelle="Tarif", valeur=160, commentaire="")
    corps = {"tarif": 15000, "abonnement": 14000, "regularisation": None, "levees": 30}
    assert client.put("/api/fiscalite/dechets/2024", json=corps, headers=ECRIRE).status_code == 200
    r = client.get("/api/fiscalite/locale").json()
    assert r["levees"][0]["levees"] == 30 and r["simulation"]["tarif"] == 16000
    assert r["hypotheses"]["dechets_tarif"] == {"libelle": "Tarif", "valeur": 160}
    assert r["hypotheses"]["dechets_prix_levee"] == {"libelle": "Prix d'une levée supplémentaire (€)", "valeur": None}
    assert client.delete("/api/fiscalite/dechets/2024", headers=ECRIRE).status_code == 200
    assert client.get("/api/fiscalite/locale").json()["levees"] == []


def test_impot_saisie_et_lecture(client, deux_personnes):
    corps = {"revenu_imposable": 4000000, "impot_net": 240000, "bareme": 240000, "solde": -30000,
             "retenue_source": 270000, "parts": 2.5}
    assert client.put("/api/fiscalite/impot/2024", json=corps, headers=ECRIRE).status_code == 200
    [a] = client.get("/api/fiscalite/impot").json()["annees"]
    assert (a["annee"], a["statut"], a["parts"], a["bareme"]["controle"]["ok"]) == (2024, "remboursé", 2.5, True)
    assert client.delete("/api/fiscalite/impot/2024", headers=ECRIRE).status_code == 200
    assert client.get("/api/fiscalite/impot").json()["annees"] == []


def test_impot_champ_inconnu_400(client, deux_personnes):
    r = client.put("/api/fiscalite/impot/2024", json={"revenu_imposable": 1, "nom": "x"}, headers=ECRIRE)
    assert r.status_code == 400 and "Champ inconnu" in r.json()["detail"]
    r = client.put("/api/fiscalite/impot/2024", json={"revenu_imposable": "beaucoup"}, headers=ECRIRE)
    assert r.status_code == 400
