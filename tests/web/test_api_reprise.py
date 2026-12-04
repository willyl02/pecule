from pecule.demo.classeur import fabriquer
from pecule.demo.foyer import FoyerFictif

ECRIRE = {"X-Pecule": "1"}


def test_api_reprise(client, deux_personnes, tmp_path):
    chemin = tmp_path / "classeur.xlsx"
    foyer = FoyerFictif()
    fabriquer(chemin, foyer)
    assert client.get("/api/reprise").json() == {"reprise_le": None}
    r = client.post("/api/reprise/apercu", files={"fichier": ("Classeur.xlsm", chemin.read_bytes())}, headers=ECRIRE)
    assert r.status_code == 200
    apercu = r.json()
    assert apercu["comptes"]["operations"] == len(foyer.operations) and apercu["modifie_depuis"] == []
    assert client.get("/api/operations").json()["total"] == 0
    r = client.post(f"/api/reprise/{apercu['id']}/executer", headers=ECRIRE)
    assert r.status_code == 200 and r.json()["sauvegarde"].endswith("-avant-reprise.db")
    assert client.get("/api/operations?par_page=1").json()["total"] == len(foyer.operations)
    assert client.get("/api/reprise").json()["reprise_le"].startswith("20")
    assert [p["nom"] for p in client.get("/api/personnes").json()] == ["Personne A", "Personne B"]
    assert client.post(f"/api/reprise/{apercu['id']}/executer", headers=ECRIRE).status_code == 400
    assert client.post("/api/reprise/apercu", files={"fichier": ("x.xlsm", b"pas un classeur")},
                       headers=ECRIRE).status_code == 400


def test_api_comparaison(client, deux_personnes, tmp_path):
    assert client.get("/api/reprise/comparaison").status_code == 400   # pas encore de reprise
    chemin = tmp_path / "classeur.xlsm"
    fabriquer(chemin, FoyerFictif())
    apercu = client.post("/api/reprise/apercu", files={"fichier": ("Classeur.xlsm", chemin.read_bytes())},
                         headers=ECRIRE).json()
    client.post(f"/api/reprise/{apercu['id']}/executer", headers=ECRIRE)
    r = client.get("/api/reprise/comparaison").json()
    assert r["total"] == len(r["lignes"]) and r["identiques"] == sum(l["egal"] for l in r["lignes"])
    assert {"bloc", "libelle", "excel", "pecule", "egal", "ecart"} <= set(r["lignes"][0])
