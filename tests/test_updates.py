import hashlib
import subprocess

import pytest

from pecule import db, sauvegardes, updates


def _publication(tag, *, beta=False, brouillon=False, installateur=True, empreintes=True, notes="- Nouveauté"):
    actifs = []
    if installateur:
        actifs.append({"name": f"Pecule-Setup-{tag.lstrip('v')}.exe", "url": f"https://exemple.invalid/{tag}/exe",
                       "size": 10})
    if empreintes:
        actifs.append({"name": "SHA256SUMS.txt", "url": f"https://exemple.invalid/{tag}/sums"})
    return {"tag_name": tag, "prerelease": beta, "draft": brouillon, "assets": actifs, "body": notes,
            "published_at": "2026-12-01T10:00:00Z"}


def test_motif_de_l_installateur():
    assert updates.MOTIF.match("Pecule-Setup-0.1.0.exe")[1] == "0.1.0"
    assert updates.MOTIF.match("Pecule-Setup-0.2.0b1.exe")[1] == "0.2.0b1"
    for autre in ("Foulee-Setup-0.1.0.exe", "Pecule-Setup-0.1.exe", "Pecule-Setup-0.1.0.exe.sig",
                  "Pecule-Setup-0.1.0-mac.dmg"):
        assert not updates.MOTIF.match(autre)
    assert updates.REPO == "willyl02/pecule"


def test_lecture_des_versions():
    assert updates.lire_version("0.4.0b1") < updates.lire_version("0.4.0") < updates.lire_version("v0.4.1")
    assert updates.lire_version("1.0") == updates.lire_version("1.0.0")
    with pytest.raises(ValueError):
        updates.lire_version("dernière")


def test_choix_de_la_version(monkeypatch):
    publiees = [_publication("v0.3.0", brouillon=True), _publication("v0.2.0b1", beta=True),
                _publication("v0.1.1", empreintes=False), _publication("v0.1.0"), _publication("v0.0.9")]
    assert updates.choisir(publiees, "stable")["version"] == "0.1.0"
    assert updates.choisir(publiees, "beta")["version"] == "0.2.0b1"
    assert updates.choisir([], "stable") is None

    monkeypatch.setattr(updates, "publications", lambda: publiees)
    monkeypatch.setattr(updates, "__version__", "0.1.0")
    a_jour = updates.check("stable")
    assert a_jour["retard"] is False and "à jour" in a_jour["message"] and a_jour["nouveautes"] == []
    plus = updates.check("beta")
    assert plus["retard"] is True and plus["disponible"] == "0.2.0b1" and plus["nouveautes"] == ["Nouveauté"]


def test_telechargement_verifie_l_empreinte(tmp_path, monkeypatch):
    contenu = b"installateur"
    bonne = hashlib.sha256(contenu).hexdigest()

    class Reponse:
        def __init__(self, corps):
            self.status_code, self.text, self.corps, self.headers = 200, corps.decode(), corps, {}

        def iter_content(self, chunk_size):
            yield self.corps

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def obtenir(empreinte):
        def _get(url, **kw):
            return Reponse(f"{empreinte}  Pecule-Setup-0.2.0.exe\n".encode() if url.endswith("sums") else contenu)
        return _get

    meilleure = updates.choisir([_publication("v0.2.0")], "stable")
    monkeypatch.setattr(updates, "_get", obtenir(bonne))
    assert updates.download(meilleure, tmp_path).read_bytes() == contenu
    monkeypatch.setattr(updates, "_get", obtenir("0" * 64))
    autre = tmp_path / "autre"
    autre.mkdir()
    with pytest.raises(updates.ErreurMiseAJour, match="empreinte"):
        updates.download(meilleure, autre)
    assert not (autre / "Pecule-Setup-0.2.0.exe").exists()   # un fichier douteux ne reste pas


