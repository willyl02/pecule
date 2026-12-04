"""Notes d'une version GitHub, tirées de CHANGELOG.md (repris de Foulée).

    python packaging/notes_de_version.py 0.2.0 > notes.md

Ce qui précède la ligne « --- » apparaît aussi dans Pécule (Réglages → Mises à jour).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
PIED = """
---
**Installer ou mettre à jour** (déjà installé ? Pécule se met à jour depuis Réglages → Mises à jour)

- **Windows** : télécharge `Pecule-Setup-{version}.exe` ci-dessous et double-clique dessus (pas besoin d'être
  administrateur). Windows peut afficher « Windows a protégé votre ordinateur » (installateur non signé) :
  clique sur « Informations complémentaires », puis « Exécuter quand même ».
- Tes données restent sur ton PC (%LOCALAPPDATA%\\Pecule) : une mise à jour ou une désinstallation n'y touche pas.

Empreintes SHA-256 : voir `SHA256SUMS.txt`.
"""


def _deplier(corps: str) -> str:
    """Une puce coupée sur plusieurs lignes (suite indentée) tient sur une seule : Pécule lit une nouveauté par
    ligne, y compris les versions déjà installées."""
    lignes: list[str] = []
    for ligne in corps.splitlines():
        if lignes and lignes[-1].strip() and ligne[:1].isspace() and ligne.strip() \
                and not re.match(r"\s*[-*+]\s", ligne):
            lignes[-1] = f"{lignes[-1].rstrip()} {ligne.strip()}"
        else:
            lignes.append(ligne)
    return "\n".join(lignes)


def notes(version: str, racine: Path = RACINE) -> str:
    texte = (racine / "CHANGELOG.md").read_text(encoding="utf-8")
    # « ## 0.2.0 » ne doit pas attraper « ## 0.2.0b1 » : rien de collé au numéro
    trouve = re.search(rf"^## \[?{re.escape(version)}\]?(?![\w.])[^\n]*\n(.*?)(?=^## |\Z)", texte, re.S | re.M)
    corps = _deplier(trouve.group(1).strip()) if trouve else f"Pécule {version}."
    return corps + "\n" + PIED.format(version=version)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(notes(sys.argv[1]))
