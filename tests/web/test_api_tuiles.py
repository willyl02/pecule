"""API des tuiles libres (spec lot 9 § 6.4). Données inventées."""
ECRIRE = {"X-Pecule": "1"}


def _preparer(base):
    base.execute("INSERT INTO categories (nom, type) VALUES ('Alimentation', 'Dépense')")
    base.execute("INSERT INTO operations (date, type, categorie, libelle, montant) VALUES"
                 " ('2026-01-05', 'Dépense', 'Alimentation', 'Achat Exemple', 4200)")


def test_elements(client, deux_personnes, base):
    _preparer(base)
    d = client.get("/api/tuiles/elements").json()
    assert {"nom": "Alimentation", "type": "Dépense"} in d["categories"] and len(d["ensemble"]) == 4


def test_serie(client, deux_personnes, base):
    _preparer(base)
    r = client.post("/api/tuiles/serie", json={"elements": [{"genre": "categorie", "nom": "Alimentation"}],
                                                "regroupement": "annee", "periode": "annee", "annee": 2026},
                    headers=ECRIRE)
    assert r.status_code == 200 and r.json()["series"][0]["valeurs"][0] == 4200


def test_chiffre(client, deux_personnes, base):
    _preparer(base)
    r = client.post("/api/tuiles/chiffre", json={"element": {"genre": "categorie", "nom": "Alimentation"},
                                                  "periode": "annee"}, headers=ECRIRE)
    assert r.status_code == 200 and r.json()["libelle"] == "Alimentation"


def test_element_refuse(client, deux_personnes):
    r = client.post("/api/tuiles/chiffre", json={"element": {"genre": "x"}, "periode": "mois"}, headers=ECRIRE)
    assert r.status_code == 400 and "Élément refusé" in r.text
    r = client.post("/api/tuiles/chiffre", json={"element": {"genre": "ensemble", "nom": "revenus"}, "periode": "x"},
                    headers=ECRIRE)
    assert r.status_code == 400 and "Période refusée" in r.text


def test_serie_six_elements_refusee(client, deux_personnes):
    r = client.post("/api/tuiles/serie", json={"elements": [{"genre": "ensemble", "nom": "revenus"}] * 6,
                                                "regroupement": "mois", "periode": "annee", "annee": 2026},
                    headers=ECRIRE)
    assert r.status_code == 400 and "de 1 à 5 éléments" in r.text
