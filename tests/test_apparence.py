"""L'Apparence (spec lot 9 § 6.5) : styles, jetons tirés de quatre couleurs, contrôles de lisibilité."""
import re
from pathlib import Path

import pytest

from pecule import apparence, palettes

CSS = (Path(__file__).parents[1] / "pecule" / "static" / "css" / "app.css").read_text(encoding="utf-8")


def _bloc(selecteur):
    debut = CSS.index(selecteur + " {")
    return CSS[debut:CSS.index("}", debut)]


def _var(bloc, nom):
    return re.search(rf"{re.escape(nom)}:\s*(#[0-9a-f]{{6}})", bloc).group(1)


@pytest.mark.parametrize("mode, selecteur", [("clair", ":root"), ("sombre", ':root[data-theme="dark"]')])
def test_style_pecule_et_etats_egalent_app_css(mode, selecteur):
    bloc = _bloc(selecteur)
    base = apparence.STYLES[mode]["pecule"]["base"]
    assert base == {"page": _var(bloc, "--page"), "surface": _var(bloc, "--surface"), "ink": _var(bloc, "--ink"),
                    "accent": _var(bloc, "--accent")}
    etats = apparence.ETATS[mode]
    for cle, nom in (("revenu", "--revenu"), ("depense", "--depense"), ("good", "--good"), ("bad", "--bad"),
                     ("warn", "--warn")):
        assert etats[cle] == _var(bloc, nom), cle
    for theme, couleur in apparence.THEMES_MENU[mode].items():
        assert couleur == _var(bloc, f"--th-{theme}"), theme


def test_noms_des_styles():
    assert list(apparence.STYLES["clair"]) == ["pecule", "sable", "ciel", "contraste"]
    assert list(apparence.STYLES["sombre"]) == ["pecule", "ardoise", "encre", "braise"]
    assert [s["libelle"] for s in apparence.STYLES["sombre"].values()] == ["Pécule", "Ardoise", "Encre", "Braise"]


@pytest.mark.parametrize("mode", ["clair", "sombre"])
@pytest.mark.parametrize("palette", list(palettes.PALETTES))
def test_chaque_style_pret_passe(mode, palette):
    for nom, s in apparence.STYLES[mode].items():
        assert apparence.verifier(s["base"], mode, palette) == [], nom


def test_jetons_de_reference():
    j = apparence.jetons({"page": "#000000", "surface": "#ffffff", "ink": "#000000", "accent": "#ffffff"}, False)
    assert j["--surface-2"] == "#666666" and j["--ink-2"] == "#4d4d4d" and j["--btn-text"] == "#ffffff"
    assert j["--accent-ink"] == "#13120f" and j["--accent"] == "#ffffff" and j["--btn-ink"] == "#000000"
    s = apparence.jetons({"page": "#000000", "surface": "#000000", "ink": "#ffffff", "accent": "#000000"}, True)
    assert s["--surface-2"] == "#0d0d0d" and s["--btn-text"] == "#000000" and s["--accent-ink"] == "#ffffff"
    assert set(j) == {"--page", "--surface", "--surface-2", "--ink", "--ink-2", "--muted", "--hair", "--base",
                      "--btn-ink", "--btn-text", "--accent", "--accent-ink",
                      *(f"--th-{nom}" for nom in apparence.THEMES_MENU["clair"])}


@pytest.mark.parametrize("mode", ["clair", "sombre"])
def test_les_themes_du_menu_se_lisent_sur_tous_les_styles(mode):
    bases = [s["base"] for s in apparence.STYLES[mode].values()]
    # un fond choisi à la main, plus gris que les nôtres : la couleur se rapproche du texte jusqu'à se lire
    gris = {"clair": ("#b8b8b8", "#000000"), "sombre": ("#4a4a4a", "#ffffff")}[mode]
    bases.append({"page": gris[0], "surface": gris[0], "ink": gris[1], "accent": "#b8860b"})
    for base in bases:
        j = apparence.jetons(base, mode == "sombre")
        for nom, couleur in apparence.THEMES_MENU[mode].items():
            assert palettes.contraste(j[f"--th-{nom}"], base["page"]) >= 4.5, (base["page"], nom)
    assert [j[f"--th-{n}"] for n in apparence.THEMES_MENU[mode]] != list(apparence.THEMES_MENU[mode].values())
    pecule = apparence.jetons(apparence.STYLES[mode]["pecule"]["base"], mode == "sombre")
    assert [pecule[f"--th-{n}"] for n in apparence.THEMES_MENU[mode]] == list(apparence.THEMES_MENU[mode].values())


