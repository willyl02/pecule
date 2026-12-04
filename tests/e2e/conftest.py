"""Pécule lancé pour de vrai (uvicorn sur un port libre, base vide dans un dossier temporaire) et Chromium.

Sans Chromium, ces tests sont sautés : « uv run playwright install chromium » l'installe.
"""
import os
from pathlib import Path

import pytest

from pecule import desktop
from pecule.web.app import create_app

CHROMIUM_SYSTEME = Path("/opt/pw-browsers/chromium")   # celui des conteneurs de développement, s'il existe


@pytest.fixture(scope="session")
def navigateur():
    sync = pytest.importorskip("playwright.sync_api")
    with sync.sync_playwright() as p:
        essais = [{}]
        chemin = os.environ.get("PECULE_CHROMIUM") or (str(CHROMIUM_SYSTEME) if CHROMIUM_SYSTEME.exists() else None)
        if chemin:
            essais.append({"executable_path": chemin})
        lance = None
        for options in essais:
            try:
                lance = p.chromium.launch(**options)
                break
            except Exception:  # navigateur absent ou d'une autre version : on essaie le suivant
                continue
        if lance is None:
            pytest.skip("Chromium introuvable : uv run playwright install chromium")
        yield lance
        lance.close()


@pytest.fixture
def appli(tmp_path, monkeypatch):
    """L'adresse de Pécule, sur une base vide ; rien n'est écrit hors de tmp_path (sauvegardes comprises)."""
    monkeypatch.setenv("PECULE_DATA", str(tmp_path / "donnees"))
    for variable in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(variable, str(tmp_path / "maison"))
    sock = desktop.reserver_port(0)
    serveur = desktop.ServeurWeb(create_app(), sock)
    serveur.demarrer()
    yield f"http://127.0.0.1:{sock.getsockname()[1]}"
    serveur.arreter()
