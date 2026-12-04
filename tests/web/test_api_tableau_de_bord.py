"""API du tableau de bord : indicateurs, douze mois, rapprochement, projection du mois."""
ECRIRE = {"X-Pecule": "1"}


def test_api_tableau_de_bord(client, deux_personnes, base):
    base.execute("INSERT INTO comptes (nom, nature, decouvert) VALUES ('Compte courant', 'courant', 50000)")
    base.execute("INSERT INTO operations (date, type, libelle, montant, compte) VALUES"
                 " ('2026-02-27', 'Revenu', 'SALAIRE', 245000, 'Compte courant')")
    r = client.get("/api/tableau-de-bord", params={"annee": 2026}).json()
    assert r["compte"] == "Compte courant" and r["comptes"] == ["Compte courant"]
    assert r["indicateurs"]["revenus"] == 245000 and len(r["douze_mois"]["mois"]) == 12
    assert r["rapprochement"]["solde_theorique"] == 0 and "projection" in r
    assert client.put("/api/rapprochement", json={"compte": "Compte courant", "solde_depart": 1000,
                                                  "solde_releve": 1000}, headers=ECRIRE).status_code == 200
    r = client.get("/api/tableau-de-bord", params={"annee": 2026}).json()
    assert r["rapprochement"]["ecart"] == 0 and r["douze_mois"]["mois"][1]["solde_compte"] == 246000
    assert r["projection"]["decouvert"] == 50000 and 28 <= len(r["projection"]["jours"]) <= 31


def test_api_rapprochement_compte_inconnu_400(client, deux_personnes):
    r = client.put("/api/rapprochement", json={"compte": "Nulle part", "solde_depart": 0, "solde_releve": None},
                   headers=ECRIRE)
    assert r.status_code == 400 and "Compte inconnu" in r.json()["detail"]


def test_api_tableau_de_bord_base_vide(client, deux_personnes):
    r = client.get("/api/tableau-de-bord", params={"annee": 2026})
    assert r.status_code == 200 and r.json()["compte"] is None and r.json()["projection"] is None


def test_api_rapprochement_d_un_autre_compte(client, deux_personnes, base):
    """Changer de compte dans la carte relit ses soldes enregistrés, sans rien changer au compte suivi."""
    base.execute("INSERT INTO comptes (nom, nature) VALUES ('Compte courant', 'courant'), ('Livret', 'epargne')")
    client.put("/api/rapprochement", json={"compte": "Livret", "solde_depart": 700, "solde_releve": 650}, headers=ECRIRE)
    client.put("/api/rapprochement", json={"compte": "Compte courant", "solde_depart": 0}, headers=ECRIRE)
    r = client.get("/api/rapprochement", params={"compte": "Livret"})
    assert r.status_code == 200 and r.json()["solde_depart"] == 700 and r.json()["ecart"] == 50
    assert client.get("/api/tableau-de-bord", params={"annee": 2026}).json()["compte"] == "Compte courant"
    r = client.get("/api/rapprochement", params={"compte": "Nulle part"})
    assert r.status_code == 400 and "Compte inconnu" in r.json()["detail"]
