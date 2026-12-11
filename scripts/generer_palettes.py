"""Écrit pecule/static/css/palettes.css à partir de pecule/palettes.py (la source unique des palettes et accents).

    uv run python scripts/generer_palettes.py
"""
from pathlib import Path

from pecule import palettes

if __name__ == "__main__":
    cible = Path(__file__).resolve().parents[1] / "pecule" / "static" / "css" / "palettes.css"
    cible.write_text(palettes.css(), encoding="utf-8")
    print(f"{cible} écrit")
