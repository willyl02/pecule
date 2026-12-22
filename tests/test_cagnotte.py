"""La cagnotte des dépenses prévues : combien garder chaque mois, ou sur chaque prime, pour que l'argent soit là."""
from datetime import date

import pytest

from pecule import cagnotte, epargne, recurrent
from test_a_venir import _releve, qui  # noqa: F401

LE = date(2026, 12, 22)
SALAIRE = {"libelle": "Salaire Exemple", "montant": 200000, "periodicite": "Mensuel", "jour": 28, "variable": True}


def _prevoir(conn, libelle, montant, mois, annee=None):
    return cagnotte.ajouter_depense(conn, None, libelle=libelle, montant=montant, mois=mois, annee=annee)


@pytest.fixture
def foyer(conn, qui):
    """Une révision chaque janvier, des vacances chaque octobre, et une charge annuelle qui ne compte pas."""
    _releve(conn, "2026-12-21")
    _prevoir(conn, "Révision Exemple", 60000, 1)
    _prevoir(conn, "Vacances Exemple", 120000, 10)
    conn.execute("INSERT INTO periodicites (nom, occurrences, mois_consecutifs) VALUES ('Annuel', 1, 0)"
                 " ON CONFLICT DO NOTHING")
    conn.execute("INSERT INTO charges (libelle, montant, periodicite, premier_mois) VALUES ('Taxe Exemple', 90000, 'Annuel', 3)")
    return qui


def test_echeances_et_plan(conn, foyer):
    d = cagnotte.calculer(conn, LE)
    assert [(e["mois"], e["libelle"], e["montant"]) for e in d["echeances"]] == [
        ("2027-01", "Révision Exemple", 60000), ("2027-10", "Vacances Exemple", 120000)]      # pas la taxe
    assert (d["total"], d["pot"], d["manque"]) == (180000, 0, 180000)
    assert d["plan"] == [{"montant": 30000, "du": "2026-12", "jusqu_a": "2027-01"},
                         {"montant": 15000, "du": "2027-02", "jusqu_a": None}]
    assert [m["pot"] for m in d["par_mois"]][:3] == [30000, 0, 15000] and len(d["par_mois"]) == 12
    assert min(m["pot"] for m in d["par_mois"]) == 0 and d["trou"] is None


def test_ce_qui_est_deja_de_cote(conn, foyer):
    cagnotte.regler(conn, foyer, montant=20000)
    d = cagnotte.calculer(conn, LE)
    assert (d["pot"], d["manque"], d["montant"], d["livret_id"]) == (20000, 160000, 20000, None)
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
    assert (d["livret_id"], d["pot"], d["manque"]) == (id, 45000, 135000)
    cagnotte.regler(conn, foyer, livret_id=id, montant=20000)                     # une part du livret seulement
    assert cagnotte.calculer(conn, LE)["pot"] == 20000
    cagnotte.regler(conn, foyer, livret_id=id, montant=99000)                     # jamais plus que son solde
    assert cagnotte.calculer(conn, LE)["pot"] == 45000
    cagnotte.regler(conn, foyer, livret_id=id)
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
    assert [e["libelle"] for e in decembre["echeances"]] == ["Révision Exemple"]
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
    conn.execute("DELETE FROM cagnotte_depenses")                    # sans dépense prévue, les primes restent proposées
    assert [(p["mois"], p["a_garder"], p["libre"]) for p in cagnotte.calculer(conn, LE)["primes"]] == [
        ("2026-12", 0, 80000), ("2027-05", 0, 150000)]


def test_le_pot_allege_la_prime_et_une_prime_trop_petite_se_voit(conn, foyer):
    id = recurrent.enregistrer(conn, foyer, "revenus", id=None, champs=SALAIRE)
    recurrent.enregistrer_mois(conn, foyer, id, 2026, [None] * 4 + [300000] + [None] * 7)
    cagnotte.regler(conn, foyer, montant=70000)
    d = cagnotte.calculer(conn, LE)
    assert d["avant_prime"]["montant"] == 60000 and d["avant_prime"]["manque"] == 0
    [mai] = d["primes"]                                              # jusqu'en mai 2028 : vacances et révision suivante
    assert (mai["besoin"], mai["a_garder"], mai["suffit"], mai["libre"]) == (180000, 170000, False, 0)


def test_c_est_paye(conn, foyer):
    voyage = _prevoir(conn, "Voyage Exemple", 30000, 12, 2026)
    revision = conn.execute("SELECT id FROM cagnotte_depenses WHERE mois = 1").fetchone()[0]
    cagnotte.regler(conn, foyer, montant=70000)
    d = {x["libelle"]: x["couvert"] for x in cagnotte.calculer(conn, LE)["depenses"]}
    assert d == {"Voyage Exemple": 30000, "Révision Exemple": 40000, "Vacances Exemple": 0}   # dans l'ordre des dates
    cagnotte.payer_depense(conn, foyer, voyage, LE)                  # une seule fois : elle sort, le pot baisse
    cagnotte.payer_depense(conn, foyer, revision, LE)                # chaque année : la suivante, en 2028
    d = cagnotte.calculer(conn, LE)
    assert d["pot"] == 0 and [(x["libelle"], x["prochaine"]) for x in d["depenses"]] == [
        ("Vacances Exemple", "2027-10"), ("Révision Exemple", "2028-01")]
    with pytest.raises(ValueError):
        cagnotte.payer_depense(conn, foyer, voyage, LE)


