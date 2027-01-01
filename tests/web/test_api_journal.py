ECRIRE = {"X-Pecule": "1"}


def _ops(base, n):
    for i in range(n):
        base.execute("INSERT INTO operations (date, type, libelle, montant) VALUES (?, 'Dépense', ?, ?)",
                     (f"2026-01-{i + 1:02d}", f"CB CAFE {i + 1}", 100 + i))


def test_api_journal_pagination(client, deux_personnes, base):
    _ops(base, 12)
    r = client.get("/api/operations", params={"annee": 2026, "texte": "café", "page": 2, "par_page": 5}).json()
    assert r["total"] == 12 and [l["libelle"] for l in r["lignes"]] == [f"CB CAFE {i}" for i in range(7, 2, -1)]
    assert r["depenses"] == sum(100 + i for i in range(12)) and r["revenus"] == 0
    assert client.get("/api/operations", params={"a_classer": "true", "par_page": 1}).json()["total"] == 12
    assert client.get("/api/operations", params={"par_page": 0}).status_code == 422
    assert client.get("/api/operations", params={"tri": "x"}).status_code == 400


def test_api_pointer(client, deux_personnes, base):
    _ops(base, 3)
    r = client.post("/api/operations/pointer", json={"ids": [1, 2], "pointee": True}, headers=ECRIRE)
    assert r.json() == {"lignes": 2}
    assert client.get("/api/operations", params={"pointee": "true"}).json()["total"] == 2


def test_api_ajouter_modifier_supprimer_et_etat(client, deux_personnes):
    assert client.get("/api/journal/etat").json()["derniere_date"] is None
    op = client.post("/api/operations", json={"date": "2026-02-03", "type": "Dépense", "libelle": "ESPECES MARCHE",
                                              "montant": 1500, "compte": "Espèces"}, headers=ECRIRE).json()["id"]
    r = client.patch(f"/api/operations/{op}", json={"categorie": "Courses", "sous_categorie": "Marché"}, headers=ECRIRE)
    assert r.status_code == 200 and r.json()["classee_main"] is True
    assert client.patch(f"/api/operations/{op}", json={"pointee": True}, headers=ECRIRE).status_code == 400
    etat = client.get("/api/journal/etat").json()
    assert etat["derniere_date"] == "2026-02-03" and 2026 in etat["annees"]
    assert client.get("/api/moi").json()["journal_a_jour"] == "2026-02-03"
    assert client.delete(f"/api/operations/{op}", headers=ECRIRE).status_code == 200
    assert client.get("/api/operations").json()["total"] == 0


def test_tout_pointer_ne_touche_que_la_selection(client, deux_personnes, base):
    base.execute("DELETE FROM operations")
    base.executemany("INSERT INTO operations (date, type, libelle, montant, compte, pointee) VALUES (?, 'Dépense', ?, 100, 'Compte courant', ?)",
                     [("2026-01-01", "MARCHE A", 0), ("2026-02-01", "MARCHE B", 0), ("2026-02-02", "MARCHE C", 1), ("2026-02-03", "AUTRE", 0), ("2025-02-01", "MARCHE D", 0)])
    filtre = {"annee": 2026, "texte": "marche"}
    assert client.get("/api/operations", params={**filtre, "par_page": 1}).json()["a_pointer"] == 2
    assert client.post("/api/operations/tout-pointer", params=filtre).status_code == 403            # sans X-Pecule
    assert client.post("/api/operations/tout-pointer", params=filtre, headers=ECRIRE).json() == {"lignes": 2}
    assert [r[0] for r in base.execute("SELECT libelle FROM operations WHERE pointee = 0 ORDER BY id")] == ["AUTRE", "MARCHE D"]
    assert client.get("/api/operations").json()["a_pointer"] == 2
