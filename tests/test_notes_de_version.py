import importlib.util
from pathlib import Path

from pecule import updates

SCRIPT = Path(__file__).resolve().parent.parent / "packaging" / "notes_de_version.py"


def _module():
    spec = importlib.util.spec_from_file_location("notes_de_version", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_notes_tirees_du_changelog(tmp_path):
    (tmp_path / "CHANGELOG.md").write_text(
        "# Historique\n\n## 0.2.0b1 — bêta\n\n- Essai\n\n## 0.2.0 — 2027-01-10\n\n- Vue Budget refaite\n"
        "- Import plus rapide\n\n## 0.1.0\n\n- Le socle\n", encoding="utf-8")
    notes = _module().notes("0.2.0", racine=tmp_path)
    assert notes.startswith("- Vue Budget refaite\n- Import plus rapide\n")
    assert "Essai" not in notes and "socle" not in notes and "Pecule-Setup-0.2.0.exe" in notes
    # Pécule ne montre que ce qui précède « --- » (Réglages → Mises à jour)
    assert updates._nouveautes(notes) == ["Vue Budget refaite", "Import plus rapide"]


def test_version_absente_du_changelog(tmp_path):
    (tmp_path / "CHANGELOG.md").write_text("# Historique\n", encoding="utf-8")
    assert _module().notes("0.3.0", racine=tmp_path).startswith("Pécule 0.3.0.")


def test_une_nouveaute_sur_deux_lignes_reste_une_nouveaute(tmp_path):
    """Le CHANGELOG coupe ses lignes ; la page de la version (lue par tout Pécule installé) a une puce par ligne."""
    (tmp_path / "CHANGELOG.md").write_text(
        "# Historique\n\n## 0.2.0 — 2026-12-04\n\n- Le tableau de bord : l'année mois par mois,\n  et la projection"
        " du mois.\n- Les échelonnés.\n\n## 0.1.0\n\n- Le socle\n", encoding="utf-8")
    notes = _module().notes("0.2.0", racine=tmp_path)
    assert notes.startswith("- Le tableau de bord : l'année mois par mois, et la projection du mois.\n- Les échelonnés.\n")
    assert updates._nouveautes(notes) == ["Le tableau de bord : l'année mois par mois, et la projection du mois.",
                                          "Les échelonnés."]
