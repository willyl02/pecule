import sqlite3
import sys

import pytest

from pecule import config, db

TABLES = {"personnes", "identites", "preferences", "meta", "comptes", "categories", "sous_categories",
          "periodicites", "hypotheses", "regles", "correspondances", "imports", "operations", "paypal",
          "actions", "charges", "revenus", "echelonnes", "prevision_modes", "prevision_reglages",
          "prevision_saisies", "rapprochements", "budget_blocs", "livrets", "livrets_soldes",
          "compteurs", "factures", "taxe_fonciere", "dechets", "impot_revenu", "livrets_soldes_dates",
          "patrimoine_elements", "patrimoine_valeurs", "analyses"}


def _tables(conn):
    return {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")}


def _operation(conn, montant):
    conn.execute("INSERT INTO operations (date, type, libelle, montant) VALUES ('2026-01-05', 'Dépense', 'X', ?)",
                 (montant,))


def test_migrer_cree_les_tables(conn):
    assert _tables(conn) == TABLES
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 12


def test_migration_0003_cree_les_blocs_du_budget(conn):
    conn.execute("INSERT INTO budget_blocs (categorie, bloc) VALUES ('Courses', 'pilotable')")
    for mauvais in ("INSERT INTO budget_blocs (categorie, bloc) VALUES ('Logement', 'variable')",
                    "INSERT INTO budget_blocs (categorie, bloc) VALUES ('Courses', 'mixte')"):
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(mauvais)


def test_migration_0002_cree_les_tables(conn):
    conn.execute("INSERT INTO charges (libelle, montant, periodicite, jour) VALUES ('Loyer', 70000, 'Mensuel', 15)")
    ligne = conn.execute("SELECT projection, prevision, doublon_verifie, cree_le FROM charges").fetchone()
    assert (ligne["projection"], ligne["prevision"], ligne["doublon_verifie"]) == (1, 1, 0) and ligne["cree_le"]
    for mauvais in ("INSERT INTO charges (libelle, jour) VALUES ('X', 32)",
                    "INSERT INTO charges (libelle) VALUES ('')",
                    "INSERT INTO echelonnes (marchand, montant_total, echeances, premiere_echeance) VALUES ('M', 100, 25, '2026-01-01')",
                    "INSERT INTO prevision_modes (annee, mois, mode) VALUES (2026, 1, 'Peut-être')"):
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(mauvais)
    conn.execute("INSERT INTO rapprochements (compte, solde_depart) VALUES ('Compte courant', -1500)")


def test_migrer_est_idempotent(conn):
    _operation(conn, 100)
    assert db.migrer(conn) == 12
    assert _tables(conn) == TABLES
    assert conn.execute("SELECT count(*) FROM operations").fetchone()[0] == 1


def test_montant_negatif_refuse(conn):
    with pytest.raises(sqlite3.IntegrityError):
        _operation(conn, -1)


def test_operation_par_defaut_a_classer_et_dans_le_budget(conn):
    _operation(conn, 250)
    op = conn.execute("SELECT * FROM operations").fetchone()
    assert (op["categorie"], op["sous_categorie"], op["budget"], op["pointee"], op["classee_main"]) == \
        ("À classer", "À classer", 1, 0, 0)


def test_transaction_annule_en_cas_d_erreur(conn):
    with pytest.raises(RuntimeError):
        with db.transaction(conn):
            conn.execute("INSERT INTO personnes (nom) VALUES ('Personne A')")
            raise RuntimeError("panne")
    assert conn.execute("SELECT count(*) FROM personnes").fetchone()[0] == 0
    assert not conn.in_transaction


def test_transaction_valide(conn):
    with db.transaction(conn):
        conn.execute("INSERT INTO personnes (nom) VALUES ('Personne A')")
    assert not conn.in_transaction
    assert conn.execute("SELECT count(*) FROM personnes").fetchone()[0] == 1


def test_transaction_imbriquee_n_annule_que_l_interieur(conn):
    with db.transaction(conn):
        conn.execute("INSERT INTO personnes (nom) VALUES ('Personne A')")
        with pytest.raises(RuntimeError):
            with db.transaction(conn):
                conn.execute("INSERT INTO personnes (nom) VALUES ('Personne B')")
                raise RuntimeError("panne")
    assert [r[0] for r in conn.execute("SELECT nom FROM personnes")] == ["Personne A"]


def test_connexion_wal_cles_etrangeres_et_lignes_nommees(conn):
    assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    assert conn.execute("SELECT 1 AS un").fetchone()["un"] == 1
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO identites (login, personne_id) VALUES ('a@exemple.fr', 999)")


def test_identifiant_tailscale_en_minuscules(conn):
    conn.execute("INSERT INTO personnes (nom) VALUES ('Personne A')")
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO identites (login, personne_id) VALUES ('A@Exemple.fr', 1)")


def test_dossier_donnees_respecte_pecule_data(tmp_path, monkeypatch):
    cible = tmp_path / "a" / "b"
    monkeypatch.setenv("PECULE_DATA", str(cible))
    assert config.dossier_donnees() == cible and cible.is_dir()
    assert config.chemin_base() == cible / "pecule.db"
    assert config.PORT == 8771


def test_dossier_donnees_par_defaut(tmp_path, monkeypatch):
    monkeypatch.delenv("PECULE_DATA", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setenv("HOME", str(tmp_path / "maison"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "maison"))
    attendu = (tmp_path / "local" / "Pecule" if sys.platform == "win32"
               else tmp_path / "maison" / ".local" / "share" / "pecule")
    assert config.dossier_donnees() == attendu and attendu.is_dir()


# ------------------------------------------------------------------ connexion de lecture (serveur MCP)
def _base_essai(chemin):
    conn = db.connecter(chemin)
    db.migrer(conn)
    _operation(conn, 1234)
    conn.close()


def test_base_absente_jamais_creee(tmp_path):
    chemin = tmp_path / "absente" / "pecule.db"
    with pytest.raises(FileNotFoundError):
        db.connecter_lecture(chemin)
    assert not chemin.exists() and not chemin.parent.exists()


def test_connexion_lecture_refuse_l_ecriture(tmp_path):
    chemin = tmp_path / "pecule.db"
    _base_essai(chemin)
    lecture = db.connecter_lecture(chemin)
    assert lecture.execute("SELECT montant FROM operations").fetchone()["montant"] == 1234
    assert lecture.execute("SELECT sans_accents('Été')").fetchone()[0] == "ete"
    with pytest.raises(sqlite3.OperationalError):
        _operation(lecture, 1)
    lecture.close()


def test_lecture_pendant_une_ecriture(tmp_path):
    chemin = tmp_path / "pecule.db"
    _base_essai(chemin)
    appli = db.connecter(chemin)
    appli.execute("BEGIN IMMEDIATE")
    _operation(appli, 99)
    lecture = db.connecter_lecture(chemin)   # l'écriture en cours ne bloque pas la lecture
    assert lecture.execute("SELECT count(*) FROM operations").fetchone()[0] == 1
    appli.execute("COMMIT")
    assert lecture.execute("SELECT count(*) FROM operations").fetchone()[0] == 2
    lecture.close()
    appli.close()


def test_chemin_avec_espace_et_accent(tmp_path):
    chemin = tmp_path / "Mes données" / "Pécule à jour" / "pecule.db"
    chemin.parent.mkdir(parents=True)
    _base_essai(chemin)
    lecture = db.connecter_lecture(chemin)
    assert lecture.execute("SELECT count(*) FROM operations").fetchone()[0] == 1
    lecture.close()
