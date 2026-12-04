import errno
import os
import sqlite3
import stat
import sys
from datetime import datetime

import pytest

from pecule import actions, db, journal, personnes, sauvegardes as S
from pecule.sauvegardes import SauvegardeImpossible


@pytest.fixture
def ici(conn, tmp_path):
    """Les sauvegardes vont dans un dossier temporaire (jamais dans les Documents de la machine)."""
    dossier = tmp_path / "sauvegardes"
    conn.execute("INSERT INTO meta (cle, valeur) VALUES ('dossier_sauvegardes', ?)", (str(dossier),))
    return dossier


@pytest.fixture
def qui(conn):
    return personnes.enregistrer(conn, id=None, nom="Personne A", logins=[], ce_pc=True)


def _op(conn, libelle, date="2026-03-02"):
    conn.execute("INSERT INTO operations (date, type, libelle, montant) VALUES (?, 'Dépense', ?, 100)", (date, libelle))


def test_dossier_par_defaut_dans_les_documents(conn, tmp_path, monkeypatch):
    monkeypatch.setattr(S.Path, "home", classmethod(lambda cls: tmp_path))
    assert S.dossier(conn) == tmp_path / "Documents" / "Pécule" / "Sauvegardes"


def test_sauvegarde_cree_un_fichier_lisible(conn, ici):
    _op(conn, "CB CAFE")
    fichier = S.sauvegarder(conn, "manuelle")
    assert fichier.parent == ici and fichier.name.startswith("pecule-") and fichier.name.endswith("-manuelle.db")
    lu = sqlite3.connect(fichier)
    assert lu.execute("SELECT libelle FROM operations").fetchall() == [("CB CAFE",)]
    assert lu.execute("PRAGMA journal_mode").fetchone()[0] == "delete"  # un seul fichier, sans -wal à côté
    lu.close()
    assert S.decrire(fichier)["operations"] == 1


def test_purge_garde_les_plus_recentes(conn, ici):
    conn.execute("INSERT INTO meta (cle, valeur) VALUES ('sauvegardes_conservees', '3')")
    ici.mkdir(parents=True)
    for jour in range(1, 6):
        (ici / f"pecule-202601{jour:02d}-090000-quotidienne.db").write_bytes(b"")
    (ici / "autre-fichier.db").write_bytes(b"")
    nouvelle = S.sauvegarder(conn, "manuelle")
    restantes = sorted(p.name for p in ici.glob("pecule-*.db"))
    assert restantes == ["pecule-20260104-090000-quotidienne.db", "pecule-20260105-090000-quotidienne.db", nouvelle.name]
    assert (ici / "autre-fichier.db").exists()


def test_deux_sauvegardes_dans_la_meme_seconde(conn, ici):
    a, b = S.sauvegarder(conn, "manuelle"), S.sauvegarder(conn, "manuelle")
    assert a != b and a.exists() and b.exists()


def test_meme_seconde_motifs_differents_la_plus_recente_d_abord(conn, ici, monkeypatch):
    class Fige(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 3, 4, 9, 15, 0)
    monkeypatch.setattr(S, "datetime", Fige)
    for ordre in (["manuelle", "avant-restauration"], ["avant-restauration", "manuelle"]):
        conn.execute("UPDATE meta SET valeur = ? WHERE cle = 'dossier_sauvegardes'", (str(ici / ordre[0]),))
        for motif in ordre:
            S.sauvegarder(conn, motif)
        assert [x["motif"] for x in S.lister(conn)] == ordre[::-1]


def test_une_seule_sauvegarde_par_jour(conn, ici):
    premiere = S.sauvegarde_du_jour(conn)
    assert premiere is not None and premiere.name.endswith("-quotidienne.db")
    assert S.sauvegarde_du_jour(conn) is None
    assert len(list(ici.glob("pecule-*.db"))) == 1


def test_lister(conn, ici):
    S.sauvegarder(conn, "avant-import")
    liste = S.lister(conn)
    assert [(x["motif"], x["nom"].startswith("pecule-")) for x in liste] == [("avant-import", True)]
    assert liste[0]["taille"] > 0 and datetime.fromisoformat(liste[0]["date"])


def test_restaurer_remet_les_donnees_et_sauvegarde_avant(conn, ici, qui):
    _op(conn, "AVANT")
    fichier = S.sauvegarder(conn, "manuelle")
    _op(conn, "APRES", "2026-04-01")
    r = S.restaurer(conn, qui, fichier)
    assert [x["libelle"] for x in journal.lister(conn, journal.Filtre())["lignes"]] == ["AVANT"]
    assert r["operations"] == 1 and r["derniere_date"] == "2026-03-02"
    avant = r["sauvegarde"]
    assert avant.name.endswith("-avant-restauration.db")
    assert sqlite3.connect(avant).execute("SELECT count(*) FROM operations").fetchone()[0] == 2
    assert actions.lister(conn, limite=1)[0]["quoi"] == "restauration"
    assert conn.execute("PRAGMA user_version").fetchone()[0] == db.migrer(conn)


