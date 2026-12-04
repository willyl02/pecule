import pytest

from pecule import config, db


@pytest.fixture
def conn(tmp_path, monkeypatch):
    """Base migrée dans un dossier temporaire ; PECULE_DATA pointe dessus."""
    monkeypatch.setenv("PECULE_DATA", str(tmp_path / "donnees"))
    connexion = db.connecter(config.chemin_base())
    db.migrer(connexion)
    yield connexion
    connexion.close()
