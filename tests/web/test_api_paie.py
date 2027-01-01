"""L'API des fiches de paie."""
from fausse_paie import pdf, texte
from pecule import paie

X = {"X-Pecule": "1"}


def test_deposer_lire_supprimer(client, deux_personnes, monkeypatch):
    monkeypatch.setattr(paie, "extraire", texte)
    assert client.get("/api/paie").json()["fiches"] == []
    fichiers = [("fichiers", ("a.pdf", pdf(mois="2026-01", prenom="Inconnu"), "application/pdf"))]
    assert client.post("/api/paie", files=fichiers, headers=X).json()["sans_nom"] == ["a.pdf"]
    moi = client.get("/api/paie").json()["personne"]
    assert client.post(f"/api/paie?de={moi}", files=fichiers, headers=X).json()["lues"] == 1
    f, = client.get(f"/api/paie?annee=2026&de={moi}").json()["fiches"]
    assert f["mois"] == "2026-01" and "personne_id" not in f
    assert client.delete(f"/api/paie/{f['id']}", headers=X).status_code == 200
    assert client.delete(f"/api/paie/{f['id']}", headers=X).status_code == 400
    monkeypatch.setattr(paie, "TAILLE_TOTALE", 10)
    assert client.post("/api/paie", files=fichiers, headers=X).status_code == 400
