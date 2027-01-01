import sqlite3
import sys

import pytest

from pecule import config, db

TABLES = {"personnes", "identites", "preferences", "meta", "comptes", "categories", "sous_categories",
          "periodicites", "hypotheses", "regles", "correspondances", "imports", "operations", "paypal",
          "actions", "charges", "revenus", "echelonnes", "virements", "virements_operations", "virements_ecartes",
          "prevision_modes", "prevision_reglages",
          "prevision_saisies", "rapprochements", "budget_blocs", "livrets", "livrets_soldes",
          "compteurs", "factures", "taxe_fonciere", "dechets", "impot_revenu", "livrets_soldes_dates", "livrets_mouvements", "livrets_releves",
          "patrimoine_elements", "patrimoine_valeurs", "analyses", "assistant_messages",
          "projets", "prevision_et_si", "revenus_mois", "credits", "credits_anticipes", "credits_tirages",
          "cagnotte_depenses", "logos", "charges_echeances", "rappels", "garanties",
          "banque_connexions", "banque_comptes", "banque_operations", "banque_lectures", "banque_libelles",
          "banque_ecartees", "recurrences_ignorees", "fiches_paie", "fiches_paie_lignes"}


def _tables(conn):
    return {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")}


def _operation(conn, montant):
    conn.execute("INSERT INTO operations (date, type, libelle, montant) VALUES ('2026-01-05', 'Dépense', 'X', ?)",
                 (montant,))


def test_migrer_cree_les_tables(conn):
    assert _tables(conn) == TABLES
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 39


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
    assert db.migrer(conn) == 39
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


def _jusqua(conn, version):
    """Une base arrêtée à une migration donnée (pour tester la suivante sur des données existantes)."""
    for numero, fichier in db._migrations():
        if numero > version:
            break
        conn.executescript(f"BEGIN;\n{fichier.read_text(encoding='utf-8')}\n;PRAGMA user_version = {numero};\nCOMMIT;")


def test_migration_0013_met_claude_en_tete_des_vues_enregistrees(tmp_path):
    import json
    conn = db.connecter(tmp_path / "b.db")
    _jusqua(conn, 12)
    for nom in ("A", "B", "C", "D", "E", "F"):
        conn.execute("INSERT INTO personnes (nom) VALUES (?)", (nom,))
    tuile = lambda i, t="indicateurs": {"id": f"{i:08x}", "type": t, "w": 12, "h": 0, "titre": "", "reglages": {}}
    vues = {
        1: json.dumps({"version": 2, "tuiles": [tuile(5), tuile(6, "projection")]}),
        2: json.dumps({"version": 2, "tuiles": [tuile(7), tuile(9, "assistant")]}),   # déjà là : rien ne change
        3: "pas du json",
        4: json.dumps(["rythme", "douze-mois"]),   # ancienne forme : lue plus tard telle quelle
        5: json.dumps({"version": 2, "tuiles": [tuile(i) for i in range(1, 31)]}),   # pleine : rien ne change
        6: json.dumps({"version": 2, "tuiles": []}),
    }
    for qui, valeur in vues.items():
        conn.execute("INSERT INTO preferences (personne_id, cle, valeur) VALUES (?, 'tableau_de_bord', ?)", (qui, valeur))
    conn.execute("INSERT INTO preferences (personne_id, cle, valeur) VALUES (1, 'theme', 'sombre')")
    assert db.migrer(conn) == 39
    lu = {r[0]: r[1] for r in conn.execute("SELECT personne_id, valeur FROM preferences WHERE cle = 'tableau_de_bord'")}
    premiere = json.loads(lu[1])
    assert [t["type"] for t in premiere["tuiles"]] == ["assistant", "indicateurs", "projection"]
    assert premiere["tuiles"][0] == {"id": "00000000", "type": "assistant", "w": 12, "h": 0, "titre": "", "reglages": {}}
    assert premiere["tuiles"][1] == tuile(5)
    for qui in (2, 3, 4, 5):
        assert lu[qui] == vues[qui]
    assert [t["type"] for t in json.loads(lu[6])["tuiles"]] == ["assistant"]
    assert conn.execute("SELECT valeur FROM preferences WHERE cle = 'theme'").fetchone()[0] == "sombre"
    conn.close()


def test_migration_0014_projets_et_hypotheses(conn):
    conn.execute("INSERT INTO projets (nom, cible, echeance) VALUES ('Voiture', 800000, '2028-06')")
    conn.execute("INSERT INTO prevision_et_si (annee, libelle, montant, du, au) VALUES (2026, 'Prime', 50000, 12, 12)")
    for mauvais in ("INSERT INTO projets (nom, cible) VALUES ('', 1)",
                    "INSERT INTO projets (nom, cible) VALUES ('X', 0)",
                    "INSERT INTO projets (nom, cible, echeance) VALUES ('Y', 1, 'juin')",
                    "INSERT INTO projets (nom, cible) VALUES ('Voiture', 1)",
                    "INSERT INTO prevision_et_si (annee, libelle, montant, du, au) VALUES (2026, 'X', 0, 1, 1)",
                    "INSERT INTO prevision_et_si (annee, libelle, montant, du, au) VALUES (2026, 'X', 1, 5, 4)",
                    "INSERT INTO prevision_et_si (annee, libelle, montant, du, au) VALUES (2026, 'X', 1, 1, 13)"):
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(mauvais)


def test_migration_0015_revenus_irreguliers(conn):
    conn.execute("INSERT INTO revenus (id, libelle) VALUES (1, 'Salaire exemple')")
    assert tuple(conn.execute("SELECT variable, libelle_bancaire FROM revenus").fetchone()) == (0, "")
    conn.execute("INSERT INTO revenus_mois (revenu_id, annee, mois, montant) VALUES (1, 2026, 12, 400000)")
    for mauvais in ("INSERT INTO revenus_mois (revenu_id, annee, mois, montant) VALUES (1, 2026, 13, 1)",
                    "INSERT INTO revenus_mois (revenu_id, annee, mois, montant) VALUES (1, 2026, 1, -1)",
                    "INSERT INTO revenus_mois (revenu_id, annee, mois, montant) VALUES (1, 2026, 12, 2)",
                    "INSERT INTO revenus_mois (revenu_id, annee, mois, montant) VALUES (9, 2026, 1, 1)",
                    "UPDATE revenus SET variable = 2"):
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(mauvais)
    conn.execute("DELETE FROM revenus WHERE id = 1")
    assert conn.execute("SELECT count(*) FROM revenus_mois").fetchone()[0] == 0


def test_migration_0017_range_les_credits_par_rubrique(tmp_path):
    """Les crédits existants gardent tout et reçoivent leur rubrique : la banque est le prêteur des crédits
    immobiliers ; une carte et un renouvelable d'un autre prêteur vont aux organismes ; un achat suit son crédit."""
    conn = db.connecter(tmp_path / "b.db")
    _jusqua(conn, 16)
    lignes = [("Maison", "immobilier", None, "Banque Exemple"), ("Prêt perso", "consommation", None, "banque exemple"),
              ("Réserve banque", "renouvelable", None, "Banque Exemple"), ("Réserve A", "renouvelable", None, ""),
              ("Achat A", "renouvelable", 4, ""), ("Carte", "carte", None, "Magasin Exemple"),
              ("Prêt ailleurs", "consommation", None, "")]
    for nom, famille, parent, preteur in lignes:
        conn.execute("INSERT INTO credits (nom, famille, parent_id, preteur, restant_du) VALUES (?, ?, ?, ?, 100)",
                     (nom, famille, parent, preteur))
    conn.commit()
    assert db.migrer(conn) == 39
    assert {r[0]: r[1] for r in conn.execute("SELECT nom, rubrique FROM credits")} == {
        "Maison": "immobilier", "Prêt perso": "banque", "Réserve banque": "banque", "Réserve A": "organisme",
        "Achat A": "organisme", "Carte": "organisme", "Prêt ailleurs": "banque"}
    assert conn.execute("SELECT parent_id, restant_du FROM credits WHERE nom = 'Achat A'").fetchone()[:] == (4, 100)
    conn.execute("DELETE FROM credits WHERE nom = 'Réserve A'")                  # la cascade tient toujours
    assert conn.execute("SELECT count(*) FROM credits WHERE nom = 'Achat A'").fetchone()[0] == 0
    assert "credits_ancien" not in {r[0] for r in conn.execute("SELECT name FROM sqlite_master")}


def test_migration_0018_met_les_charges_en_pause(tmp_path):
    """Les charges existantes restent actives (sans date de pause)."""
    conn = db.connecter(tmp_path / "b.db")
    _jusqua(conn, 17)
    conn.execute("INSERT INTO charges (libelle, montant) VALUES ('Abonnement exemple', 1000)")
    conn.commit()
    assert db.migrer(conn) == 39
    assert conn.execute("SELECT suspendue_le FROM charges").fetchone()[0] is None


def test_migration_0024_met_la_repartition_en_tete_de_sa_zone(tmp_path):
    import json
    conn = db.connecter(tmp_path / "b.db")
    _jusqua(conn, 23)
    for nom in ("A", "B", "C"):
        conn.execute("INSERT INTO personnes (nom) VALUES (?)", (nom,))
    tuile = {"id": "0000000a", "type": "cagnotte", "w": 12, "h": 0, "titre": "Été", "reglages": {}}
    for id, cle, valeur in ((1, "vue_charges-lourdes", json.dumps({"version": 2, "tuiles": [tuile]})),
                            (2, "vue_charges-lourdes", "pas du json"), (3, "vue_charges-haut", json.dumps({"version": 2, "tuiles": [tuile]}))):
        conn.execute("INSERT INTO preferences (personne_id, cle, valeur) VALUES (?, ?, ?)", (id, cle, valeur))
    db.migrer(conn)
    lues = [r[0] for r in conn.execute("SELECT valeur FROM preferences ORDER BY personne_id")]
    v = json.loads(lues[0])
    assert v["version"] == 2 and [t["type"] for t in v["tuiles"]] == ["charges-repartition", "cagnotte"] and v["tuiles"][1] == tuile
    assert lues[1] == "pas du json" and len(json.loads(lues[2])["tuiles"]) == 1
    conn.close()


def test_migration_0025_garde_les_charges_et_les_depenses(tmp_path):
    conn = db.connecter(tmp_path / "b.db")
    _jusqua(conn, 24)
    conn.execute("INSERT INTO charges (libelle, montant, hors_cagnotte) VALUES ('Taxe Exemple', 1000, 1)")
    conn.execute("INSERT INTO cagnotte_depenses (libelle, montant, mois) VALUES ('Cadeaux', 5000, 12)")
    conn.commit()
    assert db.migrer(conn) == 39
    assert conn.execute("SELECT libelle, montant FROM charges").fetchone()[:] == ("Taxe Exemple", 1000)
    assert conn.execute("SELECT libelle, payee FROM cagnotte_depenses").fetchone()[:] == ("Cadeaux", None)
    conn.close()


def test_migration_0034_donne_au_patrimoine_sa_page(tmp_path):
    """Les deux tuiles du patrimoine quittent Épargne : réglées, elles suivent ; retirées ou incomplètes, la nouvelle
    page part de sa vue d'origine (rien d'enregistré)."""
    import json
    conn = db.connecter(tmp_path / "b.db")
    _jusqua(conn, 33)
    tuile = lambda i, type_, w=12: {"id": f"{i:08x}", "type": type_, "w": w, "h": 1.5, "titre": "Été", "reglages": {"a": ["b"]}}
    vue = lambda *tuiles: json.dumps({"version": 2, "tuiles": list(tuiles)})
    avant = {1: vue(tuile(1, "projection-patrimoine", 6), tuile(2, "projets"), tuile(3, "patrimoine", 8), tuile(4, "rythme")),
             2: vue(tuile(1, "patrimoine"), tuile(2, "prime")), 3: vue(tuile(1, "projets")), 4: "pas du json",
             5: vue(tuile(1, "patrimoine"), tuile(2, "projection-patrimoine"))}
    for id, valeur in avant.items():
        conn.execute("INSERT INTO personnes (nom) VALUES (?)", (f"Personne {id}",))
        conn.execute("INSERT INTO preferences (personne_id, cle, valeur) VALUES (?, 'vue_epargne', ?)", (id, valeur))
    conn.execute("INSERT INTO preferences (personne_id, cle, valeur) VALUES (3, 'vue_graphiques', ?)", (vue(tuile(1, "patrimoine")),))
    db.migrer(conn)
    lues = {(r["personne_id"], r["cle"]): r["valeur"] for r in conn.execute("SELECT * FROM preferences")}
    assert {i for i, cle in lues if cle == "vue_patrimoine"} == {1, 5}
    assert json.loads(lues[1, "vue_patrimoine"]) == {"version": 2, "tuiles": [tuile(1, "projection-patrimoine", 6), tuile(3, "patrimoine", 8)]}
    assert json.loads(lues[1, "vue_epargne"]) == {"version": 2, "tuiles": [tuile(2, "projets"), tuile(4, "rythme")]}
    assert json.loads(lues[2, "vue_epargne"]) == {"version": 2, "tuiles": [tuile(2, "prime")]}
    assert json.loads(lues[5, "vue_epargne"]) == {"version": 2, "tuiles": []}
    assert lues[3, "vue_epargne"] == avant[3] and lues[4, "vue_epargne"] == "pas du json"
    assert lues[3, "vue_graphiques"] == vue(tuile(1, "patrimoine"))          # une copie ailleurs reste où elle est
    conn.close()
