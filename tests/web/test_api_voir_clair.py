"""API du lot 6 : le bilan du mois (et la suppression de l'analyse) et le patrimoine. Données inventées."""
import pytest

from pecule import bilan

ECRIRE = {"X-Pecule": "1"}


@pytest.fixture
def journal(base):
    base.execute("INSERT INTO comptes (nom, nature) VALUES ('Compte Exemple', 'courant')")
    for jour, genre, montant in (("2026-01-01", "Revenu", 300000), ("2026-01-10", "Dépense", 80000),
                                 ("2026-02-01", "Revenu", 300000), ("2026-02-10", "Dépense", 90000)):
        base.execute("INSERT INTO operations (date, type, libelle, montant, compte, budget) VALUES"
                     " (?, ?, 'OPERATION EXEMPLE', ?, 'Compte Exemple', 1)", (jour, genre, montant))
    base.execute("INSERT INTO imports (date_import, source, debut, fin, lignes, montant) VALUES"
                 " ('2026-03-01', 'Banque', '2026-01-01', '2026-02-28', 4, 0)")
    return base


def test_bilan_par_defaut(client, deux_personnes, journal):
    r = client.get("/api/bilan").json()
    assert (r["mois"], r["complet"], r["disponibles"]) == ("2026-02", True, ["2026-01", "2026-02"])


def test_bilan_d_un_mois(client, deux_personnes, journal):
    r = client.get("/api/bilan", params={"mois": "2026-01"}).json()
    assert r["mois"] == "2026-01" and r["chiffres"]["depenses"] == 80000 and r["suivant"] == "2026-02"


def test_bilan_base_vide(client, deux_personnes):
    assert client.get("/api/bilan").json() == {"mois": None, "disponibles": []}


@pytest.mark.parametrize("mois", ["2026-13", "2026-07"])
def test_bilan_mois_invalide_400(client, deux_personnes, journal, mois):
    assert client.get("/api/bilan", params={"mois": mois}).status_code == 400


def test_supprimer_l_analyse(client, deux_personnes, journal):
    bilan.enregistrer_analyse(journal, "2026-02", "Un mois calme.")
    assert client.get("/api/bilan").json()["analyse"]["texte"] == "Un mois calme."
    assert client.delete("/api/bilan/2026-02/analyse", headers=ECRIRE).json() == {"ok": True}
    assert client.get("/api/bilan").json()["analyse"] is None
    quoi, qui = journal.execute("SELECT quoi, personne_id FROM actions ORDER BY id DESC LIMIT 1").fetchone()
    assert (quoi, qui) == ("analyse du mois supprimée", deux_personnes["a"])


def test_pas_d_ecriture_d_analyse_par_l_api(client, deux_personnes, journal):
    for methode in ("post", "put"):
        r = getattr(client, methode)("/api/bilan/2026-02/analyse", json={"texte": "X"}, headers=ECRIRE)
        assert r.status_code == 405


def test_patrimoine_lecture(client, deux_personnes, journal):
    r = client.get("/api/patrimoine").json()
    assert [m["mois"] for m in r["mois"]] == ["2026-01", "2026-02"] and r["comptes_sans_depart"] == ["Compte Exemple"]


def test_element_avec_premiere_valeur(client, deux_personnes, journal):
    r = client.post("/api/patrimoine/elements", json={"nom": "Maison Exemple", "genre": "bien", "date": "2026-01-01",
                                                       "valeur": 2500000}, headers=ECRIRE)
    assert r.status_code == 200
    [e] = client.get("/api/patrimoine").json()["elements"]
    assert (e["id"], e["derniere"]) == (r.json()["id"], {"date": "2026-01-01", "valeur": 2500000})
    sans = client.post("/api/patrimoine/elements", json={"nom": "Prêt Exemple", "genre": "dette"}, headers=ECRIRE)
    assert sans.status_code == 200


def test_modifier_et_supprimer_element(client, deux_personnes, journal):
    i = client.post("/api/patrimoine/elements", json={"nom": "Voiture Exemple", "genre": "bien"}, headers=ECRIRE).json()["id"]
    assert client.put(f"/api/patrimoine/elements/{i}", json={"nom": "Auto Exemple", "genre": "bien"},
                      headers=ECRIRE).status_code == 200
    assert client.get("/api/patrimoine").json()["elements"][0]["nom"] == "Auto Exemple"
    assert client.delete(f"/api/patrimoine/elements/{i}", headers=ECRIRE).json() == {"ok": True}
    assert client.get("/api/patrimoine").json()["elements"] == []


