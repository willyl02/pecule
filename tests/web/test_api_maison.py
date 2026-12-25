"""API des compteurs d'eau et d'électricité : la vue, les réglages, les factures."""
from datetime import date

import pytest

from pecule import referentiels

ECRIRE = {"X-Pecule": "1"}
FACTURE = {"date_facture": "2025-09-15", "debut": "2025-03-01", "fin": "2025-08-31", "index_depart": 1200,
           "index_fin": 1260, "montants": {"eau": 12000, "assainissement": 9000, "organismes": 2500},
           "total_facture": 23500, "mensualite": 4000}


@pytest.fixture
def logement(base):
    cat = referentiels.enregistrer_categorie(base, None, id=None, nom="Logement", type="Dépense", nature="Besoin",
                                             budget_variable=False)
    for nom in ("Eau", "Électricité"):
        referentiels.enregistrer_sous_categorie(base, None, id=None, categorie_id=cat, nom=nom)
    return base


def test_lire_un_compteur(client, deux_personnes, logement):
    r = client.get("/api/maison/eau")
    assert r.status_code == 200
    v = r.json()
    assert {"compteur", "en_ce_moment", "hypotheses", "factures", "par_annee", "composition", "rythme",
            "prochaine", "totaux_reels"} <= set(v)
    assert {"categorie": "Logement", "sous_categorie": "Eau"} in v["sous_categories"]


def test_compteur_inconnu_404(client, deux_personnes, logement):
    assert client.get("/api/maison/gaz").status_code == 404
    assert client.post("/api/maison/gaz/factures", json=FACTURE, headers=ECRIRE).status_code == 404


def test_saisir_modifier_supprimer_une_facture(client, deux_personnes, logement, base):
    r = client.post("/api/maison/eau/factures", json=FACTURE, headers=ECRIRE)
    assert r.status_code == 200
    id = r.json()["id"]
    [f] = client.get("/api/maison/eau").json()["factures"]
    assert (f["id"], f["volume"], f["statut"]) == (id, 60, "réel")
    assert base.execute("SELECT personne_id FROM actions WHERE quoi = 'facture d''eau'").fetchone()[0] == \
        deux_personnes["a"]
    r = client.put(f"/api/maison/eau/factures/{id}", json={**FACTURE, "total_facture": 23400}, headers=ECRIRE)
    assert r.status_code == 200
    assert client.get("/api/maison/eau").json()["factures"][0]["ecart"] == 100
    assert client.delete(f"/api/maison/eau/factures/{id}", headers=ECRIRE).status_code == 200
    assert client.get("/api/maison/eau").json()["factures"] == []


def test_facture_refusee_400(client, deux_personnes, logement):
    r = client.post("/api/maison/eau/factures", json={**FACTURE, "montants": {}}, headers=ECRIRE)
    assert r.status_code == 400 and "au moins un montant" in r.json()["detail"]


def test_regler_un_compteur(client, deux_personnes, logement):
    corps = {"derive_prix": 0.03, "derive_volume": 0.02, "mensualite": 8500, "categorie": "Logement",
             "sous_categorie": "Électricité"}
    assert client.put("/api/maison/electricite/reglages", json=corps, headers=ECRIRE).status_code == 200
    v = client.get("/api/maison/electricite").json()
    assert (v["hypotheses"]["derive_prix"], v["hypotheses"]["mensualite"]) == (0.03, 8500)
    assert v["compteur"]["sous_categorie"] == "Électricité"


def test_ecriture_depuis_le_telephone(client, deux_personnes, logement, base):
    base.execute("INSERT INTO meta (cle, valeur) VALUES ('nom_tailscale', 'pc.exemple.ts.net')")
    telephone = {**ECRIRE, "Host": "pc.exemple.ts.net", "Tailscale-User-Login": "b@exemple.fr"}
    assert client.post("/api/maison/eau/factures", json=FACTURE, headers=telephone).status_code == 200
    assert base.execute("SELECT cree_par FROM factures").fetchone()[0] == deux_personnes["b"]


def test_la_facture_pose_son_echeancier_sur_la_charge(client, deux_personnes, logement, base):
    an = date.today().year + 1
    charge = client.post("/api/charges", json={"libelle": "Eau Exemple", "montant": 4000}, headers=ECRIRE).json()["id"]
    [c] = client.get("/api/maison/eau").json()["charges"]
    assert (c["id"], c["propose"]) == (charge, True)
    pose = {"charge_id": charge, "echeances": [{"date": f"{an}-01-11", "montant": 20000, "solde": True},
                                               {"date": f"{an}-02-04", "montant": 5000, "solde": False}]}
    refus = client.post("/api/maison/eau/factures", json={**FACTURE, "echeancier": {**pose, "echeances": []}},
                        headers=ECRIRE)
    assert refus.status_code == 400 and client.get("/api/maison/eau").json()["factures"] == []   # les deux, ou rien
    assert client.post("/api/maison/eau/factures", json={**FACTURE, "echeancier": pose}, headers=ECRIRE).status_code == 200
    [c] = client.get("/api/charges").json()
    assert (c["montant"], c["cout_annuel"], c["echeancier"]["annee"]) == (5000, 25000, an)


def test_un_echeancier_d_electricite_saisi_a_la_main(client, deux_personnes, logement, base):
    an = date.today().year + 1
    corps = {"charge_id": None, "echeances": [{"date": f"{an}-{m:02d}-08", "montant": 7000, "solde": False}
                                              for m in range(1, 12)]}
    r = client.post("/api/maison/electricite/echeancier", json=corps, headers=ECRIRE)
    assert r.status_code == 200
    [c] = client.get("/api/charges").json()
    assert (c["id"], c["libelle"], c["cout_annuel"], c["jour"]) == (r.json()["charge_id"], "Électricité", 77000, 8)
    assert client.get("/api/maison/electricite").json()["en_ce_moment"]["mensualite"] == 7000
    assert client.post("/api/maison/electricite/echeancier", json={"echeances": []}, headers=ECRIRE).status_code == 400
    assert client.post("/api/maison/gaz/echeancier", json=corps, headers=ECRIRE).status_code == 404
