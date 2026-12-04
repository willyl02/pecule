"""L'installateur et le programme doivent rester d'accord : options de lancement, nom du fichier, encodage."""
import re
from pathlib import Path

from pecule import cli, updates

RACINE = Path(__file__).resolve().parent.parent
ISS = (RACINE / "packaging" / "pecule.iss").read_text(encoding="utf-8-sig")


def test_options_de_l_installateur_comprises_par_pecule():
    options = set(re.findall(r"-m pecule((?: --[a-z-]+)*)", ISS))
    vues = {o for groupe in options for o in groupe.split()}
    assert vues == {"--at-login", "--after-update", "--quit"}
    analyseur = cli._analyseur()
    for option in vues:
        assert analyseur.parse_args([option])   # une option inconnue arrêterait argparse


def test_nom_de_l_installateur():
    assert "OutputBaseFilename=Pecule-Setup-{#AppVersion}" in ISS
    assert updates.MOTIF.match("Pecule-Setup-0.1.0.exe") and "willyl02/pecule" in ISS
    assert "{6D3F2E8A" not in ISS   # pas l'identifiant d'installation de Foulée


def test_scripts_windows_en_utf8_avec_bom():
    """Sans BOM, PowerShell 5.1 et Inno Setup liraient les accents en ANSI."""
    for nom in ("pecule.iss", "build.ps1", "smoke-test.ps1"):
        assert (RACINE / "packaging" / nom).read_bytes().startswith(b"\xef\xbb\xbf"), nom


def test_version_de_python_du_programme():
    version = (RACINE / ".python-version").read_text().strip()
    assert re.fullmatch(r"3\.1[2-9]", version)
