import sqlite3

import pytest

from pecule import actions, compteurs, journal, personnes, sauvegardes
from pecule.demo.classeur import fabriquer
from pecule.demo.foyer import FoyerFictif
from pecule.demo.maison import MAISON
from pecule.reprise.appliquer import hors_liste, preparer, remplacer_tout, reprise_le
from pecule.reprise.classeur import lire
from pecule.sauvegardes import SauvegardeImpossible


@pytest.fixture
def qui(conn):
    return personnes.enregistrer(conn, id=None, nom="Personne A", logins=["a@exemple.fr"], ce_pc=True)


@pytest.fixture
def classeur(tmp_path):
    chemin = tmp_path / "classeur.xlsx"
    fabriquer(chemin, FoyerFictif())
    return chemin


def compter(conn, table):
    return conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]


def test_apercu_compte_et_n_ecrit_rien(conn, classeur):
    foyer = FoyerFictif()
    apercu = preparer(conn, classeur)
    assert apercu.comptes["operations"] == len(foyer.operations)
    assert apercu.comptes["comptes"] == len(foyer.comptes) and apercu.comptes["paypal"] == len(foyer.paypal)
    assert apercu.anomalies == [] and apercu.modifie_depuis == [] and apercu.id
    assert compter(conn, "operations") == 0 and compter(conn, "categories") == 0


def test_remplacer_tout_est_relancable(conn, classeur, qui):
    foyer = FoyerFictif()
    for _ in range(2):
        r = remplacer_tout(conn, qui, lire(classeur))
    tables = ("operations", "categories", "sous_categories", "comptes", "periodicites", "regles", "correspondances",
              "hypotheses", "imports", "paypal")
    assert {t: compter(conn, t) for t in tables} == {
        "operations": len(foyer.operations), "categories": len(foyer.categories),
        "sous_categories": sum(len(c["sous_categories"]) for c in foyer.categories), "comptes": len(foyer.comptes),
        "periodicites": len(foyer.periodicites), "regles": len(foyer.regles),
        "correspondances": len(foyer.correspondances),
        "hypotheses": len(foyer.hypotheses) + len(foyer.maison["simulation"]),
        "imports": len(foyer.imports), "paypal": len(foyer.paypal)}
    assert r["comptes"]["operations"] == len(foyer.operations)
    assert conn.execute("SELECT valeur FROM meta WHERE cle = 'reprise_le'").fetchone()[0]


def test_classee_main_si_differe_des_regles(conn, classeur, qui):
    remplacer_tout(conn, qui, lire(classeur))
    lignes = {}
    for r in conn.execute("SELECT libelle, categorie, classee_main FROM operations"):
        lignes.setdefault(r["libelle"], set()).add((r["categorie"], r["classee_main"]))
    assert lignes["VIR SALAIRE EXEMPLE SA"] == {("Salaires", 0)}               # ce que donne la règle
    assert lignes["PHARMACIE EXEMPLE"] == {("Santé", 1)}                        # par correspondance : aucune règle
    paypal = lignes["PAYPAL EUROPE EXEMPLE"]                                    # catégorie venue de PayPal
    assert any(c != "Paiements non ventilés" for c, _ in paypal)
    assert all(m == (c != "Paiements non ventilés") for c, m in paypal)
    assert lignes["VIR REMBOURSEMENT SANTE EXEMPLE"] == {("À classer", 0)}     # à classer : rejouer pourra la classer


def test_avertit_si_modifie_depuis_la_derniere_reprise(conn, classeur, qui):
    remplacer_tout(conn, qui, lire(classeur))
    assert preparer(conn, classeur).modifie_depuis == []
    sauvegardes.sauvegarder(conn, "manuelle")
    op = conn.execute("SELECT id FROM operations LIMIT 1").fetchone()[0]
    journal.modifier(conn, qui, op, {"commentaire": "vu"})
    depuis = preparer(conn, classeur).modifie_depuis
    assert [(a["quoi"], a["personne"]) for a in depuis] == [("opération modifiée", "Personne A")]


