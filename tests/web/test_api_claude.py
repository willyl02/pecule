"""API du lien avec Claude Desktop : seulement depuis le PC, jamais en démonstration, Claude fermé."""
import json

import pytest

from pecule import claude_desktop

ECRIRE = {"X-Pecule": "1"}
DE_B = {**ECRIRE, "Tailscale-User-Login": "b@exemple.fr"}   # depuis le téléphone : pas « sur le PC »


@pytest.fixture
def fichier(tmp_path, monkeypatch, maison_temporaire):
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setenv("PECULE_DEMO", "")
    chemin = claude_desktop.chemins_config()[0]
    chemin.parent.mkdir(parents=True)
    return chemin


@pytest.fixture
def claude(monkeypatch):
    """Claude Desktop simulé : ouvert ou non, et ce qu'on lui a fait."""
    etat = {"ouvert": False, "ferme": 0}
    monkeypatch.setattr(claude_desktop, "est_ouvert", lambda: etat["ouvert"])

    def fermer():
        etat["ferme"] += 1
        etat["ouvert"] = False
    monkeypatch.setattr(claude_desktop, "fermer", fermer)
    monkeypatch.setattr("pecule.web.api_claude.ATTENTE_FERMETURE", 0)
    return etat


def test_api_claude_etat_puis_relier(client, deux_personnes, fichier, claude):
    r = client.get("/api/claude").json()
    assert (r["installe"], r["relie"], r["local"], r["demo"]) == (True, False, True, False)
    assert client.post("/api/claude", json={"action": "relier"}, headers=ECRIRE).json()["relie"] is True
    assert "pecule" in json.loads(fichier.read_text(encoding="utf-8"))["mcpServers"]
    assert client.post("/api/claude", json={"action": "retirer"}, headers=ECRIRE).json()["relie"] is False


def test_api_claude_ouvert_409(client, deux_personnes, fichier, claude):
    claude["ouvert"] = True
    r = client.post("/api/claude", json={"action": "relier"}, headers=ECRIRE)
    assert r.status_code == 409 and "ouvert" in r.json()["detail"] and not fichier.exists()
    r = client.post("/api/claude", json={"action": "relier", "fermer": True}, headers=ECRIRE)
    assert r.status_code == 200 and claude["ferme"] == 1 and r.json()["relie"] is True


def test_api_claude_hors_pc_403(client, deux_personnes, fichier, claude):
    assert client.get("/api/claude", headers={"Tailscale-User-Login": "b@exemple.fr"}).json()["local"] is False
    r = client.post("/api/claude", json={"action": "relier"}, headers=DE_B)
    assert r.status_code == 403 and not fichier.exists()


def test_api_claude_demo_et_json_invalide_400(client, deux_personnes, fichier, claude, monkeypatch):
    fichier.write_text("{ cassé", encoding="utf-8")
    assert client.post("/api/claude", json={"action": "relier"}, headers=ECRIRE).status_code == 400
    monkeypatch.setenv("PECULE_DEMO", "1")
    assert client.get("/api/claude").json()["demo"] is True
    assert client.post("/api/claude", json={"action": "retirer"}, headers=ECRIRE).status_code == 400
    assert client.post("/api/claude", json={"action": "effacer"}, headers=ECRIRE).status_code == 422


def test_api_ouvrir_claude_desktop(client, deux_personnes, fichier, claude, monkeypatch):
    ouverts = []
    monkeypatch.setattr(claude_desktop, "ouvrir", lambda: ouverts.append(1))
    assert client.post("/api/claude/ouvrir", headers=ECRIRE).json() == {"ok": True, "relie": False}
    assert ouverts == [1]
    assert client.post("/api/claude/ouvrir", headers=DE_B).status_code == 403 and ouverts == [1]


def test_raccourci_dans_moi_et_preference(client, deux_personnes, fichier, claude):
    moi = client.get("/api/moi").json()
    assert moi["claude_desktop"] is True
    assert client.get("/api/moi", headers={"Tailscale-User-Login": "b@exemple.fr"}).json()["claude_desktop"] is False
    assert client.post("/api/preferences", json={"cle": "raccourci_claude", "valeur": "non"},
                       headers=ECRIRE).status_code == 200
    assert client.get("/api/moi").json()["preferences"]["raccourci_claude"] == "non"
    assert client.post("/api/preferences", json={"cle": "raccourci_claude", "valeur": "peut-être"},
                       headers=ECRIRE).status_code == 400


def test_assistant_dit_si_claude_desktop_est_la(client, deux_personnes, fichier, claude, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert client.get("/api/assistant").json()["desktop"] == {"installe": True, "relie": False}
    assert client.get("/api/assistant", headers={"Tailscale-User-Login": "b@exemple.fr"}).json()["desktop"] == {
        "installe": False, "relie": False}
