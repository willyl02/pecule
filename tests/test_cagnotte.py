"""La cagnotte des charges annuelles : combien garder chaque mois, ou sur chaque prime, pour qu'aucune ne surprenne."""
from datetime import date

import pytest

from pecule import cagnotte, epargne, recurrent
from test_a_venir import _op, _releve, qui  # noqa: F401

LE = date(2026, 12, 22)
SALAIRE = {"libelle": "Salaire Exemple", "montant": 200000, "periodicite": "Mensuel", "jour": 28, "variable": True}


def _charge(conn, libelle, montant, periodicite="Annuel", premier=None, jour=10, categorie="Logement"):
    return conn.execute("INSERT INTO charges (libelle, montant, periodicite, premier_mois, jour, categorie)"
                        " VALUES (?, ?, ?, ?, ?, ?)", (libelle, montant, periodicite, premier, jour, categorie)).lastrowid


@pytest.fixture
def foyer(conn, qui):
    _releve(conn, "2026-12-21")
    _charge(conn, "Assurance Exemple", 60000, premier=1)
    _charge(conn, "Taxe Exemple", 120000, premier=10)
    _charge(conn, "Loyer Exemple", 80000, "Mensuel")                 # tous les mois : pas dans la cagnotte
    _charge(conn, "Livret Exemple", 50000, premier=2, categorie="Livrets")   # de l'épargne, pas une dépense
    return qui


def test_echeances_et_versement_mensuel(conn, foyer):
    d = cagnotte.calculer(conn, LE)
    assert [(e["mois"], e["libelle"], e["montant"]) for e in d["echeances"]] == [
        ("2027-01", "Assurance Exemple", 60000), ("2027-10", "Taxe Exemple", 120000)]
    assert (d["annuel"], d["mensuel"]) == (180000, 15000)
    # deux versements avant janvier (décembre, janvier) : il faut déjà 300 € de côté
    assert (d["a_avoir"], d["pot"], d["manque"]) == (30000, 0, 30000)
    assert [m["pot"] for m in d["par_mois"]][:3] == [15000, -30000, -15000]


def test_ce_qui_est_deja_de_cote(conn, foyer):
    cagnotte.regler(conn, foyer, montant=20000)
    d = cagnotte.calculer(conn, LE)
    assert (d["pot"], d["manque"], d["montant"], d["livret_id"]) == (20000, 10000, 20000, None)
    with pytest.raises(ValueError):
        cagnotte.regler(conn, foyer, montant=-1)


def test_sur_un_livret(conn, foyer):
    conn.execute("INSERT INTO sous_categories (categorie_id, nom) SELECT id, 'Livret Exemple' FROM categories"
                 " WHERE nom = 'Livrets'")
    id = epargne.enregistrer_livret(conn, foyer, id=None, titulaire="Personne A", categorie="Livrets",
                                    sous_categorie="Livret Exemple", nom="Imprévus")
    epargne.regler_soldes(conn, foyer, id, 2026, solde_debut=45000, solde_releve=None)
    cagnotte.regler(conn, foyer, livret_id=id)
    d = cagnotte.calculer(conn, LE)
    assert (d["livret_id"], d["pot"], d["manque"]) == (id, 45000, 0)
    conn.execute("DELETE FROM livrets")
    assert cagnotte.calculer(conn, LE)["livret_id"] is None                       # livret supprimé : plus rien de côté
    with pytest.raises(ValueError):
        cagnotte.regler(conn, foyer, livret_id=999)


def test_sur_les_primes(conn, foyer):
    id = recurrent.enregistrer(conn, foyer, "revenus", id=None, champs=SALAIRE)
    recurrent.enregistrer_mois(conn, foyer, id, 2026, [None] * 4 + [350000] + [None] * 6 + [300000])
    d = cagnotte.calculer(conn, LE)
    assert d["avant_prime"] == {"montant": 0, "manque": 0, "echeances": []}
    decembre, mai = d["primes"]
    assert (decembre["mois"], decembre["surplus"], decembre["besoin"], decembre["a_garder"]) == (
        "2026-12", 100000, 60000, 60000)
    assert [e["libelle"] for e in decembre["echeances"]] == ["Assurance Exemple"]
    assert (mai["mois"], mai["surplus"], mai["a_garder"], mai["libre"], mai["suffit"]) == (
        "2027-05", 150000, 120000, 30000, True)


def test_la_prime_saisie_remplace_l_estimation(conn, foyer):
    id = recurrent.enregistrer(conn, foyer, "revenus", id=None, champs=SALAIRE)
    montants = [None] * 4 + [350000] + [None] * 6 + [300000]
    # mars : 100 € seulement, sous le seuil de l'estimation ; mai : 0, pas une prime ; décembre : estimée
    recurrent.enregistrer_mois(conn, foyer, id, 2026, montants, [None] * 2 + [10000, None, 0] + [None] * 7)
    assert [(p["mois"], p["surplus"], p["saisie"]) for p in cagnotte.calculer(conn, LE)["primes"]] == [
        ("2026-12", 100000, False), ("2027-03", 10000, True)]
    recurrent.enregistrer_mois(conn, foyer, id, 2026, montants, [None] * 11 + [80000])
    assert cagnotte.calculer(conn, LE)["primes"][0]["surplus"] == 80000
    conn.execute("DELETE FROM charges")                              # sans charge annuelle, les primes restent proposées
    assert [(p["mois"], p["a_garder"], p["libre"]) for p in cagnotte.calculer(conn, LE)["primes"]] == [
        ("2026-12", 0, 80000), ("2027-05", 0, 150000)]


def test_le_pot_allege_la_prime_et_une_prime_trop_petite_se_voit(conn, foyer):
    id = recurrent.enregistrer(conn, foyer, "revenus", id=None, champs=SALAIRE)
    recurrent.enregistrer_mois(conn, foyer, id, 2026, [None] * 4 + [300000] + [None] * 7)
    cagnotte.regler(conn, foyer, montant=70000)
    d = cagnotte.calculer(conn, LE)
    assert d["avant_prime"]["montant"] == 60000 and d["avant_prime"]["manque"] == 0
    [mai] = d["primes"]                                              # jusqu'en mai 2028 : taxe et assurance suivante
    assert (mai["besoin"], mai["a_garder"], mai["suffit"], mai["libre"]) == (180000, 170000, False, 0)


def test_deja_payee_ce_mois_ci(conn, foyer):
    _charge(conn, "Impot Exemple", 30000, premier=12, jour=15)
    conn.execute("UPDATE charges SET libelle_bancaire = 'IMPOT EXEMPLE' WHERE libelle = 'Impot Exemple'")
    _op(conn, "2026-12-15", "PRLV IMPOT EXEMPLE", 30000)
    d = cagnotte.calculer(conn, LE)
    assert "2026-12" not in [e["mois"] for e in d["echeances"]] and d["annuel"] == 210000


def test_rien_a_prevoir(conn, qui):
    d = cagnotte.calculer(conn, LE)
    assert (d["echeances"], d["mensuel"], d["a_avoir"], d["primes"]) == ([], 0, 0, [])
