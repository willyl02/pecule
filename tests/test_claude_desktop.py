"""Relier Pécule à Claude Desktop : son fichier de configuration, modifié avec soin (adapté de Foulée)."""
import json
import re
import sys

import pytest

from pecule import claude_desktop as C, cli


@pytest.fixture
def fichier(tmp_path, monkeypatch, maison_temporaire):
    """Le fichier de configuration de Claude Desktop, dans un dossier temporaire (Claude « installé »)."""
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setenv("PECULE_DEMO", "")
    monkeypatch.delenv("PECULE_DATA", raising=False)
    monkeypatch.setattr(C, "est_ouvert", lambda: False)
    chemin = C.chemins_config()[0]
    chemin.parent.mkdir(parents=True)
    return chemin


def _lire(chemin):
    return json.loads(chemin.read_text(encoding="utf-8"))


def test_relier_cree_la_config(fichier):
    assert C.etat()["relie"] is False and C.etat()["installe"] is True
    C.ecrire()
    assert _lire(fichier)["mcpServers"]["pecule"] == C.entree()
    assert C.entree()["args"] == ["-m", "pecule", "--mcp"] and C.entree()["env"] == {"PYTHONUTF8": "1"}
    assert not fichier.read_bytes().startswith(b"\xef\xbb\xbf")   # Claude Desktop refuse le BOM
    e = C.etat()
    assert (e["relie"], e["config_invalide"], e["chemin"]) == (True, False, str(fichier))


def test_entree_garde_un_dossier_de_donnees_impose(fichier, monkeypatch, tmp_path):
    monkeypatch.setenv("PECULE_DATA", str(tmp_path / "ailleurs"))
    assert C.entree()["env"] == {"PYTHONUTF8": "1", "PECULE_DATA": str(tmp_path / "ailleurs")}


def test_garde_les_autres_serveurs(fichier):
    autre = {"command": "autre.exe", "args": ["serve"]}
    fichier.write_text(json.dumps({"mcpServers": {"autre": autre}, "preferences": {"x": 1}}), encoding="utf-8-sig")
    C.ecrire()
    contenu = _lire(fichier)
    assert contenu["mcpServers"]["autre"] == autre and contenu["preferences"] == {"x": 1}
    assert set(contenu["mcpServers"]) == {"autre", "pecule"}


def test_json_invalide_non_touche(fichier):
    fichier.write_text("{ pas du json", encoding="utf-8")
    assert C.lire(fichier) is None and C.etat()["config_invalide"] is True
    with pytest.raises(ValueError, match="JSON"):
        C.ecrire()
    assert fichier.read_text(encoding="utf-8") == "{ pas du json"
    assert list(fichier.parent.iterdir()) == [fichier]   # aucune copie, rien d'écrit


def test_copie_avant_ecriture(fichier):
    avant = json.dumps({"mcpServers": {}})
    fichier.write_text(avant, encoding="utf-8")
    C.ecrire()
    copies = [f for f in fichier.parent.iterdir() if f != fichier]
    assert len(copies) == 1 and re.fullmatch(r"claude_desktop_config\.json\.\d{8}-\d{6}\.bak", copies[0].name)
    assert copies[0].read_text(encoding="utf-8") == avant


def test_retirer_seulement_le_mien(fichier):
    ailleurs = {"command": "D:/autre/python.exe", "args": ["-m", "pecule", "--mcp"]}
    fichier.write_text(json.dumps({"mcpServers": {"pecule": ailleurs}}), encoding="utf-8")
    C.ecrire(retirer=True, seulement_le_mien=True)   # une autre installation : on n'y touche pas
    assert _lire(fichier)["mcpServers"]["pecule"] == ailleurs
    C.ecrire()
    C.ecrire(retirer=True, seulement_le_mien=True)
    assert "pecule" not in _lire(fichier)["mcpServers"]
    fichier.write_text(json.dumps({"mcpServers": {"pecule": ailleurs}}), encoding="utf-8")
    C.ecrire(retirer=True)
    assert _lire(fichier)["mcpServers"] == {}


def test_python_jamais_pythonw(tmp_path, monkeypatch):
    dossier = tmp_path / "python"
    dossier.mkdir()
    (dossier / "python.exe").write_bytes(b"")
    for nom in ("pythonw.exe", "Pecule.exe"):
        monkeypatch.setattr(sys, "executable", str(dossier / nom))
        assert C.python_pour_mcp() == str(dossier / "python.exe")
    monkeypatch.setattr(sys, "executable", str(dossier / "python.exe"))
    assert C.python_pour_mcp() == str(dossier / "python.exe")


def test_refuse_en_demo(fichier, monkeypatch):
    monkeypatch.setenv("PECULE_DEMO", "1")
    with pytest.raises(ValueError, match="démonstration"):
        C.ecrire()
    assert not fichier.exists()


def test_cli_retirer_claude_silencieux(fichier, capsys):
    C.ecrire()
    assert cli.main(["--retirer-claude"]) == 0
    assert "pecule" not in _lire(fichier)["mcpServers"]
    fichier.write_text("{ cassé", encoding="utf-8")
    assert cli.main(["--retirer-claude"]) == 0   # la désinstallation ne doit jamais échouer pour ça
    assert capsys.readouterr().out == ""


def test_relie_sans_regarder_les_processus(fichier, monkeypatch):
    monkeypatch.setattr(C, "est_ouvert", lambda: pytest.fail("relie() ne regarde pas les processus"))
    assert C.relie() is False
    fichier.write_text(json.dumps({"mcpServers": {"pecule": C.entree()}}), encoding="utf-8")
    assert C.relie() is True


@pytest.mark.parametrize("plateforme, attendu", [
    ("win32", ("startfile", "claude://")),
    ("darwin", ("run", ["open", "-a", "Claude"])),
    ("linux", ("run", ["xdg-open", "claude://"])),
])
def test_ouvrir_claude_desktop(fichier, monkeypatch, plateforme, attendu):
    appels = []
    monkeypatch.setattr(C, "est_installe", lambda: True)   # chemins_config dépend de la plateforme
    monkeypatch.setattr(C.sys, "platform", plateforme)
    monkeypatch.setattr(C.os, "startfile", lambda cible: appels.append(("startfile", cible)), raising=False)
    monkeypatch.setattr(C.subprocess, "Popen", lambda commande, **kw: appels.append(("run", commande)))
    C.ouvrir()
    assert appels == [attendu]


def test_ouvrir_claude_desktop_absent(tmp_path, monkeypatch, maison_temporaire):
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    with pytest.raises(ValueError, match="pas installé"):
        C.ouvrir()


def test_ouvrir_claude_desktop_echec(fichier, monkeypatch):
    monkeypatch.setattr(C, "est_installe", lambda: True)
    monkeypatch.setattr(C.sys, "platform", "win32")

    def refuse(cible):
        raise OSError("aucune application associée")
    monkeypatch.setattr(C.os, "startfile", refuse, raising=False)
    with pytest.raises(ValueError, match="n'a pas pu ouvrir"):
        C.ouvrir()
