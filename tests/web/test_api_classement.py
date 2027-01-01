ECRIRE = {"X-Pecule": "1"}


def _op(base, libelle, montant):
    base.execute("INSERT INTO operations (date, type, libelle, montant) VALUES ('2026-02-03', 'Dépense', ?, ?)",
                 (libelle, montant))


def test_api_reclasser_apercu_puis_appliquer(client, deux_personnes, base):
    _op(base, "CB CAFE EXEMPLE", 350)
    _op(base, "CB CAFE EXEMPLE", 450)
    demande = {"mode": "libelle", "texte": "cafe exemple"}
    assert client.post("/api/reclasser/apercu", json=demande, headers=ECRIRE).json() == {"lignes": 2, "montant": 800}
    r = client.post("/api/reclasser", json={**demande, "nouvelle_categorie": "Sorties", "nouvelle_sous_categorie": "Café",
                                            "creer_regle": True}, headers=ECRIRE)
    assert r.status_code == 200 and r.json()["lignes"] == 2
    assert client.get("/api/regles").json()[0]["mot_cle"] == "CAFE EXEMPLE"
    assert client.post("/api/reclasser/apercu", json=demande, headers=ECRIRE).json()["lignes"] == 2


def test_api_regles_correspondances_rejouer_et_essai(client, deux_personnes, base):
    _op(base, "CB BOULANGERIE", 120)
    r = client.post("/api/regles", json={"mot_cle": "boulangerie", "categorie": "Courses", "sous_categorie": "Pain"},
                    headers=ECRIRE)
    regle = r.json()["id"]
    c = client.post("/api/correspondances", json={"cat_banque": "Santé", "sc_banque": "", "categorie": "Santé",
                                                  "sous_categorie": "Divers"}, headers=ECRIRE).json()["id"]
    assert client.get("/api/correspondances").json()[0]["id"] == c
    essai = client.get("/api/classer", params={"libelle": "PHARMACIE", "cat_banque": "SANTE", "sc_banque": ""}).json()
    assert essai == {"categorie": "À classer", "sous_categorie": "À classer", "par": "aucune", "mot_cle": None}
    essai = client.get("/api/classer", params={"libelle": "x boulangerie"}).json()
    assert essai == {"categorie": "Courses", "sous_categorie": "Pain", "par": "règle", "mot_cle": "BOULANGERIE"}
    assert client.post("/api/rejouer", json={"portee": "a_classer"}, headers=ECRIRE).json() == {"lignes": 1}
    assert client.post("/api/rejouer", json={"portee": "tout"}, headers=ECRIRE).status_code == 422
    assert client.delete(f"/api/regles/{regle}", headers=ECRIRE).status_code == 200
    assert client.delete(f"/api/correspondances/{c}", headers=ECRIRE).status_code == 200


def test_classer_une_operation_a_la_fois_puis_annuler(client, base, deux_personnes):
    base.execute("INSERT INTO categories (nom, type, ordre) VALUES ('Courses', 'Dépense', 1)")
    op = base.execute("INSERT INTO operations (date, type, categorie, sous_categorie, libelle, montant) VALUES"
                      " ('2026-11-03', 'Dépense', 'À classer', 'À classer', 'CB FABRIQUE EXEMPLE', 1200)").lastrowid
    assert client.get("/api/moi").json()["a_classer"] == 1
    d = client.get("/api/a-classer").json()
    assert d["total"] == 1 and d["lignes"][0]["mot_cle"] == "FABRIQUE EXEMPLE"
    r = client.post(f"/api/a-classer/{op}", json={"categorie": "Courses", "retenir": True}, headers=ECRIRE)
    assert r.status_code == 200 and r.json()["ids"] == [op] and r.json()["regle_id"]
    assert client.get("/api/moi").json()["a_classer"] == 0
    r = client.post("/api/a-classer/annuler", json={"ids": [op], "regle_id": r.json()["regle_id"]}, headers=ECRIRE)
    assert r.json() == {"restent": 1} and client.get("/api/regles").json() == []
    assert client.post(f"/api/a-classer/{op}", json={"categorie": ""}, headers=ECRIRE).status_code == 400


def test_le_salaire_pour_le_temps_de_travail(client, deux_personnes):
    def regler(valeur):
        return client.post("/api/preferences", json={"cle": "temps_travail", "valeur": valeur}, headers=ECRIRE)
    assert regler('{"salaire": 200000, "heures": 35}').status_code == 200
    assert client.get("/api/moi").json()["preferences"]["temps_travail"] == '{"salaire":200000,"heures":35}'
    assert regler('{"salaire": -1, "heures": 35}').status_code == 400
    assert regler(None).status_code == 200 and "temps_travail" not in client.get("/api/moi").json()["preferences"]
