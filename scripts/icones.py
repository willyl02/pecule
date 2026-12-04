"""Régénère les icônes de l'appli (téléphone, onglet) à partir de pecule/icone.py :
uv run python scripts/icones.py"""
from pathlib import Path

from pecule.icone import dessiner

ICI = Path(__file__).resolve().parent.parent / "pecule" / "static" / "icons"
ICI.mkdir(parents=True, exist_ok=True)
for taille in (192, 512):
    dessiner(taille).save(ICI / f"pecule-{taille}.png", optimize=True)
    dessiner(taille, marge=0.12).save(ICI / f"pecule-{taille}-maskable.png", optimize=True)
fond = dessiner(180, marge=0.08)   # iPhone : pas de transparence
fond.convert("RGB").save(ICI / "apple-touch-icon.png", optimize=True)
dessiner(256).save(ICI / "pecule.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("\n".join(sorted(p.name for p in ICI.iterdir())))