def test_sauvegarde_avant_reprise(conn, classeur, qui, monkeypatch):
    journal.ajouter(conn, qui, {"date": "2026-01-02", "type": "Dépense", "libelle": "AVANT", "montant": 100})
    r = remplacer_tout(conn, qui, lire(classeur))
    assert "avant-reprise" in r["sauvegarde"]
    assert sqlite3.connect(r["sauvegarde"]).execute("SELECT libelle FROM operations").fetchall() == [("AVANT",)]

    def refus(*a, **k):
        raise SauvegardeImpossible("dossier introuvable")
    monkeypatch.setattr(sauvegardes, "sauvegarder", refus)
    journal.ajouter(conn, qui, {"date": "2026-01-02", "type": "Dépense", "libelle": "GARDEE", "montant": 100})
    with pytest.raises(SauvegardeImpossible):
        remplacer_tout(conn, qui, lire(classeur))
    assert conn.execute("SELECT count(*) FROM operations WHERE libelle = 'GARDEE'").fetchone()[0] == 1


def test_personnes_conservees(conn, classeur, qui):
    conn.execute("INSERT INTO preferences (personne_id, cle, valeur) VALUES (?, 'theme', 'sombre')", (qui,))
    avant = len(actions.lister(conn))
    remplacer_tout(conn, qui, lire(classeur))
    assert [(p["nom"], p["logins"]) for p in personnes.lister(conn)] == [("Personne A", ["a@exemple.fr"])]
    assert conn.execute("SELECT valeur FROM preferences").fetchone()[0] == "sombre"
    faites = actions.lister(conn)
    assert len(faites) == avant + 1 and faites[0]["quoi"] == "reprise du classeur"


def test_garde_une_copie_du_classeur(conn, classeur, qui, tmp_path):
    remplacer_tout(conn, qui, lire(classeur))
    copie = tmp_path / "donnees" / "reprise" / "derniere-copie.xlsm"
    assert copie.read_bytes() == classeur.read_bytes()


def test_reprise_valeurs_en_erreur_et_hors_liste(tmp_path, conn, qui):
    foyer = FoyerFictif()
    chemin = tmp_path / "c.xlsx"
    fabriquer(chemin, foyer, abimer={"montant_ligne_3": "#VALEUR!", "ligne_vide": 5,
                                     "categorie_inconnue": "Ancienne catégorie"})
    apercu = preparer(conn, chemin)
    assert any("#VALEUR!" in a for a in apercu.anomalies)
    remplacer_tout(conn, qui, lire(chemin))
    assert "Ancienne catégorie" in hors_liste(conn)
    assert compter(conn, "operations") == len(foyer.operations) - 1


def test_hors_liste_sous_categorie(conn, classeur, qui):
    remplacer_tout(conn, qui, lire(classeur))
    assert hors_liste(conn) == []
    conn.execute("UPDATE operations SET sous_categorie = 'Inexistante' WHERE id = (SELECT min(id) FROM operations"
                 " WHERE categorie = 'Courses')")
    assert hors_liste(conn) == ["Courses / Inexistante"]


def test_reprise_lot2_relancable(conn, classeur, qui):
    foyer = FoyerFictif()
    for _ in range(2):
        r = remplacer_tout(conn, qui, lire(classeur))
    assert {t: compter(conn, t) for t in ("charges", "revenus", "echelonnes", "prevision_modes", "prevision_reglages",
                                          "prevision_saisies", "rapprochements")} == {
        "charges": len(foyer.charges), "revenus": len(foyer.revenus), "echelonnes": len(foyer.echelonnes),
        "prevision_modes": 12, "prevision_reglages": len(foyer.prevision["reglages"]),
        "prevision_saisies": len(foyer.prevision["saisies"]), "rapprochements": 1}
    assert r["comptes"]["charges"] == len(foyer.charges) and r["comptes"]["saisies_prevision"] == 3
    assert conn.execute("SELECT valeur FROM meta WHERE cle = 'compte_rapproche'").fetchone()[0] == "Compte courant"
    assert [r["libelle"] for r in conn.execute("SELECT libelle FROM charges ORDER BY ordre")] == [
        c["libelle"] for c in foyer.charges]
    assert conn.execute("SELECT mode FROM prevision_modes WHERE annee = 2026 AND mois = 11").fetchone()[0] == "Simulation"