def test_sauvegarde_avant_installation(tmp_path, monkeypatch):
    conn = db.connecter(tmp_path / "pecule.db")
    db.migrer(conn)
    conn.execute("INSERT INTO meta (cle, valeur) VALUES ('dossier_sauvegardes', ?)", (str(tmp_path / "sv"),))
    lances = []
    monkeypatch.setattr(subprocess, "Popen", lambda args, **kw: lances.append(args))
    installateur = tmp_path / "Pecule-Setup-0.2.0.exe"
    updates.launch_installer(installateur, conn)
    assert [p.name.endswith("-avant-mise-a-jour.db") for p in (tmp_path / "sv").iterdir()] == [True]
    assert lances and lances[0][0] == str(installateur) and "/VERYSILENT" in lances[0]

    def refus(c, motif):
        raise sauvegardes.SauvegardeImpossible("Le dossier est plein.")
    monkeypatch.setattr(sauvegardes, "sauvegarder", refus)
    with pytest.raises(sauvegardes.SauvegardeImpossible):
        updates.launch_installer(installateur, conn)
    assert len(lances) == 1   # pas de sauvegarde, pas d'installation


def test_depot_prive_explique(monkeypatch):
    class Reponse:
        status_code, headers = 404, {}

        def json(self):
            return {}
    monkeypatch.setattr(updates, "_get", lambda url, **kw: Reponse())
    with pytest.raises(updates.ErreurMiseAJour, match="privé"):
        updates.publications()


def test_mode(monkeypatch, tmp_path):
    from pecule import config
    assert config.est_installe() is False and updates.mode() == "dev"   # le dossier du projet a son pyproject.toml
    monkeypatch.setattr(config, "RACINE_PROJET", tmp_path)
    assert config.est_installe() is True
    monkeypatch.setattr(updates.sys, "platform", "win32")
    assert updates.mode() == "exe"


# --- l'alerte « Une nouvelle version est disponible ! » ----------------------------------------------------------------

class _Horloge:
    def __init__(self):
        self.t = 1_000_000.0

    def __call__(self):
        return self.t


def test_alerte_garde_la_verification_3_heures(monkeypatch):
    vus = []

    def check(canal):
        vus.append(canal)
        return {"installee": "0.1.0", "disponible": "0.2.0", "retard": True, "canal": canal, "beta": False,
                "nouveautes": ["Nouveauté"], "publiee_le": "2026-12-01", "message": "Version 0.2.0 disponible.",
                "_meilleure": {"secret": 1}}

    monkeypatch.setattr(updates, "check", check)
    horloge = _Horloge()
    alerte = updates.Alerte(horloge)
    info = alerte.lire("stable")
    assert info["disponible"] == "0.2.0" and "_meilleure" not in info
    horloge.t += 3 * 3600 - 1
    assert alerte.lire("stable")["disponible"] == "0.2.0" and vus == ["stable"]
    alerte.lire("beta")
    assert vus == ["stable", "beta"]              # un cache par canal
    horloge.t += 2
    alerte.lire("stable")
    assert vus == ["stable", "beta", "stable"]    # 3 heures passées : GitHub est redemandé


def test_alerte_github_injoignable_reessaie_apres_30_minutes(monkeypatch):
    vus = []

    def check(canal):
        vus.append(canal)
        raise updates.ErreurMiseAJour("GitHub injoignable")

    monkeypatch.setattr(updates, "check", check)
    horloge = _Horloge()
    alerte = updates.Alerte(horloge)
    assert alerte.lire("stable") is None
    horloge.t += 30 * 60 - 1
    assert alerte.lire("stable") is None and len(vus) == 1
    horloge.t += 2
    alerte.lire("stable")
    assert len(vus) == 2


def test_alerte_suit_la_verification_des_reglages(monkeypatch):
    monkeypatch.setattr(updates, "check", lambda canal: pytest.fail("GitHub ne doit pas être redemandé"))
    alerte = updates.Alerte(_Horloge())
    alerte.noter("stable", {"disponible": "0.3.0", "retard": True, "message": "x", "_meilleure": {}})
    assert alerte.lire("stable") == {"disponible": "0.3.0", "retard": True}


def test_check_dit_si_c_est_une_beta(monkeypatch):
    monkeypatch.setattr(updates, "publications", lambda: [_publication("v0.2.0b1", beta=True), _publication("v0.1.0")])
    monkeypatch.setattr(updates, "__version__", "0.0.9")
    assert updates.check("beta")["beta"] is True
    assert updates.check("stable")["beta"] is False
