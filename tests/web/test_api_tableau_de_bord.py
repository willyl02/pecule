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


def test_api_projection_d_un_autre_mois_et_fenetre(client, deux_personnes, base):
    """Les flèches des tuiles : la projection d'un mois choisi et les douze mois finissant au mois choisi."""
    from datetime import date
    base.execute("INSERT INTO comptes (nom, nature) VALUES ('Compte courant', 'courant')")
    base.execute("INSERT INTO operations (date, type, libelle, montant, compte) VALUES"
                 " ('2026-02-27', 'Revenu', 'SALAIRE', 245000, 'Compte courant')")
    aujourd_hui = date.today()
    suivant = f"{aujourd_hui.year + (aujourd_hui.month == 12)}-{aujourd_hui.month % 12 + 1:02d}"
    r = client.get("/api/tableau-de-bord/projection", params={"mois": suivant})
    assert r.status_code == 200 and r.json()["statut"] == "prévu" and r.json()["debut"] == f"{suivant}-01"
    r = client.get("/api/tableau-de-bord/fenetre", params={"fin": suivant})
    assert r.status_code == 200 and len(r.json()["mois"]) == 12 and r.json()["mois"][-1]["prevu"] is True
    r = client.get("/api/tableau-de-bord/projection", params={"mois": "2026-13"})
    assert r.status_code == 400 and "Mois invalide" in r.json()["detail"]
    r = client.get("/api/tableau-de-bord/fenetre", params={"fin": f"{aujourd_hui.year + 2}-01"})
    assert r.status_code == 400 and "douze mois" in r.json()["detail"]


def test_api_alerte_decouvert_a_venir(client, deux_personnes, base):
    """Le tableau de bord signale le premier mois où le solde projeté passerait sous zéro."""
    from datetime import date
    base.execute("INSERT INTO comptes (nom, nature, decouvert) VALUES ('Compte courant', 'courant', 0)")
    base.execute("INSERT INTO periodicites (nom, occurrences, mois_consecutifs) VALUES ('Mensuel', 12, 1)")
    base.execute("INSERT INTO charges (libelle, montant, periodicite, jour) VALUES ('Loyer Exemple', 70000, 'Mensuel', 28)")
    hier = date.fromordinal(date.today().toordinal() - 1).isoformat()
    base.execute("INSERT INTO operations (date, type, libelle, montant, compte) VALUES (?, 'Revenu', 'X', 50000,"
                 " 'Compte courant')", (hier,))
    a = client.get("/api/tableau-de-bord", params={"annee": date.today().year}).json()["alerte"]
    assert a["point_bas"] < 0 and a["depasse"] is True and a["date"] > hier
    assert client.get("/api/tableau-de-bord", params={"annee": 2026}).json()["alerte"] is not None
    client.post("/api/preferences", json={"cle": "alertes", "valeur": '{"decouvert":"jamais","masquees":[]}'}, headers=ECRIRE)
    assert client.get("/api/tableau-de-bord", params={"annee": 2026}).json()["alerte"] is None
    for faux in ('{"decouvert":"2","masquees":[]}', '{"decouvert":"1","masquees":["x"]}', "pas du json", "[]"):
        assert client.post("/api/preferences", json={"cle": "alertes", "valeur": faux}, headers=ECRIRE).status_code == 400
    client.post("/api/preferences", json={"cle": "alertes", "valeur": None}, headers=ECRIRE)
    assert client.get("/api/tableau-de-bord", params={"annee": 2026}).json()["alerte"] is not None