def test_apercu_compte_le_lot2(conn, classeur):
    apercu = preparer(conn, classeur)
    foyer = FoyerFictif()
    assert (apercu.comptes["charges"], apercu.comptes["revenus"], apercu.comptes["echelonnes"],
            apercu.comptes["saisies_prevision"]) == (len(foyer.charges), 2, 2, 3)


def test_reprise_remplace_les_blocs(conn, classeur, qui):
    conn.execute("INSERT INTO budget_blocs (categorie, bloc) VALUES ('Santé', 'incompressible')")
    r = remplacer_tout(conn, qui, lire(classeur))
    assert [tuple(x) for x in conn.execute("SELECT categorie, bloc FROM budget_blocs")] == [("Courses", "pilotable")]
    assert r["comptes"]["blocs_budget"] == 1


def test_reprise_remplace_les_livrets(conn, classeur, qui):
    from pecule import epargne
    conn.execute("INSERT INTO livrets (titulaire, categorie, sous_categorie) VALUES ('Personne B', 'X', 'Y')")
    for _ in range(2):   # relançable
        r = remplacer_tout(conn, qui, lire(classeur))
    assert r["comptes"]["livrets"] == 1
    assert [(l["titulaire"], l["categorie"], l["sous_categorie"]) for l in epargne.lister_livrets(conn)] == [
        ("Personne A", "Épargne", "Livret")]
    assert [tuple(x) for x in conn.execute("SELECT annee, solde_debut, solde_releve FROM livrets_soldes")] == [
        (2026, 250000, None)]


def test_reprise_ecrit_le_lot5(conn, classeur, qui):
    m = MAISON
    apercu = preparer(conn, classeur)
    attendus = {"factures": len(m["factures_eau"]) + len(m["factures_electricite"]),
                "taxe_fonciere": len(m["taxe_fonciere"]), "dechets": len(m["dechets"]),
                "impot_revenu": len(m["impot"])}
    assert {e: apercu.comptes[e] for e in attendus} == attendus
    remplacer_tout(conn, qui, lire(classeur))
    assert {t: compter(conn, t) for t in attendus} == attendus
    for cid, reglages in m["compteurs"].items():
        ligne = dict(conn.execute("SELECT categorie, sous_categorie, derive_prix, derive_volume, mensualite"
                                  " FROM compteurs WHERE id = ?", (cid,)).fetchone())
        assert ligne == reglages
    recues = [f for f in compteurs.factures(conn, "eau") if f["statut"] == "réel"]
    assert [f["volume"] for f in recues] == [44, 47, 42, 47, 43, 46]
    assert conn.execute("SELECT cree_le FROM factures LIMIT 1").fetchone()[0] == reprise_le(conn)
    assert {h["cle"] for h in m["simulation"]} <= {r[0] for r in conn.execute("SELECT cle FROM hypotheses")}


def test_reprise_remplace_les_factures_saisies(conn, classeur, qui):
    remplacer_tout(conn, qui, lire(classeur))
    total = compter(conn, "factures")
    compteurs.enregistrer_facture(conn, qui, "eau", id=None, date_facture="2027-06-05", fin="2027-05-31",
                                  index_fin=1600, montants={"eau": 5000})
    assert compter(conn, "factures") == total + 1
    remplacer_tout(conn, qui, lire(classeur))
    assert compter(conn, "factures") == total


def test_reprise_garde_le_solde_a_garder(conn, classeur, qui):
    remplacer_tout(conn, qui, lire(classeur))
    conn.execute("INSERT INTO hypotheses (cle, libelle, valeur, commentaire) VALUES ('solde_plancher',"
                 " 'Solde à garder en fin de mois (€)', 200, 'note')")
    remplacer_tout(conn, qui, lire(classeur))
    ligne = conn.execute("SELECT libelle, valeur, commentaire FROM hypotheses WHERE cle = 'solde_plancher'").fetchone()
    assert tuple(ligne) == ("Solde à garder en fin de mois (€)", 200, "note")