def test_valeur_saisie_et_supprimee(client, deux_personnes, journal):
    i = client.post("/api/patrimoine/elements", json={"nom": "Prêt Exemple", "genre": "dette"}, headers=ECRIRE).json()["id"]
    assert client.put(f"/api/patrimoine/elements/{i}/valeurs/2026-02-01", json={"valeur": 1000000},
                      headers=ECRIRE).status_code == 200
    assert client.get("/api/patrimoine").json()["mois"][-1]["dettes"] == 1000000
    assert client.delete(f"/api/patrimoine/elements/{i}/valeurs/2026-02-01", headers=ECRIRE).status_code == 200
    assert client.get("/api/patrimoine").json()["elements"][0]["valeurs"] == []


def test_element_refuse_400(client, deux_personnes):
    r = client.post("/api/patrimoine/elements", json={"nom": "X", "genre": "chose"}, headers=ECRIRE)
    assert r.status_code == 400 and "bien ou une dette" in r.json()["detail"]
    i = client.post("/api/patrimoine/elements", json={"nom": "Y", "genre": "bien"}, headers=ECRIRE).json()["id"]
    r = client.put(f"/api/patrimoine/elements/{i}/valeurs/2026-02-30", json={"valeur": 1}, headers=ECRIRE)
    assert r.status_code == 400 and "Date invalide" in r.json()["detail"]
    assert client.post("/api/patrimoine/elements", json={"nom": "Z", "genre": "bien"}).status_code == 403


def test_ecriture_depuis_le_telephone(client, deux_personnes, base):
    base.execute("INSERT INTO meta (cle, valeur) VALUES ('nom_tailscale', 'pc.exemple.ts.net')")
    telephone = {**ECRIRE, "Host": "pc.exemple.ts.net", "Tailscale-User-Login": "b@exemple.fr"}
    assert client.post("/api/patrimoine/elements", json={"nom": "Maison Exemple", "genre": "bien"},
                       headers=telephone).status_code == 200
    assert base.execute("SELECT cree_par FROM patrimoine_elements").fetchone()[0] == deux_personnes["b"]


def test_projection_du_patrimoine(client, deux_personnes, journal):
    r = client.get("/api/patrimoine/projection").json()
    assert (r["reglages"]["annees"], len(r["points"]), r["rythme"]) == (5, 60, None)     # deux mois de journal : trop court
    envoi = {"cle": "projection_patrimoine", "valeur": '{"annees": 1, "mensuel": 10000, "ecart": 2000}'}
    assert client.post("/api/preferences", json=envoi, headers=ECRIRE).status_code == 200
    r = client.get("/api/patrimoine/projection").json()
    assert (len(r["points"]), r["points"][-1]["milieu"] - r["depart"]["net"], r["points"][-1]["haut"] - r["points"][-1]["milieu"]) == (
        12, 120000, 24000)
    assert client.post("/api/preferences", json={**envoi, "valeur": '{"annees": 4}'}, headers=ECRIRE).status_code == 400
    assert client.post("/api/preferences", json={**envoi, "valeur": None}, headers=ECRIRE).status_code == 200
    assert client.get("/api/patrimoine/projection").json()["reglages"]["annees"] == 5


def test_dire_qu_une_dette_est_un_credit(client, deux_personnes, journal):
    i = client.post("/api/patrimoine/elements", json={"nom": "Mon prêt", "genre": "dette", "date": "2026-01-01",
                                                      "valeur": 50000}, headers=ECRIRE).json()["id"]
    assert client.post("/api/credits", json={"nom": "Prêt Exemple", "famille": "consommation", "restant_du": 40000,
                                             "restant_au": "2026-02-15"}, headers=ECRIRE).status_code == 200
    r = client.get("/api/patrimoine").json()
    assert (r["credits"]["a_dire"], r["actuel"]["dettes"]) == ([{"id": i, "nom": "Mon prêt"}], 50000)
    assert client.put(f"/api/patrimoine/elements/{i}/credit", json={"dans_credits": True}, headers=ECRIRE).json() == {"ok": True}
    assert client.get("/api/patrimoine").json()["actuel"]["dettes"] == 40000
    assert client.put(f"/api/patrimoine/elements/{i}/credit", json={"dans_credits": True}).status_code == 403
