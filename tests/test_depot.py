"""Le dépôt est public : aucun fichier de données, aucun mot personnel."""
import subprocess
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "scripts"))

from verifier_donnees import fichiers_interdits, mots_interdits  # noqa: E402


def test_aucun_fichier_de_donnees_dans_le_depot():
    suivis = subprocess.run(["git", "ls-files"], capture_output=True, text=True, check=True,
                            cwd=RACINE).stdout.split()
    assert fichiers_interdits(suivis) == []


def test_detecte_un_releve_et_un_classeur():
    assert fichiers_interdits(["a/b.csv", "x.XLSM", "ok.py"]) == ["a/b.csv", "x.XLSM"]


def test_mots_interdits_insensibles_casse_et_accents(tmp_path):
    f = tmp_path / "n.md"
    f.write_text("ligne\nchez Élodie\n", encoding="utf-8")
    assert mots_interdits([f], ["elodie"]) == [(str(f), 2, "elodie")]
