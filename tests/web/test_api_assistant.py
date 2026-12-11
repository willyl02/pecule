"""L'API de Claude dans Pécule : messagerie, réglages, clé (jamais renvoyée), analyse à la demande. Sans réseau."""
import pytest
from anthropic.types.beta import BetaMessage

from pecule import assistant

ECRIRE = {"X-Pecule": "1"}
DE_B = {**ECRIRE, "Tailscale-User-Login": "b@exemple.fr"}   # Personne B, depuis son téléphone
CLE = "sk-ant-api03-" + "y" * 40 + "ABCD"


def _reponse(texte):
    return BetaMessage.model_validate({
        "id": "msg_1", "type": "message", "role": "assistant", "model": "claude-opus-5-5",
        "content": [{"type": "text", "text": texte}], "stop_reason": "end_turn", "stop_sequence": None,
        "usage": {"input_tokens": 1, "output_tokens": 1}})


class _Faux:
    def __init__(self):
        self.beta = self.messages = self
        self.requetes = []

    def create(self, **kw):
        self.requetes.append(kw)
        return _reponse(f"Réponse {len(self.requetes)}.")


@pytest.fixture
def faux(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    client = _Faux()
    monkeypatch.setattr(assistant, "fabrique_client", lambda cle: client)
    return client


def test_etat_sans_cle(client, deux_personnes, faux):
    etat = client.get("/api/assistant").json()
    assert etat["cle"] == {"configuree": False, "fin": None, "source": None}
    assert etat["modele"] == "claude-opus-5-5" and etat["nom_modele"] == "Claude Opus 5.5"
    assert [m["id"] for m in etat["modeles"]] == ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5",
                                                   "claude-fable-5-2"]
    assert etat["analyse"] == {"mode": "jamais", "jour": 5, "essai_le": None, "erreur": None}
    assert etat["messages"] == [] and etat["local"] is True
    r = client.post("/api/assistant/messages", json={"texte": "Combien ?"}, headers=ECRIRE)
    assert r.status_code == 400 and "clé" in r.json()["detail"]


def test_cle_enregistree_jamais_renvoyee(client, deux_personnes, faux):
    r = client.put("/api/assistant/cle", json={"cle": CLE}, headers=ECRIRE)
    assert r.status_code == 200 and CLE not in r.text
    assert r.json()["cle"] == {"configuree": True, "fin": "ABCD", "source": "fichier"}
    assert CLE not in client.get("/api/assistant").text
    assert client.put("/api/assistant/cle", json={"cle": "pas une clé"}, headers=ECRIRE).status_code == 400
    assert client.delete("/api/assistant/cle", headers=ECRIRE).json()["cle"]["configuree"] is False


def test_cle_seulement_depuis_le_pc(client, deux_personnes, faux):
    assert client.put("/api/assistant/cle", json={"cle": CLE}, headers=DE_B).status_code == 403
    assert client.delete("/api/assistant/cle", headers=DE_B).status_code == 403
    assert client.get("/api/assistant", headers=DE_B).json()["local"] is False


def test_conversation_par_personne(client, deux_personnes, faux):
    client.put("/api/assistant/cle", json={"cle": CLE}, headers=ECRIRE)
    r = client.post("/api/assistant/messages", json={"texte": "Combien en courses ?"}, headers=ECRIRE).json()
    assert [(m["role"], m["texte"]) for m in r["messages"]] == [("user", "Combien en courses ?"),
                                                                ("assistant", "Réponse 1.")]
    assert [m["texte"] for m in client.get("/api/assistant").json()["messages"]] == ["Combien en courses ?", "Réponse 1."]
    assert client.get("/api/assistant", headers=DE_B).json()["messages"] == []   # chacun sa conversation
    client.post("/api/assistant/messages", json={"texte": "Et B ?"}, headers=DE_B)
    assert client.delete("/api/assistant/messages", headers=ECRIRE).status_code == 200
    assert client.get("/api/assistant").json()["messages"] == []
    assert len(client.get("/api/assistant", headers=DE_B).json()["messages"]) == 2


def test_reglages(client, deux_personnes, faux):
    r = client.put("/api/assistant/reglages", json={"modele": "claude-sonnet-5-5", "mode": "mois", "jour": 3},
                   headers=ECRIRE).json()
    assert r["modele"] == "claude-sonnet-5-5" and r["nom_modele"] == "Claude Sonnet 5.5"
    assert r["analyse"]["mode"] == "mois" and r["analyse"]["jour"] == 3
    assert client.put("/api/assistant/reglages", json={"modele": "autre"}, headers=ECRIRE).status_code == 400
    assert client.put("/api/assistant/reglages", json={"jour": 31}, headers=ECRIRE).status_code in (400, 422)
    # depuis le téléphone aussi : le modèle et la fréquence ne sont pas secrets
    assert client.put("/api/assistant/reglages", json={"mode": "import"}, headers=DE_B).status_code == 200


def test_analyse_a_la_demande_sans_releve(client, deux_personnes, faux):
    client.put("/api/assistant/cle", json={"cle": CLE}, headers=ECRIRE)
    r = client.post("/api/assistant/analyse", json={}, headers=ECRIRE)
    assert r.status_code == 400 and "relevé" in r.json()["detail"]


def test_sans_personne_refuse(client, faux):
    assert client.get("/api/assistant").status_code in (401, 403)
