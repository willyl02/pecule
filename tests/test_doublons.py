"""Contrôle doublon des charges (docs/reference/recurrent.md § 5)."""
import pytest

from pecule import doublons, personnes


def _c(libelle, montant=1000, periodicite="Mensuel", categorie="Logement"):
    return {"libelle": libelle, "montant": montant, "periodicite": periodicite, "categorie": categorie}


def test_normaliser():
    assert doublons.normaliser("Abonnement  télé-vision (n°2)") == "ABONNEMENT TELE VISION N 2"
    assert doublons.normaliser("  Électricité ") == "ELECTRICITE"


@pytest.mark.parametrize("a, b, attendu", [
    (_c("Box internet"), _c("BOX  Internet !", montant=2000), "Doublon"),
    (_c("Assurance auto exemple"), _c("Assurance auto", montant=5000), "Très probable"),
    (_c("Assurance maison exemple"), _c("Contrat maison exemple bis", montant=5000, categorie="Autre"), "À vérifier"),
    (_c("Cantine"), _c("Garderie"), "Même montant et catégorie"),
    (_c("Cantine"), _c("Garderie", periodicite="Annuel"), None),
    (_c("Cantine", montant=0), _c("Garderie", montant=0), None),
    (_c("Eau"), _c("Eau chaude", montant=5000), None),          # « EAU » fait moins de 6 caractères
    (_c("Taxe ordures"), _c("Taxe foncière", montant=5000), None),   # un seul mot de 4 lettres en commun
])
def test_verdicts(a, b, attendu):
    assert doublons.verdict(a, b) == attendu
    assert doublons.verdict(b, a) == attendu


def test_premier_verdict_l_emporte():
    assert doublons.verdict(_c("Box internet"), _c("Box internet")) == "Doublon"   # même montant aussi


@pytest.fixture
def qui(conn):
    return personnes.enregistrer(conn, id=None, nom="Personne A", logins=[], ce_pc=True)


def _inserer(conn, libelle, montant=1000, verifie=0):
    return conn.execute("INSERT INTO charges (libelle, categorie, montant, periodicite, doublon_verifie)"
                        " VALUES (?, 'Logement', ?, 'Mensuel', ?)", (libelle, montant, verifie)).lastrowid


def test_alertes_des_deux_cotes(conn):
    a, b = _inserer(conn, "Assurance auto exemple", 5000), _inserer(conn, "Assurance auto", 6000)
    seule = _inserer(conn, "Jardinier", 7000)
    alertes = doublons.alertes(conn)
    assert alertes[a] == [{"autre_id": b, "autre_libelle": "Assurance auto", "verdict": "Très probable"}]
    assert alertes[b] == [{"autre_id": a, "autre_libelle": "Assurance auto exemple", "verdict": "Très probable"}]
    assert seule not in alertes


def test_charge_verifiee_hors_controle(conn, qui):
    a, b = _inserer(conn, "Box internet"), _inserer(conn, "Box internet")
    doublons.ecarter(conn, qui, a)
    assert doublons.alertes(conn) == {}
    assert conn.execute("SELECT doublon_verifie FROM charges WHERE id = ?", (a,)).fetchone()[0] == 1
    assert b


def test_reafficher_remet_les_alertes(conn, qui):
    a, b = _inserer(conn, "Box internet", verifie=1), _inserer(conn, "Box internet", verifie=1)
    assert doublons.alertes(conn) == {}
    assert doublons.reafficher(conn, qui) == 2
    assert set(doublons.alertes(conn)) == {a, b}


def test_lister_les_charges_avec_leurs_alertes(conn):
    from pecule import recurrent
    a, b = _inserer(conn, "Box internet"), _inserer(conn, "Box internet")
    lignes = {l["id"]: l for l in recurrent.lister(conn, "charges")}
    assert lignes[a]["alertes"] == [{"autre_id": b, "autre_libelle": "Box internet", "verdict": "Doublon"}]
    assert recurrent.lister(conn, "revenus") == []
