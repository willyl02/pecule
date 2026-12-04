"""Dossier de données, chemin de la base, port."""
from __future__ import annotations

import os
import sys
from pathlib import Path

PORT = 8771
HOTE = "127.0.0.1"


def dossier_donnees() -> Path:
    """%LOCALAPPDATA%\\Pecule sous Windows, ~/.local/share/pecule ailleurs ; PECULE_DATA l'emporte.
    Le dossier est créé s'il n'existe pas."""
    force = os.environ.get("PECULE_DATA")
    if force:
        dossier = Path(force)
    elif sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA")
        dossier = (Path(base) if base else Path.home() / "AppData" / "Local") / "Pecule"
    else:
        dossier = Path.home() / ".local" / "share" / "pecule"
    dossier.mkdir(parents=True, exist_ok=True)
    return dossier


def chemin_base() -> Path:
    return dossier_donnees() / "pecule.db"


def est_demo() -> bool:
    """Mode démo (pecule --demo) : une base temporaire remplie par le foyer fictif."""
    return os.environ.get("PECULE_DEMO") == "1"


def port() -> int:
    """Le port où l'application écoute (le suivant si 8771 était pris au démarrage)."""
    try:
        return int(os.environ.get("PECULE_PORT") or PORT)
    except ValueError:
        return PORT


RACINE_PROJET = Path(__file__).resolve().parent.parent


def est_installe() -> bool:
    """Installé comme une application (Pecule-Setup.exe) plutôt que lancé depuis le dossier du projet."""
    return not (RACINE_PROJET / "pyproject.toml").exists()
