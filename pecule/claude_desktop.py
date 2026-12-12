"""Claude Desktop : où il range sa configuration, et comment y ajouter (ou retirer) Pécule (adapté de Foulée).

Claude Desktop lance lui-même le connecteur de Pécule (« python -m pecule --mcp »), d'après son fichier
claude_desktop_config.json. Selon la version installée, ce fichier n'est pas au même endroit : la version « paquet »
de Windows (Microsoft Store / MSIX) lit %LOCALAPPDATA%\\Claude-Data\\claude_<paquet>\\, les autres %APPDATA%\\Claude.
On écrit dans tous les fichiers existants : c'est sans risque, et on est sûr de toucher le bon.

Claude Desktop réécrit ce fichier quand il se ferme : il doit être fermé pendant la modification.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from . import config

CLAUDE_DATA = "Claude-Data"
SERVEUR = "pecule"
NOM_DU_FICHIER = "claude_desktop_config.json"


def chemins_config() -> list[Path]:
    """Emplacements possibles du fichier de configuration, le plus probable d'abord."""
    chemins: list[Path] = []
    if sys.platform == "win32":
        local, roaming = os.environ.get("LOCALAPPDATA"), os.environ.get("APPDATA")
        if local:
            chemins += [d / NOM_DU_FICHIER for d in sorted((Path(local) / CLAUDE_DATA).glob("claude_*")) if d.is_dir()]
        if roaming:
            chemins.append(Path(roaming) / "Claude" / NOM_DU_FICHIER)
        if local:
            chemins += [p / "LocalCache" / "Roaming" / "Claude" / NOM_DU_FICHIER
                        for p in sorted((Path(local) / "Packages").glob("Claude_*"))]
    elif sys.platform == "darwin":
        chemins.append(Path.home() / "Library" / "Application Support" / "Claude" / NOM_DU_FICHIER)
    else:
        chemins.append(Path.home() / ".config" / "Claude" / NOM_DU_FICHIER)
    return chemins


def _cibles() -> list[Path]:
    """Fichiers à modifier : ceux qui existent, plus celui de la version « paquet » s'il n'existe pas encore."""
    candidats = chemins_config()
    cibles = [p for p in candidats if p.exists() or p.parent.parent.name == CLAUDE_DATA]
    return cibles or candidats[:1]


def est_installe() -> bool:
    """Claude Desktop semble installé (un de ses dossiers existe)."""
    return any(p.parent.exists() for p in chemins_config())


def python_pour_mcp() -> str:
    """L'interpréteur que Claude Desktop lancera : python.exe, jamais pythonw.exe ni Pecule.exe (programmes sans
    console : le connecteur a besoin de son entrée et de sa sortie standard)."""
    executable = Path(sys.executable)
    if executable.name.lower() in ("pythonw.exe", "pecule.exe") and executable.with_name("python.exe").exists():
        return str(executable.with_name("python.exe"))
    return str(executable)


def entree() -> dict:
    env = {"PYTHONUTF8": "1"}
    # le dossier des données se retrouve tout seul ; on ne le fige que s'il est imposé par l'environnement
    if os.environ.get("PECULE_DATA"):
        env["PECULE_DATA"] = os.environ["PECULE_DATA"]
    return {"command": python_pour_mcp(), "args": ["-m", "pecule", "--mcp"], "env": env}


