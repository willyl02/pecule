"""API de la page Cartes & PayPal."""
ECRIRE = {"X-Pecule": "1"}


def test_api_cartes(client, deux_personnes, base):
    base.execute("INSERT INTO comptes (nom, nature, numero_carte) VALUES ('Carte 1111', 'carte', '1111')")
    base.execute("INSERT INTO operations (date, type, montant, compte, categorie, libelle, date_reglement)"
                 " VALUES ('2026-03-05', 'Dépense', 1000, 'Carte 1111', 'Courses', 'ACHAT EXEMPLE', '2026-04-03')")
    base.commit()
    r = client.get("/api/cartes", params={"annee": 2026}).json()
    assert r["cartes"] == ["Carte 1111"] and r["synthese"]["totaux"]["total"] == 1000
    assert len(r["rapprochement"]["mois"]) == 12


def test_api_paypal_nature(client, deux_personnes, base):
    base.execute("INSERT INTO paypal (date, heure, nature, montant, numero, marchand) VALUES"
                 " ('2026-03-10', '09:00:00', 'Achat', -2500, 'A1', 'Boutique Exemple'),"
                 " ('2026-03-10', '09:00:01', 'Prélèvement bancaire', 2500, 'A1', 'Boutique Exemple')")
    base.commit()
    r = client.get("/api/paypal", params={"annee": 2026, "nature": ""}).json()
    assert len(r["lignes"]) == 2 and r["synthese"]["achats"] == 1
    r = client.get("/api/paypal", params={"annee": 2026, "nature": "Achat"}).json()
    assert [l["nature"] for l in r["lignes"]] == ["Achat"]
    r = client.get("/api/paypal", params={"annee": 2026, "nature": "Cadeau"})
    assert r.status_code == 400 and "Nature" in r.json()["detail"]
