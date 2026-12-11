"""Les palettes de couleurs et les accents (spec lot 7 § 6.4) : la source unique, leur vérification selon les règles
dataviz et le CSS qui les applique (`scripts/generer_palettes.py` écrit `pecule/static/css/palettes.css`).

Une palette redéfinit les cinq teintes des séries des graphiques (`--serie-1` à `--serie-5`), en clair et en sombre ;
un accent redéfinit `--accent` et `--accent-ink`. Ni les couleurs d'état, ni revenu / dépense, ni les fonds et textes
ne changent. Les calculs suivent le validateur dataviz de référence : distance OKLab × 100, daltonismes simulés par
Machado, Oliveira et Fernandes (2009) à sévérité 1,0 en RVB linéaire, contraste WCAG 2.
"""
from __future__ import annotations

import math
from itertools import pairwise

SURFACES = {"clair": "#fdfcfa", "sombre": "#1c1a16"}
BANDES = {"clair": (0.43, 0.78), "sombre": (0.48, 0.70)}   # clarté OKLCH lisible sur le fond
CHROMA_MIN = 0.10
ECART_DALTONISME = 8
ECART_NORMAL = 15
CONTRASTE_MIN = 3

PALETTES: dict[str, dict] = {
    "pecule": {"libelle": "Pécule",
               "clair": ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"],
               "sombre": ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b"]},
    "ocean": {"libelle": "Océan",
              "clair": ["#1f78b4", "#e8743b", "#14a39a", "#d9a21b", "#8e6bd1"],
              "sombre": ["#4a97d6", "#e8743b", "#1fb5aa", "#c8921a", "#9d80db"]},
    "foret": {"libelle": "Forêt",
              "clair": ["#2e8b57", "#3b78c2", "#c8702a", "#b04f7d", "#c9a227"],
              "sombre": ["#3aa168", "#5b93d6", "#d9822f", "#b9558a", "#b8921f"]},
    "crepuscule": {"libelle": "Crépuscule",
                   "clair": ["#6a4ce2", "#f2a600", "#e0567a", "#2f9fd0", "#e8743b"],
                   "sombre": ["#8a72ec", "#c8921a", "#e2668a", "#3fa9d8", "#e8743b"]},
    "contraste": {"libelle": "Contraste élevé",
                  "clair": ["#1f66c2", "#c4550f", "#00856a", "#9a6b00", "#b8326e"],
                  "sombre": ["#4f97e6", "#e47d3e", "#22b090", "#c09218", "#e46c9f"]},
}

ACCENTS: dict[str, dict] = {
    "or": {"libelle": "Or", "clair": ("#b8860b", "#ffffff"), "sombre": ("#d4a72c", "#13120f")},
    "bleu": {"libelle": "Bleu", "clair": ("#2a6fc2", "#ffffff"), "sombre": ("#5b9be6", "#13120f")},
    "vert": {"libelle": "Vert", "clair": ("#2c8a4f", "#ffffff"), "sombre": ("#4cb876", "#13120f")},
    "violet": {"libelle": "Violet", "clair": ("#7a52cc", "#ffffff"), "sombre": ("#a487ee", "#13120f")},
    "rose": {"libelle": "Rose", "clair": ("#c2407a", "#ffffff"), "sombre": ("#ee7fac", "#13120f")},
    "orange": {"libelle": "Orange", "clair": ("#c45a14", "#ffffff"), "sombre": ("#f08a4b", "#13120f")},
}

# Machado, Oliveira, Fernandes (2009), sévérité 1,0, en RVB linéaire
_DALTONISMES = {
    "protan": ((0.152286, 1.052583, -0.204868), (0.114503, 0.786281, 0.099216), (-0.003882, -0.048116, 1.051998)),
    "deutan": ((0.367322, 0.860646, -0.227968), (0.280085, 0.672501, 0.047413), (-0.011820, 0.042940, 0.968881)),
    "tritan": ((1.255528, -0.076749, -0.178779), (-0.078411, 0.930809, 0.147602), (0.004733, 0.691367, 0.303900)),
}


def _lineaire(hex_: str) -> tuple[float, float, float]:
    h = hex_.lstrip("#")
    canaux = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in canaux)


def _oklab(rvb: tuple[float, float, float]) -> tuple[float, float, float]:
    r, g, b = rvb
    l = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l, m, s = (math.copysign(abs(x) ** (1 / 3), x) for x in (l, m, s))
    return (0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
            1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
            0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s)