def _lancer(commande: list[str], delai: float = 30) -> str:
    """Lance une commande Windows sans fenêtre et rend sa sortie ("" en cas d'échec)."""
    try:
        r = subprocess.run(commande, capture_output=True, timeout=delai,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return ""
    return r.stdout.decode("utf-8", errors="replace") + r.stderr.decode("utf-8", errors="replace")


def est_ouvert() -> bool:
    if sys.platform != "win32":
        return False
    return "claude.exe" in _lancer(["tasklist", "/FI", "IMAGENAME eq claude.exe", "/NH"]).lower()


def fermer() -> None:
    """Ferme Claude Desktop (et Claude Code s'il tourne sous le même nom)."""
    if sys.platform == "win32":
        _lancer(["taskkill", "/IM", "claude.exe", "/F"])


def lire(chemin: Path) -> dict | None:
    """Le contenu du fichier ({} s'il est absent ou vide) ; None s'il n'est pas un objet JSON valide."""
    texte = chemin.read_text(encoding="utf-8-sig").strip() if chemin.exists() else ""   # tolère un BOM
    if not texte:
        return {}
    try:
        donnees = json.loads(texte)
    except json.JSONDecodeError:
        return None
    return donnees if isinstance(donnees, dict) else None


def _meme_chemin(a: str | Path, b: str | Path) -> bool:
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def _est_le_mien(valeur: object) -> bool:
    if not isinstance(valeur, dict) or not isinstance(valeur.get("command"), str):
        return False
    attendu = entree()
    return _meme_chemin(valeur["command"], attendu["command"]) and valeur.get("args") == attendu["args"]


def _relie(contenus: list[dict | None]) -> bool:
    serveurs = [c.get("mcpServers") for c in contenus if c is not None]
    return any(isinstance(s, dict) and _est_le_mien(s.get(SERVEUR)) for s in serveurs)


def relie() -> bool:
    """Pécule est dans la configuration de Claude Desktop (sans regarder s'il est ouvert : rapide)."""
    return _relie([lire(p) for p in chemins_config() if p.exists()])


def ouvrir() -> None:
    """Ouvre Claude Desktop (le raccourci de l'en-tête, la tuile Demander à Claude sans clé d'API)."""
    if not est_installe():
        raise ValueError("Claude Desktop n'est pas installé sur ce PC : installe-le depuis claude.ai/download.")
    try:
        if sys.platform == "win32":
            os.startfile("claude://")   # l'adresse que Claude Desktop déclare à Windows, version paquet comprise
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-a", "Claude"])
        else:
            subprocess.Popen(["xdg-open", "claude://"])
    except OSError as e:
        raise ValueError(f"Pécule n'a pas pu ouvrir Claude Desktop ({e}). Ouvre-le depuis le menu Démarrer.") from e


def etat() -> dict:
    existants = [p for p in chemins_config() if p.exists()]
    contenus = [lire(p) for p in existants]
    return {
        "installe": est_installe(), "ouvert": est_ouvert(),
        "relie": _relie(contenus),
        "config_invalide": any(c is None or not isinstance(c.get("mcpServers", {}), dict) for c in contenus),
        "chemin": str((existants or _cibles())[0]),
    }


def ecrire(*, retirer: bool = False, seulement_le_mien: bool = False) -> dict:
    """Ajoute (ou retire) Pécule dans chaque fichier de configuration de Claude Desktop. Un fichier JSON invalide
    arrête tout avant la moindre écriture (ValueError). Une copie horodatée est faite avant de modifier un fichier.

    seulement_le_mien (désinstallation) : ne retire l'entrée que si elle lance cette installation-ci."""
    if config.est_demo():
        raise ValueError("En démonstration, Pécule ne touche pas à Claude Desktop.")
    a_ecrire = []
    for chemin in _cibles():
        if retirer and not chemin.exists():
            continue
        contenu = lire(chemin)
        if contenu is None or not isinstance(contenu.get("mcpServers", {}), dict):
            raise ValueError(f"{chemin} n'est pas un JSON valide pour Claude Desktop : Pécule n'y touche pas.")
        a_ecrire.append((chemin, contenu))
    modifies, copies = [], []
    for chemin, contenu in a_ecrire:
        serveurs = contenu.setdefault("mcpServers", {})
        if retirer:
            if SERVEUR not in serveurs or (seulement_le_mien and not _est_le_mien(serveurs[SERVEUR])):
                continue   # rien à retirer, ou une autre installation de Pécule
            del serveurs[SERVEUR]
        else:
            serveurs[SERVEUR] = entree()
        chemin.parent.mkdir(parents=True, exist_ok=True)
        if chemin.exists():
            copie = chemin.with_name(f"{chemin.name}.{datetime.now():%Y%m%d-%H%M%S}.bak")
            copie.write_bytes(chemin.read_bytes())
            copies.append(str(copie))
        chemin.write_text(json.dumps(contenu, indent=2, ensure_ascii=False), encoding="utf-8")   # UTF-8 sans BOM
        modifies.append(str(chemin))
    return {"modifies": modifies, "copies": copies}