def test_une_depense_lointaine_et_une_passee(conn, qui):
    _prevoir(conn, "Travaux Exemple", 200000, 7, 2028)
    _prevoir(conn, "Oubli Exemple", 50000, 11, 2026)
    d = cagnotte.calculer(conn, LE)
    assert len(d["par_mois"]) == 20 and d["par_mois"][-1] == {"mois": "2028-07", "verse": 10000, "sorties": 200000, "pot": 0}
    assert d["plan"] == [{"montant": 10000, "du": "2026-12", "jusqu_a": "2028-07"},
                         {"montant": 0, "du": "2028-08", "jusqu_a": None}]
    assert [(x["libelle"], x["en_retard"]) for x in d["depenses"]] == [("Oubli Exemple", True), ("Travaux Exemple", False)]
    assert d["total"] == 200000 and d["manque"] == 0                 # rien d'ici un an
    cagnotte.regler(conn, qui, montant=200000)
    assert cagnotte.calculer(conn, LE)["plan"] == [{"montant": 0, "du": "2026-12", "jusqu_a": None}]


def test_modifier_et_retirer(conn, foyer):
    id = _prevoir(conn, " Cadeaux  Exemple ", 24000, 12)
    cagnotte.payer_depense(conn, foyer, id, LE)
    cagnotte.modifier_depense(conn, foyer, id, libelle="Cadeaux", montant=30000, mois=12)
    lue = lambda: next(x for x in cagnotte.calculer(conn, LE)["depenses"] if x["id"] == id)
    assert (lue()["libelle"], lue()["montant"], lue()["prochaine"]) == ("Cadeaux", 30000, "2027-12")
    cagnotte.modifier_depense(conn, foyer, id, libelle="Cadeaux", montant=30000, mois=12, annee=2026)
    assert lue()["prochaine"] == "2026-12"                           # une nouvelle date : de nouveau à payer
    cagnotte.supprimer_depense(conn, foyer, id)
    assert len(cagnotte.calculer(conn, LE)["depenses"]) == 2
    with pytest.raises(ValueError):
        cagnotte.modifier_depense(conn, foyer, id, libelle="X", montant=1, mois=1)
    for mauvais in ({"libelle": " "}, {"montant": 0}, {"mois": 13}):
        with pytest.raises(ValueError):
            cagnotte.ajouter_depense(conn, foyer, **{"libelle": "X", "montant": 1, "mois": 1, **mauvais})


def test_rien_a_prevoir(conn, qui):
    d = cagnotte.calculer(conn, LE)
    assert (d["echeances"], d["depenses"], d["manque"], d["primes"]) == ([], [], 0, [])


def test_mon_versement_et_ce_qui_manquera(conn, foyer):
    cagnotte.regler(conn, foyer, montant=10000, versement=20000)
    d = cagnotte.calculer(conn, LE)                                  # 100 + 200 + 200 - 600 en janvier
    assert (d["versement"], d["trou"]) == (20000, {"mois": "2027-01", "montant": 10000})
    cagnotte.regler(conn, foyer, montant=30000)                      # le versement reste
    assert cagnotte.calculer(conn, LE)["versement"] == 20000 and cagnotte.calculer(conn, LE)["trou"] is None
    cagnotte.regler(conn, foyer, montant=30000, versement=0)
    assert cagnotte.calculer(conn, LE)["plan"][0] == {"montant": 15000, "du": "2026-12", "jusqu_a": None}
    with pytest.raises(ValueError):
        cagnotte.regler(conn, foyer, versement=-1)


def test_le_mode_choisi(conn, foyer):
    assert cagnotte.calculer(conn, LE)["mode"] == "mois"
    cagnotte.choisir_mode(conn, "primes")
    assert cagnotte.calculer(conn, LE)["mode"] == "primes"
    with pytest.raises(ValueError):
        cagnotte.choisir_mode(conn, "jamais")


def test_le_plan_descend_et_ne_laisse_jamais_de_trou():
    assert cagnotte._plan([12000, 10500, 0, 0, 10500, 0], 0) == [(12000, 1), (10500, 1), (3500, 3), (0, 1)]
    assert cagnotte._plan([0, 0], 0) == [(0, 2)]
    annuel = [29000 if k % 12 == 3 else 0 for k in range(60)]
    assert cagnotte._plan(annuel, 0)[:2] == [(7300, 4), (2500, 48)]  # l'arrondi ne fait pas varier le rythme
    for depart in range(0, 90000, 700):
        reste, plan = depart, cagnotte._plan(annuel, depart)
        assert [m for m, _ in plan] == sorted((m for m, _ in plan), reverse=True)
        for v, x in zip([m for m, n in plan for _ in range(n)], annuel, strict=True):
            reste += v - x
            assert reste >= 0