def _simuler(rvb, vision: str):
    if vision == "normale":
        return rvb
    matrice = _DALTONISMES[vision]
    return tuple(min(1.0, max(0.0, sum(c * v for c, v in zip(ligne, rvb)))) for ligne in matrice)


def ecart(a: str, b: str, vision: str = "normale") -> float:
    """Distance OKLab × 100 entre deux couleurs, vues normalement ou avec un daltonisme simulé."""
    if vision != "normale" and vision not in _DALTONISMES:
        raise ValueError(f"Vision inconnue : {vision}.")
    pa, pb = (_oklab(_simuler(_lineaire(x), vision)) for x in (a, b))
    return 100 * math.dist(pa, pb)


def contraste(a: str, b: str) -> float:
    """Rapport de contraste WCAG 2 entre deux couleurs."""
    def luminance(x):
        r, g, b_ = _lineaire(x)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b_
    claire, foncee = sorted((luminance(a), luminance(b)), reverse=True)
    return (claire + 0.05) / (foncee + 0.05)


def _clarte_chroma(hex_: str) -> tuple[float, float]:
    l, a, b = _oklab(_lineaire(hex_))
    return l, math.hypot(a, b)


def verifier_palette(nom: str) -> list[str]:
    """Les problèmes de la palette, en clair et en sombre (vide si elle passe)."""
    palette = PALETTES[nom]
    problemes = []
    for mode in ("clair", "sombre"):
        teintes = palette[mode]
        if len(teintes) != 5:
            problemes.append(f"{mode} : il faut cinq teintes")
            continue
        bas, haut = BANDES[mode]
        for t in teintes:
            clarte, chroma = _clarte_chroma(t)
            if not bas <= clarte <= haut:
                problemes.append(f"{mode} : {t} a une clarté de {clarte:.2f} (hors de {bas}–{haut})")
            if chroma < CHROMA_MIN:
                problemes.append(f"{mode} : {t} est trop terne ({chroma:.3f})")
            if nom == "contraste" and contraste(t, SURFACES[mode]) < CONTRASTE_MIN:
                problemes.append(f"{mode} : {t} contraste à {contraste(t, SURFACES[mode]):.2f} avec le fond")
        for a, b in pairwise(teintes):
            for vision in ("protan", "deutan"):
                if (e := ecart(a, b, vision)) < ECART_DALTONISME:
                    problemes.append(f"{mode} : {a} et {b} se confondent en {vision} ({e:.1f})")
            if (e := ecart(a, b)) < ECART_NORMAL:
                problemes.append(f"{mode} : {a} et {b} se confondent en vision normale ({e:.1f})")
    return problemes


def verifier_accent(nom: str) -> list[str]:
    """Les problèmes de l'accent, en clair et en sombre (vide s'il passe)."""
    problemes = []
    for mode in ("clair", "sombre"):
        accent, encre = ACCENTS[nom][mode]
        if (c := contraste(accent, SURFACES[mode])) < CONTRASTE_MIN:
            problemes.append(f"{mode} : l'accent {accent} contraste à {c:.2f} avec le fond")
        if (c := contraste(encre, accent)) < CONTRASTE_MIN:
            problemes.append(f"{mode} : le texte {encre} contraste à {c:.2f} sur l'accent")
    return problemes


def _bloc(selecteur: str, declarations: str) -> str:
    return f"{selecteur} {{ {declarations} }}\n"


def css() -> str:
    """Le CSS des palettes et des accents (sauf « pecule » et « or », qui sont ceux d'app.css)."""
    sortie = ["/* Généré par scripts/generer_palettes.py à partir de pecule/palettes.py : ne pas modifier à la main. */\n"]

    def regles(attribut: str, valeur: str, clair: str, sombre: str) -> None:
        racine = f':root[{attribut}="{valeur}"]'
        sortie.append(_bloc(racine, clair))
        sortie.append("@media (prefers-color-scheme: dark) {\n  "
                      + _bloc(f'{racine}:where(:not([data-theme="light"]))', sombre) + "}\n")
        sortie.append(_bloc(f'{racine}[data-theme="dark"]', sombre))

    def series(teintes):
        return " ".join(f"--serie-{i + 1}: {t};" for i, t in enumerate(teintes))

    for nom, p in PALETTES.items():
        if nom != "pecule":
            regles("data-palette", nom, series(p["clair"]), series(p["sombre"]))
    for nom, a in ACCENTS.items():
        if nom != "or":
            regles("data-accent", nom, f"--accent: {a['clair'][0]}; --accent-ink: {a['clair'][1]};",
                   f"--accent: {a['sombre'][0]}; --accent-ink: {a['sombre'][1]};")
    return "".join(sortie)
