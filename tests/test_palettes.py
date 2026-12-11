"""Les palettes de couleurs et les accents : source unique, vérification dataviz, CSS généré (spec lot 7 § 6.4)."""
import re
from pathlib import Path

import pytest

from pecule import palettes

RACINE = Path(__file__).resolve().parents[1]


def test_ecart_et_contraste_de_reference():
    """Valeurs du validateur dataviz de référence (simulation de Machado à sévérité 1, OKLab × 100)."""
    assert palettes.ecart("#f2a600", "#00b894", "protan") == pytest.approx(11.8, abs=0.2)
    assert palettes.ecart("#ee7fac", "#f2a600") == pytest.approx(20.5, abs=0.2)
    assert palettes.ecart("#d28e05", "#00a888", "protan") == pytest.approx(11.1, abs=0.2)
    assert palettes.contraste("#f2a600", "#fdfcfa") == pytest.approx(2.0, abs=0.05)
    assert palettes.contraste("#000000", "#ffffff") == pytest.approx(21.0)


def test_noms_et_libelles():
    assert list(palettes.PALETTES) == ["pecule", "ocean", "foret", "crepuscule", "contraste"]
    assert [p["libelle"] for p in palettes.PALETTES.values()] == ["Pécule", "Océan", "Forêt", "Crépuscule",
                                                                   "Contraste élevé"]
    assert list(palettes.ACCENTS) == ["or", "bleu", "vert", "violet", "rose", "orange"]
    assert [a["libelle"] for a in palettes.ACCENTS.values()] == ["Or", "Bleu", "Vert", "Violet", "Rose", "Orange"]


@pytest.mark.parametrize("nom", list(palettes.PALETTES))
def test_chaque_palette_passe(nom):
    assert palettes.verifier_palette(nom) == []


@pytest.mark.parametrize("nom", list(palettes.ACCENTS))
def test_chaque_accent_passe(nom):
    assert palettes.verifier_accent(nom) == []


def test_contraste_eleve_au_moins_3():
    p = palettes.PALETTES["contraste"]
    for mode in ("clair", "sombre"):
        for teinte in p[mode]:
            assert palettes.contraste(teinte, palettes.SURFACES[mode]) >= 3, (mode, teinte)


def test_palette_pecule_egale_app_css():
    css = (RACINE / "pecule/static/css/app.css").read_text(encoding="utf-8")
    p = palettes.PALETTES["pecule"]
    clair = re.search(r"--serie-1: (#\w+); --serie-2: (#\w+); --serie-3: (#\w+); --serie-4: (#\w+); --serie-5: (#\w+)", css)
    assert list(clair.groups()) == p["clair"]
    assert all(f"--serie-{i + 1}: {t}" in css for i, t in enumerate(p["sombre"]))
    assert f"--accent: {palettes.ACCENTS['or']['clair'][0]}" in css
    assert f"--accent: {palettes.ACCENTS['or']['sombre'][0]}" in css


def test_une_mauvaise_palette_echoue(monkeypatch):
    monkeypatch.setitem(palettes.PALETTES, "grise", {"libelle": "Grise", "clair": ["#257de0"] * 5,
                                                      "sombre": ["#338ced"] * 5})
    problemes = palettes.verifier_palette("grise")
    assert any("protan" in x for x in problemes) and any("normale" in x for x in problemes)


def test_css_a_jour():
    assert palettes.css() == (RACINE / "pecule/static/css/palettes.css").read_text(encoding="utf-8")


def test_css_lie_dans_index():
    html = (RACINE / "pecule/static/index.html").read_text(encoding="utf-8")
    assert html.index("/static/css/app.css") < html.index("/static/css/palettes.css")
