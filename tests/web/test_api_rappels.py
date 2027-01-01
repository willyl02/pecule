"""API des rappels : « À traiter », rappels, garanties, agenda."""
from datetime import date, timedelta

ECRIRE = {"X-Pecule": "1"}
DEMAIN = (date.today() + timedelta(days=1)).isoformat()


def test_api_rappels_du_debut_a_la_fin(client, deux_personnes):
    i = client.post("/api/rappels", headers=ECRIRE, json={
        "titre": "Entretien Exemple", "depart": DEMAIN, "rythme": 12, "avant": 7, "montant": 12000,
        "pour_id": deux_personnes["b"]}).json()["id"]
    [e] = [e for e in client.get("/api/rappels").json()["dates"] if e["a_faire"]]
    assert e["titre"] == "Entretien Exemple" and e["pour"] == "Personne B" and e["montant"] == 12000 and e["bientot"]
    attente = client.get("/api/a-traiter").json()
    assert attente["total"] == 1 and attente["lignes"][0]["rappel_id"] == i
    assert client.post(f"/api/rappels/{i}/fait", headers=ECRIRE, json={"fait": True}).json() == {"ok": True}
    assert client.get("/api/a-traiter").json()["total"] == 0
    client.post(f"/api/rappels/{i}/fait", headers=ECRIRE, json={"fait": False})
    suite = client.post("/api/a-traiter/plus-tard", headers=ECRIRE, json={"cle": attente["lignes"][0]["cle"]}).json()
    assert suite == {"lignes": [], "total": 0, "caches": 1}
    assert client.post("/api/a-traiter/remontrer", headers=ECRIRE).json()["total"] == 1
    client.put(f"/api/rappels/{i}", headers=ECRIRE, json={"titre": "Autre Exemple", "depart": DEMAIN})
    assert client.get("/api/rappels").json()["rappels"][0]["titre"] == "Autre Exemple"
    client.delete(f"/api/rappels/{i}", headers=ECRIRE)
    assert client.get("/api/rappels").json()["rappels"] == []


def test_api_rappels_refus(client, deux_personnes):
    assert client.post("/api/rappels", headers=ECRIRE, json={"titre": " ", "depart": DEMAIN}).status_code == 400
    assert client.post("/api/rappels/99/fait", headers=ECRIRE, json={}).status_code == 400
    assert client.post("/api/rappels", json={"titre": "Exemple", "depart": DEMAIN}).status_code == 403
    assert client.get("/api/garanties/achat/99").status_code == 400


def test_api_garantie_d_un_achat(client, deux_personnes, base):
    op = base.execute("INSERT INTO operations (date, type, libelle, montant) VALUES ('2026-02-03', 'Dépense',"
                      " 'MAGASIN EXEMPLE', 45000)").lastrowid
    g = client.get(f"/api/garanties/achat/{op}").json()
    assert (g["achat"], g["mois"], g["montant"], g["vendeur"]) == ("2026-02-03", 24, 45000, "MAGASIN EXEMPLE")
    g.pop("id")
    i = client.post("/api/garanties", headers=ECRIRE, json={**g, "objet": "Four Exemple"}).json()["id"]
    assert client.get(f"/api/garanties/achat/{op}").json()["id"] == i
    client.put(f"/api/garanties/{i}", headers=ECRIRE, json={**g, "objet": "Four Exemple", "mois": 60})
    assert client.get("/api/rappels").json()["garanties"][0]["fin"] == "2031-02-03"
    client.delete(f"/api/garanties/{i}", headers=ECRIRE)
    assert client.get("/api/rappels").json()["garanties"] == []


def test_api_agenda(client, deux_personnes):
    client.post("/api/rappels", headers=ECRIRE, json={"titre": "Entretien Exemple", "depart": DEMAIN, "montant": 12000})
    r = client.get("/api/rappels/agenda.ics", params={"genres": "rappel"})
    assert r.headers["content-type"].startswith("text/calendar") and 'filename="pecule.ics"' in r.headers["content-disposition"]
    assert "SUMMARY:Entretien Exemple\r\n" in r.text and "120" not in r.text
    assert "120\\,00" in client.get("/api/rappels/agenda.ics", params={"genres": "rappel", "montants": "true"}).text
    assert "VEVENT" not in client.get("/api/rappels/agenda.ics", params={"genres": "garantie,toutes-les-charges"}).text
