import time

import pytest

from pecule import __version__, updates

ECRIRE = {"X-Pecule": "1"}
DE_B = {**ECRIRE, "Tailscale-User-Login": "b@exemple.fr"}   # Personne B, depuis son téléphone : pas « sur le PC »


@pytest.fixture(autouse=True)
def travail_neuf(monkeypatch):
    monkeypatch.setattr(updates, "TRAVAIL", updates.Travail())


def _attendre(client, statut):
    limite = time.monotonic() + 10
    while True:
        travail = client.get("/api/mises-a-jour").json()["travail"]
        if travail and travail["statut"] == statut:
            return travail
        assert time.monotonic() < limite, travail
        time.sleep(0.02)


def test_etat(client, deux_personnes):
    etat = client.get("/api/mises-a-jour").json()
    assert etat == {"installee": __version__, "mode": "dev", "canal": "stable", "travail": None, "ici": True}


def test_canal(client, deux_personnes):
    assert client.put("/api/mises-a-jour", json={"canal": "beta"}, headers=ECRIRE).json()["canal"] == "beta"
    assert client.get("/api/mises-a-jour").json()["canal"] == "beta"
    r = client.put("/api/mises-a-jour", json={"canal": "nuit"}, headers=ECRIRE)
    assert r.status_code == 400 and "canal" in r.json()["detail"].lower()


def test_verifier(client, deux_personnes, monkeypatch):
    vus = []

    def check(canal):
        vus.append(canal)
        return {"installee": __version__, "disponible": "9.0.0", "retard": True, "canal": canal, "nouveautes": ["x"],
                "message": "Version 9.0.0 disponible.", "_meilleure": {}}

    monkeypatch.setattr(updates, "check", check)
    client.put("/api/mises-a-jour", json={"canal": "beta"}, headers=ECRIRE)
    assert client.post("/api/mises-a-jour", json={"action": "verifier"}, headers=DE_B).status_code == 200
    travail = _attendre(client, "verifie")
    assert vus == ["beta"] and travail["disponible"] == "9.0.0" and travail["retard"] is True
    assert travail["message"] == "Version 9.0.0 disponible." and "_meilleure" not in travail


def test_verifier_github_injoignable(client, deux_personnes, monkeypatch):
    def check(canal):
        raise updates.ErreurMiseAJour("GitHub injoignable")

    monkeypatch.setattr(updates, "check", check)
    client.post("/api/mises-a-jour", json={"action": "verifier"}, headers=ECRIRE)
    assert _attendre(client, "erreur")["message"] == "GitHub injoignable"


def test_installer_seulement_sur_le_pc_installe(client, deux_personnes, monkeypatch):
    r = client.post("/api/mises-a-jour", json={"action": "installer"}, headers=ECRIRE)
    assert r.status_code == 400 and "git pull" in r.json()["detail"]
    monkeypatch.setattr(updates, "mode", lambda: "exe")
    r = client.post("/api/mises-a-jour", json={"action": "installer"}, headers=DE_B)
    assert r.status_code == 403
    lances = []
    monkeypatch.setattr(updates.TRAVAIL, "lancer", lambda action, canal: lances.append((action, canal)))
    assert client.post("/api/mises-a-jour", json={"action": "installer"}, headers=ECRIRE).status_code == 200
    assert lances == [("installer", "stable")]


def test_action_inconnue(client, deux_personnes):
    assert client.post("/api/mises-a-jour", json={"action": "effacer"}, headers=ECRIRE).status_code == 422


def test_quitter_depuis_le_pc(client, deux_personnes):
    fermee = []
    client.app.state.quitter = lambda: fermee.append(True)
    assert client.post("/api/app/quitter", headers=DE_B).status_code == 403
    assert client.post("/api/app/quitter", headers=ECRIRE).status_code == 200
    limite = time.monotonic() + 5
    while not fermee:
        assert time.monotonic() < limite
        time.sleep(0.02)


def test_quitter_marche_aussi_en_installation(client):
    """L'installateur ferme Pécule avant de le remplacer, même si personne n'est encore déclaré."""
    fermee = []
    client.app.state.quitter = lambda: fermee.append(True)
    assert client.post("/api/app/quitter", headers=ECRIRE).status_code == 200


def test_quitter_sans_application_de_bureau(client, deux_personnes):
    assert client.post("/api/app/quitter", headers=ECRIRE).status_code == 409


def _alerte_neuve(monkeypatch, check):
    monkeypatch.setattr(updates, "check", check)
    monkeypatch.setattr(updates, "ALERTE", updates.Alerte())


def _dispo(canal):
    return {"installee": __version__, "disponible": "9.0.0", "retard": True, "canal": canal, "beta": canal == "beta",
            "nouveautes": ["Une nouveauté"], "publiee_le": "2026-12-01", "message": "Version 9.0.0 disponible.",
            "_meilleure": {}}


def test_alerte_nouvelle_version(client, deux_personnes, monkeypatch):
    _alerte_neuve(monkeypatch, _dispo)
    assert client.get("/api/mises-a-jour/alerte").json() == {
        "nouvelle": True, "version": "9.0.0", "installee": __version__, "beta": False, "publiee_le": "2026-12-01",
        "nouveautes": ["Une nouveauté"], "mode": "dev", "peut_installer": False}
    monkeypatch.setattr(updates, "mode", lambda: "exe")
    assert client.get("/api/mises-a-jour/alerte").json()["peut_installer"] is True
    # depuis le téléphone : on voit l'alerte, mais l'installation se fait sur le PC
    assert client.get("/api/mises-a-jour/alerte", headers=DE_B).json()["peut_installer"] is False


def test_alerte_suit_le_canal(client, deux_personnes, monkeypatch):
    _alerte_neuve(monkeypatch, _dispo)
    client.put("/api/mises-a-jour", json={"canal": "beta"}, headers=ECRIRE)
    assert client.get("/api/mises-a-jour/alerte").json()["beta"] is True


@pytest.mark.parametrize("check", [
    lambda canal: {**_dispo(canal), "retard": False, "message": "Pécule est à jour."},
    lambda canal: (_ for _ in ()).throw(updates.ErreurMiseAJour("GitHub injoignable")),
])
def test_alerte_rien_de_nouveau(client, deux_personnes, monkeypatch, check):
    _alerte_neuve(monkeypatch, check)
    assert client.get("/api/mises-a-jour/alerte").json() == {"nouvelle": False}


def test_verifier_met_l_alerte_a_jour(client, deux_personnes, monkeypatch):
    _alerte_neuve(monkeypatch, lambda canal: {**_dispo(canal), "retard": False, "message": "à jour"})
    assert client.get("/api/mises-a-jour/alerte").json() == {"nouvelle": False}
    monkeypatch.setattr(updates, "check", _dispo)
    client.post("/api/mises-a-jour", json={"action": "verifier"}, headers=ECRIRE)
    _attendre(client, "verifie")
    assert client.get("/api/mises-a-jour/alerte").json()["nouvelle"] is True
