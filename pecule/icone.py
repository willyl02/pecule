"""L'icône de Rubaro dessinée par Pillow : un « R » blanc sur une pièce d'or (comme le logo de l'interface).
Sert à l'icône près de l'horloge, aux icônes de l'appli sur téléphone (scripts/icones.py) et à l'installateur."""
from __future__ import annotations

from PIL import Image, ImageDraw

OR = (184, 134, 11, 255)        # --accent
LISERE = (241, 213, 138, 220)
BLANC = (255, 255, 255, 255)


def dessiner(taille: int, *, marge: float = 0.0) -> Image.Image:
    """Image carrée RGBA. `marge` (fraction) : fond d'or plein et pièce réduite, pour les icônes « maskable »."""
    f = 8  # dessiné en grand puis réduit : bords lisses
    grand = taille * f
    image = Image.new("RGBA", (grand, grand), (0, 0, 0, 0))
    d = ImageDraw.Draw(image)
    if marge:
        d.rectangle([0, 0, grand, grand], fill=OR)
    u = grand * (1 - 2 * marge) / 32           # le logo est dessiné sur 32 unités
    o = grand * marge

    def p(x: float, y: float) -> tuple[float, float]:
        return o + x * u, o + y * u
    d.ellipse([*p(1, 1), *p(31, 31)], fill=OR)
    d.ellipse([*p(4, 4), *p(28, 28)], outline=LISERE, width=max(1, round(1.2 * u)))
    trait = round(2.8 * u)
    # le « R » : la hampe, la panse (demi-cercle de rayon 4,2 autour de (17,5 ; 13,4)), puis la jambe
    d.line([p(12.6, 23.2), p(12.6, 9.2)], fill=BLANC, width=trait)
    d.line([p(12.6, 9.2), p(17.5, 9.2)], fill=BLANC, width=trait)
    d.line([p(12.6, 17.6), p(17.5, 17.6)], fill=BLANC, width=trait)
    d.line([p(17.2, 17.6), p(20.9, 23.2)], fill=BLANC, width=trait)
    cx, cy = p(17.5, 13.4)
    r = 4.2 * u + trait / 2   # Pillow trace l'épaisseur vers l'intérieur du cadre
    d.arc([cx - r, cy - r, cx + r, cy + r], start=-90, end=90, fill=BLANC, width=trait)
    for x, y in ((12.6, 23.2), (12.6, 9.2), (12.6, 17.6), (17.2, 17.6), (20.9, 23.2)):  # bouts arrondis
        r = trait / 2
        cx, cy = p(x, y)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=BLANC)
    return image.resize((taille, taille), Image.LANCZOS)
