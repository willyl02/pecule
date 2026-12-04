import pytest
from fastapi.testclient import TestClient

from pecule import db, personnes
from pecule.web.app import create_app

LOCAL = ("127.0.0.1", 50000)


@pytest.fixture
def chemin(tmp_path, monkeypatch):
    monkeypatch.setenv("PECULE_DATA", str(tmp_path / "donnees"))
    return tmp_path / "pecule.db"


@pytest.fixture
def client(chemin):
    """Client sur le PC lui-même (127.0.0.1), sans personne : mode installation."""
    with TestClient(create_app(chemin), base_url="http://127.0.0.1:8771", client=LOCAL) as c:
        yield c


@pytest.fixture
def base(chemin, client):
    """Connexion directe à la base de l'application (pour préparer un cas)."""
    conn = db.connecter(chemin)
    yield conn
    conn.close()


@pytest.fixture
def deux_personnes(base):
    a = personnes.enregistrer(base, id=None, nom="Personne A", logins=["a@exemple.fr"], ce_pc=True)
    b = personnes.enregistrer(base, id=None, nom="Personne B", logins=["b@exemple.fr"], ce_pc=False)
    return {"a": a, "b": b}
