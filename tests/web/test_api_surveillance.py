"""API de la page Surveillance."""


def test_api_surveillance(client, deux_personnes, base):
    assert client.get("/api/surveillance").json() == {"au": None, "attendues": [], "ecarts": [], "nouveaux": [],
                                                      "non_ventiles": {"lignes": [], "total": 0}, "virements": []}
    base.execute("INSERT INTO operations (date, type, montant, libelle, categorie) VALUES"
                 " ('2026-05-20', 'Dépense', 450, 'CAFE EXEMPLE', 'Paiements non ventilés')")
    base.commit()
    r = client.get("/api/surveillance").json()
    assert r["au"] == "2026-05-20" and [l["libelle"] for l in r["nouveaux"]] == ["CAFE EXEMPLE"]
    assert r["non_ventiles"]["total"] == 450
