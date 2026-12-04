"""Réglages → Sur ton téléphone : Tailscale relaie l'interface du PC (avec un faux « tailscale »)."""
import json
import sys

import pytest
from fastapi.testclient import TestClient

from pecule import db, personnes, telephone
from pecule.web.app import create_app

NOM = "mon-pc.tail1234.ts.net"
ECRIRE = {"X-Pecule": "1"}
LOCAL = ("127.0.0.1", 50000)
FAUX = """#!{python}
import json, os, pathlib, sys
etat = pathlib.Path(os.environ["FAUX_TS_ETAT"])
donnees = json.loads(etat.read_text())
args = sys.argv[1:]
donnees.setdefault("appels", []).append(args)
if args[:2] == ["status", "--json"]:
    print(json.dumps(donnees["status"]))
elif args[:3] == ["serve", "status", "--json"]:
    print(json.dumps(donnees["serve"]))
elif args[:1] == ["serve"]:
    if donnees.get("refus"):
        etat.write_text(json.dumps(donnees))
        print("Access denied: serve config denied")
        sys.exit(1)
    if "off" in args:
        donnees["serve"] = {{}}
    else:
        donnees["serve"] = {{"TCP": {{"443": {{"HTTPS": True}}}},
                            "Web": {{"{nom}:443": {{"Handlers": {{"/": {{"Proxy": "http://127.0.0.1:" + args[-1]}}}}}}}}}}
etat.write_text(json.dumps(donnees))
"""


@pytest.fixture
def tailscale(tmp_path, monkeypatch):
    """Un faux Tailscale : connecté, HTTPS activé, sans relais au départ."""
    script = tmp_path / "tailscale.py"
    script.write_text(FAUX.format(python=sys.executable, nom=NOM))
    if sys.platform == "win32":  # Windows ne lance pas un script Python directement : un petit .cmd le fait
        exe = tmp_path / "tailscale.cmd"
        exe.write_text(f'@"{sys.executable}" "{script}" %*\r\n')
    else:
        exe = script
        exe.chmod(0o755)
    etat = tmp_path / "etat.json"
    etat.write_text(json.dumps({"status": {"BackendState": "Running", "Self": {"DNSName": NOM + "."},
                                           "CertDomains": [NOM]}, "serve": {}}))
    monkeypatch.setenv("PECULE_TAILSCALE", str(exe))
    monkeypatch.setenv("FAUX_TS_ETAT", str(etat))
    monkeypatch.delenv("PECULE_PORT", raising=False)

    def changer(**valeurs):
        actuel = json.loads(etat.read_text())
        for cle, valeur in valeurs.items():
            if cle in ("BackendState", "CertDomains"):
                actuel["status"][cle] = valeur
            else:
                actuel[cle] = valeur
        etat.write_text(json.dumps(actuel))

    changer.lire = lambda: json.loads(etat.read_text())
    return changer


@pytest.fixture
def web(tmp_path, monkeypatch):
    monkeypatch.setenv("PECULE_DATA", str(tmp_path / "donnees"))
    chemin = tmp_path / "pecule.db"
    app = create_app(chemin)
    conn = db.connecter(chemin)
    personnes.enregistrer(conn, id=None, nom="Personne A", logins=["a@exemple.fr"], ce_pc=True)
    conn.close()
    with TestClient(app, base_url="http://127.0.0.1:8771", client=LOCAL) as c:
        yield c


def test_statut_tailscale_absent(monkeypatch, tmp_path):
    monkeypatch.setenv("PECULE_TAILSCALE", str(tmp_path / "absent"))
    info = telephone.status()
    assert info["installe"] is False and info["telechargement"].startswith("https://tailscale.com")
    with pytest.raises(telephone.ErreurTelephone, match="Installe d'abord Tailscale"):
        telephone.enable()


def test_chaque_etape_manquante_expliquee(tailscale):
    tailscale(BackendState="NeedsLogin")
    info = telephone.status()
    assert info["installe"] and not info["connecte"] and info["nom"] is None
    with pytest.raises(telephone.ErreurTelephone, match="pas connecté"):
        telephone.enable()
    tailscale(BackendState="Running", CertDomains=[])
    info = telephone.status()
    assert info["connecte"] and info["nom"] == NOM and info["https"] is False
    with pytest.raises(telephone.ErreurTelephone, match="HTTPS"):
        telephone.enable()


def test_statut_tailscale_relais_actif(tailscale):
    """Déjà fait à la main (tailscale serve --bg 8771) : le relais est reconnu, enable ne le refait pas."""
    tailscale(serve={"Web": {f"{NOM}:443": {"Handlers": {"/": {"Proxy": "http://127.0.0.1:8771"}}}}})
    info = telephone.status()
    assert info["actif"] and info["adresse"] == f"https://{NOM}/"
    assert telephone.enable()["actif"]
    assert not [a for a in tailscale.lire()["appels"] if a[:1] == ["serve"] and "status" not in a]


def test_relais_sur_le_bon_port(tailscale, web):
    distant = {"host": NOM, "Tailscale-User-Login": "a@exemple.fr"}
    assert web.get("/api/moi", headers=distant).status_code == 400   # nom pas encore accepté
    info = web.put("/api/telephone", headers=ECRIRE, json={"actif": True}).json()
    assert info["actif"] and info["autorise"] and info["adresse"] == f"https://{NOM}/"
    assert ["serve", "--bg", "--yes", "8771"] in tailscale.lire()["appels"]
    assert web.get("/api/moi", headers=distant).json()["nom"] == "Personne A"
    qr = web.get("/api/telephone/qr.svg")
    assert qr.status_code == 200 and qr.headers["content-type"].startswith("image/svg+xml") and b"<svg" in qr.content
    # depuis le téléphone, on voit l'état mais on ne change rien
    assert web.put("/api/telephone", headers={**ECRIRE, **distant}, json={"actif": False}).status_code == 403

    info = web.put("/api/telephone", headers=ECRIRE, json={"actif": False}).json()
    assert not info["actif"] and not info["autorise"]
    assert ["serve", "--https=443", "off"] in tailscale.lire()["appels"]
    assert web.get("/api/moi", headers=distant).status_code == 400
    assert web.get("/api/telephone/qr.svg").status_code == 404


def test_un_autre_port_ou_un_refus(tailscale, web, monkeypatch):
    tailscale(serve={"Web": {f"{NOM}:443": {"Handlers": {"/": {"Proxy": "http://127.0.0.1:9999"}}}}})
    assert telephone.status()["actif"] is False   # relaie autre chose que Pécule
    tailscale(refus=True)
    monkeypatch.setattr(sys, "platform", "linux")
    r = web.put("/api/telephone", headers=ECRIRE, json={"actif": True})
    assert r.status_code == 400 and "Tailscale a refusé" in r.json()["detail"]
    assert web.get("/api/telephone").json()["autorise"] is False


def test_port_de_l_appli(monkeypatch):
    monkeypatch.setenv("PECULE_PORT", "8773")   # l'appli a pris le port suivant, 8771 étant occupé
    assert telephone.port() == 8773