def test_un_texte_pale_est_refuse():
    base = {**apparence.STYLES["clair"]["pecule"]["base"], "ink": "#bbbbbb"}
    probleme = apparence.verifier(base, "clair", "pecule")[0]
    assert re.fullmatch(r"Le texte est trop pâle sur les cartes : contraste 1,\d, il faut 4,5\.", probleme)


def test_accent_et_etats_controles():
    base = {**apparence.STYLES["clair"]["pecule"]["base"], "accent": "#f5f0e0"}
    assert any(p.startswith("L'accent ressort trop peu sur les cartes") for p in apparence.verifier(base, "clair", "pecule"))
    sombre = {"page": "#5a5a5a", "surface": "#6a6a6a", "ink": "#ffffff", "accent": "#ffd75e"}
    problemes = apparence.verifier(sombre, "sombre", "pecule")
    assert any(p.startswith("Les dépenses ressortent trop peu") for p in problemes)


def test_series_regle_des_90_pour_cent():
    base = {"page": "#101010", "surface": "#3a3a3a", "ink": "#ffffff", "accent": "#ffd75e"}
    problemes = apparence.verifier(base, "sombre", "pecule")
    assert any(re.match(r"La couleur 1 des graphiques ressort moins bien que sur le style Pécule : contraste \d,\d au"
                        r" lieu de \d,\d\.", p) for p in problemes)


def test_base_de():
    assert apparence.base_de(None, "clair") is None
    assert apparence.base_de({"clair": "pecule"}, "clair") is None
    assert apparence.base_de({"sombre": "encre"}, "sombre") == apparence.STYLES["sombre"]["encre"]["base"]
    perso = {"page": "#f0f0f0", "surface": "#ffffff", "ink": "#111111", "accent": "#225599"}
    assert apparence.base_de({"clair": "perso", "perso_clair": perso}, "clair") == perso
    assert apparence.base_de({"clair": "perso"}, "clair") is None


def test_valider():
    perso = {"page": "#F0F0F0", "surface": "#ffffff", "ink": "#111111", "accent": "#225599"}
    v = apparence.valider({"clair": "perso", "sombre": "ardoise", "perso_clair": perso}, "pecule")
    assert v == {"clair": "perso", "sombre": "ardoise", "perso_clair": {**perso, "page": "#f0f0f0"}}


@pytest.mark.parametrize("valeur, message", [
    ({"clair": "fluo"}, "Style inconnu : fluo."),
    ({"sombre": "sable"}, "Style inconnu : sable."),
    ({"clair": "perso"}, "Choisis les quatre couleurs du style personnalisé."),
    ({"clair": "perso", "perso_clair": {"page": "#fff", "surface": "#ffffff", "ink": "#111111", "accent": "#225599"}},
     "Couleur refusée : #fff."),
    ({"clair": "perso", "perso_clair": {"page": "#ffffff", "surface": "#ffffff", "ink": "#cccccc", "accent": "#225599"}},
     "Le texte est trop pâle"),
    ({"autre": "x"}, "Réglage d'apparence inconnu : autre."),
    ("pecule", "L'apparence est un objet"),
])
def test_valider_refuse(valeur, message):
    with pytest.raises(ValueError, match=re.escape(message)):
        apparence.valider(valeur, "pecule")


def test_catalogue():
    c = apparence.catalogue()
    assert [s["id"] for s in c["clair"]] == ["pecule", "sable", "ciel", "contraste"]
    assert set(c["sombre"][1]) == {"id", "libelle", "indice", "base"}
