import pytest
from fastapi.testclient import TestClient

from pecule import cli, config, db, desktop
from pecule.demo.foyer import FoyerFictif
from pecule.reprise import comparaison


@pytest.fixture
def appels(monkeypatch):
    vus = []
    monkeypatch.setattr(desktop, "main", lambda **kw: vus.append(("bureau", kw)) or 0)
    monkeypatch.setattr(cli, "serveur", lambda **kw: vus.append(("serveur", kw)) or 0)
    return vus


def test_options_de_lancement(appels):
    assert cli.main([]) == 0
    assert appels.pop() == ("bureau", {"port": 8771, "at_login": False, "after_update": False, "no_browser": False,
                                       "no_tray": False})
    cli.main(["--at-login", "--port", "9000"])
    assert appels.pop() == ("bureau", {"port": 9000, "at_login": True, "after_update": False, "no_browser": False,
                                       "no_tray": False})
    cli.main(["--after-update", "--no-browser"])
    assert appels.pop()[1] | {} == {"port": 8771, "at_login": False, "after_update": True, "no_browser": True,
                                    "no_tray": False}
    cli.main(["--serve", "--port", "8800"])
    assert appels.pop() == ("serveur", {"port": 8800})
    assert appels == []


def test_demo_remplit_une_base_temporaire(tmp_path, monkeypatch, appels):
    monkeypatch.setenv("PECULE_DATA", str(tmp_path / "vraies-donnees"))
    monkeypatch.setenv("PECULE_DEMO", "0")
    dossier = cli.preparer_demo(tmp_path / "demo")
    assert config.dossier_donnees() == dossier and config.est_demo()
    conn = db.connecter(config.chemin_base())
    foyer = FoyerFictif()
    assert conn.execute("SELECT count(*) FROM operations").fetchone()[0] == len(foyer.operations)
    assert [r[0] for r in conn.execute("SELECT nom FROM personnes ORDER BY id")] == ["Personne A", "Personne B"]
    assert conn.execute("SELECT count(*) FROM categories").fetchone()[0] == len(foyer.categories)
    lignes = comparaison.comparer(conn)   # la démo montre aussi un contrôle des chiffres tout vert
    assert lignes and all(l.egal for l in lignes), [l.libelle for l in lignes if not l.egal]
    conn.close()
    assert not (tmp_path / "maison" / "Documents").exists()   # aucune sauvegarde hors du dossier de démo
    assert not (tmp_path / "vraies-donnees" / "pecule.db").exists()
    with TestClient(__import__("pecule.web.app", fromlist=["x"]).create_app(), base_url="http://127.0.0.1:8771",
                    client=("127.0.0.1", 50000)) as web:
        assert web.get("/api/moi").json()["demo"] is True


def test_demo_remplit_la_surveillance(tmp_path, monkeypatch):
    from pecule import epargne, surveillance
    monkeypatch.setenv("PECULE_DATA", str(tmp_path / "vraies-donnees"))
    conn = db.connecter(cli.preparer_demo(tmp_path / "demo") / "pecule.db")
    s = surveillance.calculer(conn)
    assert s["au"] == "2026-11-30"
    assert [a["libelle"] for a in s["attendues"]] == ["Assurance habitation"]   # pas de prélèvement en novembre
    [e] = s["ecarts"]
    assert (e["libelle"], e["motif"], e["paliers"]) == ("Assurance habitation", "Plusieurs montants", [3845, 4422])
    assert s["nouveaux"] and s["non_ventiles"]["lignes"]
    assert [l["titulaire"] for l in epargne.calculer(conn, 2026)["livrets"]] == ["Personne A"]
    conn.close()


def test_demo_puis_bureau(tmp_path, monkeypatch, appels):
    monkeypatch.setenv("PECULE_DATA", str(tmp_path / "vraies-donnees"))
    monkeypatch.setenv("PECULE_DEMO", "0")
    monkeypatch.setattr(cli, "preparer_demo", lambda dossier=None: tmp_path)
    cli.main(["--demo", "--serve"])
    assert appels.pop()[0] == "serveur"


def test_quit_ferme_la_copie_en_cours(monkeypatch):
    appels = []
    monkeypatch.setattr(cli.desktop, "quitter_copie_en_cours", lambda: appels.append(True) or True)
    assert cli.main(["--quit"]) == 0 and appels == [True]


def test_cli_mcp(monkeypatch, tmp_path, appels):
    from pecule import mcp_serveur

    monkeypatch.setenv("PECULE_DATA", str(tmp_path))
    vus = []

    class Serveur:
        def run(self):
            vus.append("run")

    monkeypatch.setattr(mcp_serveur, "creer", lambda chemin: vus.append(chemin) or Serveur())
    assert cli.main(["--mcp"]) == 0
    assert vus == [config.chemin_base(), "run"] and appels == []
