import threading
import time
import urllib.request

import pytest

from pecule import config, desktop, sauvegardes


def test_url_pour_une_page():
    assert desktop.url_pour(8771) == "http://127.0.0.1:8771/"
    assert desktop.url_pour(8772, "reglages?section=telephone") == "http://127.0.0.1:8772/#/reglages?section=telephone"


def test_commande_de_demarrage_avec_windows():
    commande = desktop.commande_demarrage()
    assert commande.endswith("-m pecule --at-login")


def test_une_seule_copie(tmp_path, monkeypatch):
    monkeypatch.setenv("PECULE_DATA", str(tmp_path))
    premiere, seconde = desktop.InstanceUnique(), desktop.InstanceUnique()
    assert premiere.acquerir() and not seconde.acquerir()
    premiere.liberer()
    assert seconde.acquerir()
    seconde.liberer()


def test_port_suivant_si_le_port_est_pris():
    pris = desktop.reserver_port(0)
    pris.listen(1)   # un autre programme écoute sur ce port
    port = pris.getsockname()[1]
    try:
        libre = desktop.reserver_port(port)
        assert libre.getsockname()[1] != port
        libre.close()
    finally:
        pris.close()


def test_sauvegarde_quotidienne(tmp_path, monkeypatch):
    monkeypatch.setenv("PECULE_DATA", str(tmp_path / "donnees"))
    from pecule import db
    conn = db.connecter(config.chemin_base())
    db.migrer(conn)
    conn.execute("INSERT INTO meta (cle, valeur) VALUES ('dossier_sauvegardes', ?)", (str(tmp_path / "sv"),))
    conn.close()
    assert desktop.sauvegarde_quotidienne(config.chemin_base()).name.endswith("-quotidienne.db")
    assert desktop.sauvegarde_quotidienne(config.chemin_base()) is None   # une par jour


def test_sauvegarde_quotidienne_impossible_ne_bloque_pas(tmp_path, monkeypatch):
    monkeypatch.setenv("PECULE_DATA", str(tmp_path / "donnees"))
    from pecule import db
    db.migrer(db.connecter(config.chemin_base()))

    def refus(conn, motif):
        raise sauvegardes.SauvegardeImpossible("Le dossier est plein.")
    monkeypatch.setattr(sauvegardes, "sauvegarder", refus)
    messages = []
    assert desktop.sauvegarde_quotidienne(config.chemin_base(), messages.append) is None
    assert messages == ["Sauvegarde du jour impossible : Le dossier est plein."]


def test_l_appli_demarre_et_s_arrete(tmp_path, monkeypatch):
    monkeypatch.setenv("PECULE_DATA", str(tmp_path / "donnees"))
    appli = desktop.Bureau(port=0, ouvrir=False, icone=False)
    fil = threading.Thread(target=appli.lancer, daemon=True)
    fil.start()
    limite = time.monotonic() + 20
    while appli.port is None or not appli.pret.is_set():
        assert time.monotonic() < limite and fil.is_alive()
        time.sleep(0.05)
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(desktop.url_pour(appli.port), timeout=5) as r:
        assert r.status == 200
    appli.arreter()
    fil.join(10)
    assert not fil.is_alive()


def test_icone_dessinee():
    from pecule.icone import dessiner
    image = dessiner(64)
    assert image.size == (64, 64) and image.getpixel((32, 4))[3] > 200 and image.getpixel((0, 0))[3] == 0


def test_fermer_la_copie_en_cours(tmp_path, monkeypatch):
    """Ce que fait l'installateur avant de remplacer le programme : python -m pecule --quit."""
    monkeypatch.setenv("PECULE_DATA", str(tmp_path / "donnees"))
    assert desktop.quitter_copie_en_cours(attente=1) is False   # rien ne tourne
    appli = desktop.Bureau(port=0, ouvrir=False, icone=False)
    fil = threading.Thread(target=appli.lancer, daemon=True)
    fil.start()
    limite = time.monotonic() + 20
    while not appli.pret.is_set():
        assert time.monotonic() < limite and fil.is_alive()
        time.sleep(0.05)
    assert desktop.lire_instance()["port"] == appli.port
    assert desktop.quitter_copie_en_cours(attente=15) is True
    fil.join(10)
    assert not fil.is_alive() and desktop.lire_instance() is None
