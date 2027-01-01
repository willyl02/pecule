"""API des pages Comprendre : Analyse, Tendances, Explorateur, Budget, Graphiques."""
from pecule import referentiels

ECRIRE = {"X-Pecule": "1"}


def _preparer(base):
    for nom, genre, nature in (("Salaires", "Revenu", None), ("Courses", "Dépense", "Besoin"),
                               ("Sorties", "Dépense", "Envie")):
        referentiels.enregistrer_categorie(base, None, id=None, nom=nom, type=genre, nature=nature,
                                           budget_variable=True)
    for jour, genre, cat, montant in (("2026-01-27", "Revenu", "Salaires", 200000), ("2026-01-05", "Dépense",
                                      "Courses", 30000), ("2026-02-05", "Dépense", "Sorties", 10000)):
        base.execute("INSERT INTO operations (date, type, categorie, libelle, montant, compte) VALUES"
                     " (?, ?, ?, 'X', ?, 'Compte')", (jour, genre, cat, montant))


def test_api_analyse(client, deux_personnes, base):
    _preparer(base)
    r = client.get("/api/analyse", params={"annee": 2026, "type": "Dépense"}).json()
    assert r["types"] == ["Dépense", "Revenu", "Tous"] and r["croise"]["total"] == 40000
    assert "lignes" in r["sous_categories"]
    d = client.get("/api/analyse/categorie", params={"annee": 2026, "type": "Dépense", "categorie": "Courses"}).json()
    assert d["categorie"] == "Courses" and d["total"] == 30000


def test_api_type_inconnu_400(client, deux_personnes):
    r = client.get("/api/analyse", params={"annee": 2026, "type": "Virement"})
    assert r.status_code == 400 and "Type" in r.json()["detail"]


def test_api_tendances(client, deux_personnes, base):
    _preparer(base)
    r = client.get("/api/tendances", params={"annee": 2026}).json()
    assert set(r) == {"pareto", "moyenne_mobile", "cinquante_trente_vingt"}
    assert r["cinquante_trente_vingt"]["total"] == 40000 and len(r["moyenne_mobile"]["mois"]) == 12


def test_api_explorateur_filtres(client, deux_personnes, base):
    _preparer(base)
    r = client.get("/api/explorateur", params={"annee": 2026, "periode": "Janvier", "type": "", "categorie": "",
                                               "sous_categorie": "", "compte": "", "hors_budget": "false"}).json()
    assert r["periodes"][0] == "Année entière" and r["resultat"]["total"] == 230000
    r = client.get("/api/explorateur", params={"annee": 2026, "type": "Dépense", "categorie": "Sorties"}).json()
    assert (r["resultat"]["total"], r["resultat"]["nombre"]) == (10000, 1)
    assert client.get("/api/explorateur", params={"annee": 2026, "periode": "Bientôt"}).status_code == 400


def test_api_budget_regler_bloc(client, deux_personnes, base):
    _preparer(base)
    r = client.get("/api/budget", params={"annee": 2026}).json()
    assert r["blocs"] == ["incompressible", "pilotable", "epargne", "mixte"] and r["synthese"]["depenses"] == 40000
    assert client.put("/api/budget/blocs", json={"categorie": "Courses", "bloc": "incompressible"},
                      headers=ECRIRE).status_code == 200
    r = client.get("/api/budget", params={"annee": 2026}).json()
    assert r["synthese"]["incompressible"] == 30000
    assert client.put("/api/budget/blocs", json={"categorie": "Courses", "bloc": None}, headers=ECRIRE).status_code == 200
    assert client.get("/api/budget", params={"annee": 2026}).json()["synthese"]["incompressible"] == 0
    r = client.put("/api/budget/blocs", json={"categorie": "Courses", "bloc": "variable"}, headers=ECRIRE)
    assert r.status_code == 400


def test_api_graphiques(client, deux_personnes, base):
    _preparer(base)
    r = client.get("/api/graphiques", params={"annee": 2026}).json()
    assert set(r) == {"rythme", "cascade", "postes", "socle", "fixe_variable", "part_identifiee", "solde_jour", "decouvert"}
    assert r["cascade"][-1] == {"nom": "Solde de l'année", "montant": 160000, "debut": 0, "fin": 160000}


def test_api_comparer_cumul_et_frise(client, deux_personnes, base):
    base.executemany("INSERT INTO operations (date, type, libelle, montant, compte) VALUES (?, 'Dépense', ?, ?, 'Compte Exemple')",
                     [("2026-10-03", "MARCHE EXEMPLE", 1000), ("2026-11-04", "MARCHE EXEMPLE", 1500),
                      ("2026-11-30", "LIBRAIRIE EXEMPLE", 700)])
    c = client.get("/api/comparer").json()
    assert (c["nom"], c["total"]["ici"], c["total"]["autre"]) == ("novembre 2026", 2200, 1000)
    c = client.get("/api/comparer", params={"du": "2026-11-01", "au": "2026-11-10", "avec": "dates",
                                            "avec_du": "2026-10-01", "avec_au": "2026-10-10"}).json()
    assert c["total"]["ecart"] == 500 and c["commerces"][0]["nom"] == "MARCHE EXEMPLE"
    assert client.get("/api/comparer", params={"du": "2026-11-01"}).status_code == 400
    assert client.get("/api/depenses-cumulees", params={"mois": "2026-11"}).json()["ici"][-1] == 2200
    assert client.get("/api/depenses-cumulees", params={"mois": "novembre"}).status_code == 400
    assert client.get("/api/frise").json() is None                  # pas encore de compte suivi
    journal = client.get("/api/operations", params={"du": "2026-11-01", "au": "2026-11-10"}).json()
    assert journal["total"] == 1 and journal["depenses"] == 1500
