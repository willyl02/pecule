"""L'installateur et le programme doivent rester d'accord : options de lancement, nom du fichier, encodage."""
import re
import subprocess
import sys
from pathlib import Path

from pecule import cli, updates

RACINE = Path(__file__).resolve().parent.parent
ISS = (RACINE / "packaging" / "pecule.iss").read_text(encoding="utf-8-sig")


def test_options_de_l_installateur_comprises_par_pecule():
    options = set(re.findall(r"-m pecule((?: --[a-z-]+)*)", ISS))
    vues = {o for groupe in options for o in groupe.split()}
    assert vues == {"--at-login", "--after-update", "--quit", "--retirer-claude"}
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


def test_desinstallation_retire_claude():
    """Désinstaller retire Pécule de Claude Desktop, après avoir fermé l'application et avant d'effacer Python."""
    debut = ISS.index("procedure CurUninstallStepChanged")
    desinstallation = ISS[debut:ISS.index("end;\n", ISS.index("usPostUninstall", debut))]
    etape = desinstallation[desinstallation.index("usUninstall"):desinstallation.index("usPostUninstall")]
    assert etape.index("CloseApp") < etape.index("--retirer-claude")
    assert cli._analyseur().parse_args(["--retirer-claude"]).retirer_claude


def test_fumee_verifie_le_connecteur():
    fumee = (RACINE / "packaging" / "smoke-test.ps1").read_text(encoding="utf-8-sig")
    assert re.search(r"& \$Python .*mcp_check\.py.* \$Python", fumee)
    assert "$LASTEXITCODE -ne 0" in fumee[fumee.index("mcp_check.py"):]


def test_smoke_lit_un_pdf():
    """L'essai Windows lit un PDF avec le Python installé ; le script de contrôle marche ici aussi."""
    fumee = (RACINE / "packaging" / "smoke-test.ps1").read_text(encoding="utf-8-sig")
    assert re.search(r"& \$Python .*pdf_check\.py", fumee)
    assert "$LASTEXITCODE -ne 0" in fumee[fumee.index("pdf_check.py"):]
    r = subprocess.run([sys.executable, str(RACINE / "packaging" / "pdf_check.py")], capture_output=True, text=True,
                       cwd=RACINE, check=False)
    assert r.returncode == 0, r.stderr
    assert "lit le texte" in r.stdout
