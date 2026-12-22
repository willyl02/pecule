"""Les logos de banque : importer, nommer, choisir, supprimer."""
import struct
import zlib

import pytest
from test_api_epargne import ECRIRE


def png(cote=4):
    def bloc(genre, d):
        return struct.pack(">I", len(d)) + genre + d + struct.pack(">I", zlib.crc32(genre + d))
    return (b"\x89PNG\r\n\x1a\n" + bloc(b"IHDR", struct.pack(">IIBBBBB", cote, cote, 8, 2, 0, 0, 0))
            + bloc(b"IDAT", zlib.compress((b"\0" + b"\x20\x60\xa0" * cote) * cote)) + bloc(b"IEND", b""))


def _importer(client, nom="Banque Exemple", image=None):
    return client.post("/api/logos", data={"nom": nom}, files={"fichier": ("l.png", image or png(), "image/png")},
                       headers=ECRIRE)


def test_importer_nommer_choisir(client, deux_personnes):
    assert client.get("/api/moi").json()["logo_banque"] is None
    un = _importer(client, "  Banque   Exemple ").json()["id"]
    assert client.get("/api/moi").json()["logo_banque"] == {"id": un, "nom": "Banque Exemple"}   # affiché tout de suite
    r = client.get(f"/api/logos/{un}/image")
    assert r.content == png() and r.headers["content-type"] == "image/png"
    deux = _importer(client, "Autre").json()["id"]
    assert client.put("/api/logos/choix", json={"id": un}, headers=ECRIRE).status_code == 200
    assert client.put(f"/api/logos/{un}", json={"nom": "Ma banque"}, headers=ECRIRE).status_code == 200
    d = client.get("/api/logos").json()
    assert d["logos"] == [{"id": deux, "nom": "Autre"}, {"id": un, "nom": "Ma banque"}] and d["choisi"]["id"] == un
    client.put("/api/logos/choix", json={"id": None}, headers=ECRIRE)
    assert client.get("/api/moi").json()["logo_banque"] is None


def test_un_logo_supprime_quitte_le_menu(client, deux_personnes, base):
    id = _importer(client).json()["id"]
    assert client.delete(f"/api/logos/{id}", headers=ECRIRE).status_code == 200
    assert client.get("/api/moi").json()["logo_banque"] is None
    assert base.execute("SELECT count(*) FROM preferences WHERE cle = 'logo_banque'").fetchone()[0] == 0
    assert client.get(f"/api/logos/{id}/image").status_code == 404
    assert client.put("/api/logos/choix", json={"id": id}, headers=ECRIRE).status_code == 400
    assert client.put(f"/api/logos/{id}", json={"nom": "X"}, headers=ECRIRE).status_code == 400


@pytest.mark.parametrize("nom, image", [
    (" ", png()), ("X", b"<svg onload='x'/>" * 9), ("X", png(1025)), ("X", png() + b"0" * 2 * 1024 * 1024)])
def test_images_refusees(client, deux_personnes, nom, image):
    assert _importer(client, nom, image).status_code == 400
    assert client.get("/api/logos").json()["logos"] == []


def test_il_faut_etre_connecte(client):
    assert client.get("/api/logos").status_code in (401, 403)
    assert client.get("/api/logos/1/image").status_code in (401, 403)
