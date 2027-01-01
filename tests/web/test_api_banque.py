"""L'API de la connexion à la banque : la clé reste secrète et sur le PC, et la banque renvoie vers Pécule."""
import pytest

from fausse_banque import APPLICATION, BANQUE, RETOUR, installer, op, il_y_a, pem
from pecule import banque

X = {"X-Pecule": "1"}
RESEAU = "pc.exemple.ts.net"
CLE = {"nom": f"{APPLICATION}.pem"}


@pytest.fixture
def service(monkeypatch, client, base, deux_personnes):
    banque._ATTENTES.clear()
    base.execute("INSERT INTO comptes (nom, nature) VALUES ('Compte courant', 'courant')")
    return installer(monkeypatch)


def _cle(client, **k):
    return client.put("/api/banque/cle", json={**CLE, "contenu": pem()}, headers=X, **k)


def test_le_guide_de_bout_en_bout_en_recopiant_l_adresse(client, service):
    d = client.get("/api/banque").json()
    assert client.get("/api/banque/temoin").json() is None
    assert d["local"] and not d["cle"]["configuree"] and d["retour"] == {"adresse": RETOUR, "automatique": False} and d["connexions"] == []
    r = _cle(client)
    assert r.status_code == 200 and r.json()["cle"] == {"configuree": True, "nom": "Pécule", "active": True} and "PRIVATE" not in r.text
    assert client.get("/api/banque/liste").json() == ["Autre Banque Exemple", BANQUE]
    assert client.post("/api/banque/autoriser", json={"banque": BANQUE}, headers=X).json()["url"].startswith("https://")
    assert client.get("/api/banque").json()["attente"]
    mauvaise = client.post("/api/banque/retour", json={"adresse": "https://banque.exemple/accord"}, headers=X)
    assert mauvaise.status_code == 400 and "recopie en entier" in mauvaise.json()["detail"]
    d = client.post("/api/banque/retour", json={"adresse": f"{RETOUR}?code=abc&state={service.dernier['state']}"}, headers=X).json()
    connexion, = d["connexions"]
    assert connexion["banque"] == BANQUE and connexion["comptes"][0]["ref"].startswith("compte:") and not d["attente"]
    service.operations["courant"] = [op(il_y_a(1), -900, "PRLV ASSURANCE EXEMPLE")]
    assert client.post("/api/banque/lire", headers=X).json()["attente"][0]["montant"] == -900
    t = client.get("/api/banque/temoin").json()
    assert (t["etat"], t["restantes"], t["lisible"]) == ("ok", 3, True) and "-900" not in str(t)
    vue = client.get("/api/mes-comptes").json()
    compte = vue["comptes"][0]["id"]
    assert vue["banque"]["soldes"][str(compte)]["solde"] == 123456
    assert client.get(f"/api/mes-comptes/{compte}").json()["banque"]["attente"][0]["libelle"] == "PRLV ASSURANCE EXEMPLE"
    assert client.get("/api/tableau-de-bord?annee=2026").json()["soldes_banque"]["Compte courant"]["solde"] == 123456
    assert client.put(f"/api/banque/comptes/{connexion['comptes'][0]['id']}", json={"ref": ""}, headers=X).json()["connexions"][0]["comptes"][0]["ref"] == ""
    assert client.delete(f"/api/banque/{connexion['id']}", headers=X).json()["connexions"] == []


def test_la_banque_renvoie_tout_droit_vers_pecule(client, base, service):
    base.execute("INSERT INTO meta (cle, valeur) VALUES ('nom_tailscale', ?)", (RESEAU,))
    service.retours = [f"https://{RESEAU}/banque/retour"]
    _cle(client)
    assert client.post("/api/banque/autoriser", json={"banque": BANQUE}, headers=X).json()["automatique"]
    adresse = f"/banque/retour?code=abc&state={service.dernier['state']}"
    de_dehors = {"Host": RESEAU}
    assert client.get(adresse, headers=de_dehors).status_code == 403 and client.get("/api/banque").json()["connexions"] == []
    r = client.get(adresse, headers={**de_dehors, "Tailscale-User-Login": "a@exemple.fr"})
    assert r.status_code == 200 and "est reliée" in r.text and len(client.get("/api/banque").json()["connexions"]) == 1
    encore = client.get(adresse, headers={**de_dehors, "Tailscale-User-Login": "a@exemple.fr"})
    assert encore.status_code == 400 and "déjà servi" in encore.text


def test_la_cle_ne_se_donne_que_depuis_le_pc(client, base, service, monkeypatch):
    base.execute("INSERT INTO meta (cle, valeur) VALUES ('nom_tailscale', ?)", (RESEAU,))
    de_loin = {**X, "Host": RESEAU, "Tailscale-User-Login": "b@exemple.fr"}
    assert client.put("/api/banque/cle", json={**CLE, "contenu": pem()}, headers=de_loin).status_code == 403
    assert client.delete("/api/banque/cle", headers=de_loin).status_code == 403
    assert client.get("/api/banque", headers=de_loin).json()["local"] is False
    monkeypatch.setenv("PECULE_DEMO", "1")
    assert _cle(client).status_code == 400
