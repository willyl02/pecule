"""Le dépôt est public : aucun fichier de données, aucun mot personnel. Et ses essais se lancent tous ensemble."""
import subprocess
import sys
from collections import Counter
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


def test_aucun_fichier_d_essais_en_double():
    """pytest reconnaît un fichier d'essais à son seul nom : avec deux du même nom dans deux dossiers, il en laisse un de
    côté quand tout se lance ensemble (tests.yml), et la série échoue. Un dossier avec __init__.py n'est pas concerné."""
    noms = Counter(f.name for f in (RACINE / "tests").rglob("test_*.py") if not (f.parent / "__init__.py").exists())
    assert sorted(nom for nom, combien in noms.items() if combien > 1) == []
