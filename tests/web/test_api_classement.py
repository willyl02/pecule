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
