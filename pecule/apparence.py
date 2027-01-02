"""L'Apparence (spec lot 9 § 6.5) : un style pour le thème clair, un pour le sombre, prêts ou personnalisés.

Un style ne donne que quatre couleurs (fond de la page, cartes, texte, accent) ; les autres jetons d'`app.css` en sont
tirés par mélange (méthode reprise de Foulée), en Python ici pour les contrôles et en JavaScript
(`static/js/apparence.js`) pour l'écran : les deux calculs doivent rester identiques. Le style « pecule » de chaque
thème est celui d'`app.css` : rien n'est posé en ligne.

Un style est lisible quand le texte contraste au moins à 4,5 sur les cartes et sur le fond, l'accent, les revenus,
les dépenses et les alertes au moins à 3 sur les cartes, le texte d'un bouton d'accent au moins à 3 sur l'accent, et
quand chaque série de la palette des graphiques garde au moins 90 % du contraste qu'elle a sur le style Rubaro (les
palettes du lot 7 sont réglées pour ce fond-là).
"""
from __future__ import annotations

import math
import re

from . import palettes

CHAMPS = ("page", "surface", "ink", "accent")
MODES = ("clair", "sombre")
TEXTE_MIN, MARQUE_MIN, SERIES_PART = 4.5, 3.0, 0.9
ENCRES_ACCENT = ("#ffffff", "#13120f")


def _style(libelle: str, indice: str, page: str, surface: str, ink: str, accent: str) -> dict:
    return {"libelle": libelle, "indice": indice, "base": {"page": page, "surface": surface, "ink": ink, "accent": accent}}


STYLES: dict[str, dict[str, dict]] = {
    "clair": {
        "pecule": _style("Rubaro", "Les couleurs d'origine de Rubaro.", "#f4f3ef", "#fdfcfa", "#1d1b16", "#b8860b"),
        "sable": _style("Sable", "Tons chauds, crème et terre cuite.", "#f3eee5", "#fffdf8", "#2b2118", "#c2410c"),
        "ciel": _style("Ciel", "Bleu clair et frais.", "#edf2f8", "#fbfdff", "#14213a", "#2563c9"),
        "contraste": _style("Contraste", "Blanc et noir francs, pour le plein soleil.", "#ececec", "#ffffff",
                            "#000000", "#c8102e"),
    },
    "sombre": {
        "pecule": _style("Rubaro", "Les couleurs d'origine de Rubaro.", "#13120f", "#1c1a16", "#ece8df", "#d4a72c"),
        "ardoise": _style("Ardoise", "Gris bleuté, accent bleu.", "#11151c", "#1a202b", "#e6eaf2", "#4f8ef7"),
        "encre": _style("Encre", "Noir profond : économe sur les écrans OLED.", "#000000", "#101010", "#f2f2f2",
                        "#e5384c"),
        "braise": _style("Braise", "Brun chaud, accent orangé.", "#17120e", "#221b15", "#f0e8df", "#e07a3a"),
    },
}
ETATS = {
    "clair": {"revenu": "#1e7a3a", "depense": "#b02a2a", "good": "#1e7a3a", "bad": "#b02a2a", "warn": "#a86b00"},
    "sombre": {"revenu": "#3fb36a", "depense": "#e66767", "good": "#3fb36a", "bad": "#e66767", "warn": "#e0a72e"},
}
# Les couleurs des thèmes du menu (celles d'app.css), à lire sur le fond de la page
THEMES_MENU = {
    "clair": {"quotidien": "#2767c0", "comptes": "#1d7a58", "budget": "#a94e08", "credits": "#ad356c",
              "comprendre": "#6a50c0", "maison": "#0c7585"},
    "sombre": {"quotidien": "#7aaef0", "comptes": "#5cc39b", "budget": "#ef9a5c", "credits": "#ee86b0",
               "comprendre": "#ab97f2", "maison": "#57c2d1"},
}
_NOMS_ETATS = (("revenu", "Les revenus"), ("depense", "Les dépenses"), ("warn", "Les alertes"))
_HEX = re.compile(r"^#[0-9a-f]{6}$")


def _rvb(x: str) -> list[int]:
    return [int(x[i:i + 2], 16) for i in (1, 3, 5)]


def melanger(a: str, b: str, t: float) -> str:
    """De a vers b (t = 0 : a ; 1 : b), arrondi au plus proche, 0,5 vers le haut (comme Math.round)."""
    return "#" + "".join(f"{max(0, min(255, math.floor(x + (y - x) * t + 0.5))):02x}" for x, y in zip(_rvb(a), _rvb(b)))


def encre_accent(accent: str) -> str:
    return max(ENCRES_ACCENT, key=lambda e: palettes.contraste(e, accent))


def _lisible(couleur: str, page: str, ink: str) -> str:
    """La couleur, rapprochée du texte par dixièmes tant qu'elle se lit mal sur le fond de la page."""
    return next((essai for i in range(10)
                 if palettes.contraste(essai := melanger(couleur, ink, i / 10), page) >= TEXTE_MIN), ink)