def test_restaurer_une_sauvegarde_plus_ancienne_la_migre(conn, ici, qui, tmp_path):
    vieille = tmp_path / "vieille.db"
    v = sqlite3.connect(vieille)
    v.executescript((db.DOSSIER_MIGRATIONS / "0001_socle.sql").read_text(encoding="utf-8") + ";PRAGMA user_version = 1;")
    v.close()
    S.restaurer(conn, qui, vieille)
    assert conn.execute("PRAGMA user_version").fetchone()[0] >= 1


def test_restaurer_refuse_un_fichier_qui_n_est_pas_pecule(conn, ici, qui, tmp_path):
    _op(conn, "GARDEE")
    texte = tmp_path / "notes.db"
    texte.write_bytes(b"ceci n'est pas une base")
    autre = tmp_path / "autre.db"
    sqlite3.connect(autre).execute("CREATE TABLE t (x)").connection.close()
    for fichier in (texte, autre):
        with pytest.raises(ValueError, match="pas une sauvegarde de Pécule"):
            S.restaurer(conn, qui, fichier)
    assert [r[0] for r in conn.execute("SELECT libelle FROM operations")] == ["GARDEE"]
    assert not ici.exists() or not list(ici.glob("*avant-restauration*"))


def test_decrire_ne_modifie_pas_le_fichier(conn, ici):
    fichier = S.sauvegarder(conn, "manuelle")
    avant = fichier.read_bytes()
    d = S.decrire(fichier)
    assert fichier.read_bytes() == avant
    assert set(d) >= {"date", "operations", "derniere_date", "version"}


def test_la_sauvegarde_porte_sa_date(conn, ici, qui):
    fichier = S.sauvegarder(conn, "manuelle")
    quand = datetime.fromisoformat(S.decrire(fichier)["date"])
    assert abs((datetime.now() - quand).total_seconds()) < 60
    S.restaurer(conn, qui, fichier)
    assert conn.execute("SELECT count(*) FROM meta WHERE cle = 'sauvegarde_le'").fetchone()[0] == 0


def test_dossier_en_lecture_seule_leve_sauvegarde_impossible(conn, ici, monkeypatch):
    """Le système refuse d'écrire (simulé : les droits ne s'appliquent ni à root ni sous Windows de la même façon)."""
    def refus(fichier):
        raise PermissionError(errno.EACCES, "Permission denied", str(fichier))
    monkeypatch.setattr(S, "_reserver", refus)
    with pytest.raises(SauvegardeImpossible, match="pas le droit d'écrire"):
        S.sauvegarder(conn, "manuelle")


@pytest.mark.skipif(sys.platform == "win32" or os.geteuid() == 0, reason="les droits POSIX ne s'appliquent pas")
def test_dossier_en_lecture_seule_pour_de_vrai(conn, ici):
    ici.mkdir(parents=True)
    ici.chmod(stat.S_IRUSR | stat.S_IXUSR)
    try:
        with pytest.raises(SauvegardeImpossible, match="pas le droit d'écrire"):
            S.sauvegarder(conn, "manuelle")
    finally:
        ici.chmod(stat.S_IRWXU)


def test_disque_plein_leve_sauvegarde_impossible(conn, ici, monkeypatch):
    def plein(fichier):
        raise OSError(errno.ENOSPC, "No space left on device", str(fichier))
    monkeypatch.setattr(S, "_reserver", plein)
    with pytest.raises(SauvegardeImpossible, match="plein"):
        S.sauvegarder(conn, "manuelle")


def test_dossier_impossible_a_creer_leve_sauvegarde_impossible(conn, tmp_path):
    fichier = tmp_path / "un-fichier"
    fichier.write_text("x")
    conn.execute("INSERT INTO meta (cle, valeur) VALUES ('dossier_sauvegardes', ?)", (str(fichier / "sous-dossier"),))
    with pytest.raises(SauvegardeImpossible):
        S.sauvegarder(conn, "manuelle")


def test_reglages(conn, ici, qui, tmp_path):
    S.regler(conn, qui, dossier=str(tmp_path / "ailleurs"), conservees=5)
    assert S.dossier(conn) == tmp_path / "ailleurs" and S.conservees(conn) == 5
    with pytest.raises(ValueError):
        S.regler(conn, qui, conservees=0)
    with pytest.raises(ValueError):
        S.regler(conn, qui, dossier="relatif/dossier")
