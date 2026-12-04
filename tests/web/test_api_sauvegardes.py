ECRIRE = {"X-Pecule": "1"}


def test_api_restaurer(client, deux_personnes, base, tmp_path):
    base.execute("INSERT INTO meta (cle, valeur) VALUES ('dossier_sauvegardes', ?)", (str(tmp_path / "s"),))
    base.execute("INSERT INTO operations (date, type, libelle, montant) VALUES ('2026-03-02', 'Dépense', 'AVANT', 100)")
    r = client.post("/api/sauvegardes", headers=ECRIRE)
    assert r.status_code == 200
    nom = r.json()["nom"]
    base.execute("INSERT INTO operations (date, type, libelle, montant) VALUES ('2026-04-02', 'Dépense', 'APRES', 100)")
    etat = client.get("/api/sauvegardes").json()
    assert etat["conservees"] == 20 and [x["nom"] for x in etat["liste"]] == [nom]
    d = client.post("/api/sauvegardes/decrire", data={"nom": nom}, headers=ECRIRE).json()
    assert d["operations"] == 1 and d["derniere_date"] == "2026-03-02"
    r = client.post("/api/sauvegardes/restaurer", data={"nom": nom}, headers=ECRIRE)
    assert r.status_code == 200 and r.json()["operations"] == 1
    assert client.get("/api/operations").json()["total"] == 1
    # une sauvegarde envoyée depuis l'appareil
    contenu = (tmp_path / "s" / nom).read_bytes()
    d = client.post("/api/sauvegardes/decrire", files={"fichier": ("copie.db", contenu)}, headers=ECRIRE).json()
    assert d["operations"] == 1
    assert client.post("/api/sauvegardes/decrire", files={"fichier": ("x.db", b"pas une base")},
                       headers=ECRIRE).status_code == 400
    assert client.post("/api/sauvegardes/decrire", data={"nom": "../pecule.db"}, headers=ECRIRE).status_code == 400


def test_api_reglages_et_sauvegarde_impossible(client, deux_personnes, base, tmp_path):
    fichier = tmp_path / "un-fichier"
    fichier.write_text("x")
    r = client.patch("/api/sauvegardes/reglages", json={"dossier": str(fichier / "s"), "conservees": 4}, headers=ECRIRE)
    assert r.status_code == 503 and "dossier" in r.json()["detail"]
    r = client.patch("/api/sauvegardes/reglages", json={"dossier": str(tmp_path / "ok"), "conservees": 4}, headers=ECRIRE)
    assert r.status_code == 200
    assert client.get("/api/sauvegardes").json()["dossier"] == str(tmp_path / "ok")


def test_les_requetes_attendent_la_fin_d_une_restauration(client, deux_personnes):
    import threading

    from pecule import sauvegardes

    fini = threading.Event()
    with sauvegardes.VERROU:
        t = threading.Thread(target=lambda: (client.get("/api/moi"), fini.set()))
        t.start()
        assert not fini.wait(0.3)
    assert fini.wait(5)
    t.join()