def jetons(base: dict, sombre: bool) -> dict[str, str]:
    """Les jetons de la feuille de style tirés des quatre couleurs d'un style."""
    page, surface, ink, accent = (base[c] for c in CHAMPS)
    return {
        "--page": page, "--surface": surface,
        "--surface-2": melanger(surface, ink, 0.05) if sombre else melanger(surface, page, 0.6),
        "--ink": ink,
        "--ink-2": melanger(ink, surface, 0.27 if sombre else 0.3),
        "--muted": melanger(ink, surface, 0.45 if sombre else 0.48),
        "--hair": melanger(ink, surface, 0.86 if sombre else 0.87),
        "--base": melanger(ink, surface, 0.78 if sombre else 0.76),
        "--btn-ink": ink, "--btn-text": page if sombre else surface,
        "--accent": accent, "--accent-ink": encre_accent(accent),
        **{f"--th-{nom}": _lisible(c, page, ink) for nom, c in THEMES_MENU["sombre" if sombre else "clair"].items()},
    }


def _nombre(c: float) -> str:
    return f"{c:.1f}".replace(".", ",")


def verifier(base: dict, mode: str, palette: str) -> list[str]:
    """Ce qui rend le style illisible (vide : il est lisible)."""
    surface, page, ink, accent = base["surface"], base["page"], base["ink"], base["accent"]
    problemes = []
    if (c := palettes.contraste(ink, surface)) < TEXTE_MIN:
        problemes.append(f"Le texte est trop pâle sur les cartes : contraste {_nombre(c)}, il faut 4,5.")
    if (c := palettes.contraste(ink, page)) < TEXTE_MIN:
        problemes.append(f"Le texte est trop pâle sur le fond : contraste {_nombre(c)}, il faut 4,5.")
    if (c := palettes.contraste(accent, surface)) < MARQUE_MIN:
        problemes.append(f"L'accent ressort trop peu sur les cartes : contraste {_nombre(c)}, il faut 3.")
    if (c := palettes.contraste(encre_accent(accent), accent)) < MARQUE_MIN:
        problemes.append(f"Le texte des boutons d'accent est peu lisible : contraste {_nombre(c)}, il faut 3.")
    for cle, nom in _NOMS_ETATS:
        if (c := palettes.contraste(ETATS[mode][cle], surface)) < MARQUE_MIN:
            problemes.append(f"{nom} ressortent trop peu sur les cartes : contraste {_nombre(c)}, il faut 3.")
    reference = STYLES[mode]["pecule"]["base"]["surface"]
    for i, teinte in enumerate(palettes.PALETTES[palette][mode], start=1):
        attendu = palettes.contraste(teinte, reference)
        if (c := palettes.contraste(teinte, surface)) < SERIES_PART * attendu:
            problemes.append(f"La couleur {i} des graphiques ressort moins bien que sur le style Rubaro : contraste"
                             f" {_nombre(c)} au lieu de {_nombre(attendu)}.")
    return problemes


def base_de(valeur: dict | None, mode: str) -> dict | None:
    """Les quatre couleurs du style choisi pour un thème ; None : le style Rubaro (celui d'app.css)."""
    if not isinstance(valeur, dict):
        return None
    choix = valeur.get(mode) or "pecule"
    if choix == "perso":
        perso = valeur.get(f"perso_{mode}")
        if isinstance(perso, dict) and all(isinstance(perso.get(c), str) and _HEX.match(perso[c]) for c in CHAMPS):
            return {c: perso[c] for c in CHAMPS}
        return None
    if choix == "pecule" or choix not in STYLES[mode]:
        return None
    return dict(STYLES[mode][choix]["base"])


def couleurs(perso) -> dict:
    if not isinstance(perso, dict) or any(c not in perso for c in CHAMPS):
        raise ValueError("Choisis les quatre couleurs du style personnalisé.")
    sortie = {}
    for c in CHAMPS:
        x = perso[c].lower() if isinstance(perso[c], str) else perso[c]
        if not isinstance(x, str) or not _HEX.match(x):
            raise ValueError(f"Couleur refusée : {perso[c]}.")
        sortie[c] = x
    return sortie


def valider(valeur, palette: str) -> dict:
    """La préférence `apparence` à enregistrer, normalisée ; ValueError avec le premier problème sinon."""
    if not isinstance(valeur, dict):
        raise ValueError("L'apparence est un objet {clair, sombre, perso_clair, perso_sombre}.")
    for cle in valeur:
        if cle not in ("clair", "sombre", "perso_clair", "perso_sombre"):
            raise ValueError(f"Réglage d'apparence inconnu : {cle}.")
    resultat: dict = {}
    for mode in MODES:
        choix = valeur.get(mode)
        if choix is None:
            continue
        if choix != "perso" and choix not in STYLES[mode]:
            raise ValueError(f"Style inconnu : {choix}.")
        resultat[mode] = choix
    for mode in MODES:
        cle = f"perso_{mode}"
        if valeur.get(cle) is not None or resultat.get(mode) == "perso":
            lues = couleurs(valeur.get(cle))
            if resultat.get(mode) == "perso" and (problemes := verifier(lues, mode, palette)):
                raise ValueError(problemes[0])
            resultat[cle] = lues
    return resultat


def catalogue() -> dict:
    return {mode: [{"id": i, **s} for i, s in STYLES[mode].items()] for mode in MODES}
