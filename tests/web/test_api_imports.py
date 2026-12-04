from datetime import date

from pecule.demo.foyer import FoyerFictif

ECRIRE = {"X-Pecule": "1"}

def test_api_apercu_puis_import(client, deux_personnes, base, tmp_path):
    f = FoyerFictif()
    base.execute("INSERT INTO comptes (nom, nature, numero_compte) VALUES ('Compte courant', 'courant', '00000000001')")
    fichiers = f.releves(date(2026, 3, 1), date(2026, 3, 31))
    r = client.post("/api/imports/apercu", files=[("fichiers", (nom, contenu)) for nom, contenu in fichiers],
                    headers=ECRIRE)
    assert r.status_code == 200
    apercu = r.json()
    assert [x["source"] for x in apercu["fichiers"]] == ["Compte 00000000001", "Carte 1111", "Carte 2222", "PayPal"]
    assert apercu["fichiers"][0]["statut"] == "PREMIER" and apercu["fichiers"][0]["debut"] == "2026-03-01"
    assert client.get("/api/operations").json()["total"] == 0
    r = client.post(f"/api/imports/{apercu['id']}/executer", headers=ECRIRE)
    assert r.status_code == 200
    rapport = r.json()
    assert rapport["sauvegarde"].endswith("-avant-import.db") and rapport["paypal"]["appariees"] == 1
    total = sum(x["nouvelles"] for x in rapport["fichiers"] if x["genre"] != "paypal")
    assert client.get("/api/operations").json()["total"] == total
    journal = client.get("/api/imports").json()
    assert [x["source"] for x in journal][:1] == ["PayPal"] and journal[0]["personne"] == "Personne A"
    assert client.get("/api/moi").json()["journal_a_jour"] == "2026-03-31"
    assert client.post(f"/api/imports/{apercu['id']}/executer", headers=ECRIRE).status_code == 400

def test_api_import_sans_sauvegarde_possible(client, deux_personnes, base, tmp_path):
    fichier = tmp_path / "un-fichier"
    fichier.write_text("x")
    base.execute("INSERT INTO meta (cle, valeur) VALUES ('dossier_sauvegardes', ?)", (str(fichier / "s"),))
    base.execute("INSERT INTO comptes (nom, nature, numero_compte) VALUES ('Compte courant', 'courant', '00000000001')")
    nom, contenu = FoyerFictif().releves(date(2026, 3, 1), date(2026, 3, 31))[0]
    apercu = client.post("/api/imports/apercu", files=[("fichiers", (nom, contenu))], headers=ECRIRE).json()
    r = client.post(f"/api/imports/{apercu['id']}/executer", headers=ECRIRE)
    assert r.status_code == 503 and "dossier des sauvegardes" in r.json()["detail"]
    assert client.get("/api/operations").json()["total"] == 0
