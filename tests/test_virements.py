"""Les virements de compte à compte : notés d'avance, guettés au relevé, reliés à leur ligne."""
from datetime import date

import pytest

from pecule import epargne, referentiels, surveillance, virements

JOUR = date(2026, 3, 10)


@pytest.fixture
def banque_(conn, foyer):
    """Le compte courant de la démo (c), un second compte (d) et un livret (l)."""
    d = referentiels.enregistrer_compte(conn, None, id=None, nom="Compte commun", nature="courant", numero_compte="2",
                                        numero_carte=None, decouvert=0)
    l = epargne.enregistrer_livret(conn, None, id=None, titulaire="Personne A", nom="Livret Vacances",
                                   categorie="Épargne", sous_categorie="Vacances", nouvelle_sous_categorie=True)
    c = conn.execute("SELECT id FROM comptes WHERE nom = 'Compte courant'").fetchone()[0]
    return {"c": f"compte:{c}", "d": f"compte:{d}", "l": f"livret:{l}"}


def _op(conn, jour, montant, libelle="VIR INTERNE EXEMPLE", compte="Compte courant", categorie="À classer", main=0):
    return conn.execute(
        "INSERT INTO operations (date, type, libelle, montant, compte, categorie, sous_categorie, classee_main)"
        " VALUES (?, ?, ?, ?, ?, ?, 'À classer', ?)", (jour, "Dépense" if montant < 0 else "Revenu", libelle,
                                                       abs(montant), compte, categorie, main)).lastrowid


def _classe(conn, op):
    return tuple(conn.execute("SELECT categorie, sous_categorie, budget FROM operations WHERE id = ?", (op,)).fetchone())


def _noter(conn, de, vers, montant=20000, jour=JOUR, note=""):
    return virements.ajouter(conn, None, de=de, vers=vers, montant=montant, date=jour.isoformat(), note=note)


def _un(conn):
    [v] = virements.lister(conn)
    return v


def test_un_retrait_de_livret_attend_puis_se_valide_sur_le_releve(conn, banque_):
    _noter(conn, banque_["l"], banque_["c"])
    assert virements.rapprocher(conn) == [] and _un(conn)["statut"] == "attendu"
    assert conn.execute("SELECT count(*) FROM operations").fetchone()[0] == 0      # rien au journal d'avance
    _op(conn, "2026-03-11", -20000)                     # une sortie : mauvais sens
    _op(conn, "2026-03-11", 20001)                      # mauvais montant
    _op(conn, "2026-04-20", 20000)                      # trop tard
    assert virements.rapprocher(conn) == []
    op = _op(conn, "2026-03-12", 20000)
    [t] = virements.rapprocher(conn)
    assert (t["de"], t["vers"], t["compte"], t["montant"]) == ("Livret Vacances", "Compte courant", "Compte courant", 20000)
    assert _classe(conn, op) == ("Épargne", "Vacances", 1)                         # le livret baisse
    v = _un(conn)
    assert v["statut"] == "retrouvé" and [c["operation"]["id"] for c in v["cotes"]] == [op]
    assert epargne._flux(conn, epargne.lister_livrets(conn)[-1], 2026) == (0, 20000)
    assert virements.rapprocher(conn) == []


def test_de_compte_a_compte_les_deux_releves_et_hors_budget(conn, banque_):
    _noter(conn, banque_["c"], banque_["d"])
    _op(conn, "2026-02-01", 500, compte="Compte commun")
    depart = _op(conn, "2026-03-10", -20000)
    virements.rapprocher(conn)
    assert _un(conn)["statut"] == "à moitié"
    arrivee = _op(conn, "2026-03-11", 20000, compte="Compte commun")
    virements.rapprocher(conn)
    assert _un(conn)["statut"] == "retrouvé"
    assert _classe(conn, depart)[2] == _classe(conn, arrivee)[2] == 0              # ni une dépense ni un revenu


def test_un_compte_sans_releve_n_est_pas_attendu(conn, banque_):
    _noter(conn, banque_["c"], banque_["d"])            # « Compte commun » n'a aucune opération
    _op(conn, "2026-03-10", -20000)
    virements.rapprocher(conn)
    assert _un(conn)["statut"] == "retrouvé"


@pytest.mark.parametrize("libelle, main", [("CB MAGASIN EXEMPLE", 0), ("VIRGINIE EXEMPLE", 0), ("VIR INTERNE", 1)])
def test_un_doute_se_propose_sans_rien_toucher(conn, banque_, libelle, main):
    id = _noter(conn, banque_["c"], banque_["l"])
    op = _op(conn, "2026-03-10", -20000, libelle, categorie="Sorties", main=main)
    assert virements.rapprocher(conn) == [] and _classe(conn, op)[0] == "Sorties"
    v = _un(conn)
    assert v["statut"] == "attendu" and [p["id"] for p in v["cotes"][0]["propositions"]] == [op]
    virements.relier(conn, None, id, "depart", op)
    assert _un(conn)["statut"] == "retrouvé" and _classe(conn, op)[:2] == ("Épargne", "Vacances")


def test_pas_celle_ci_rend_le_classement_et_n_y_revient_plus(conn, banque_):
    id = _noter(conn, banque_["c"], banque_["l"])
    op = _op(conn, "2026-03-10", -20000, categorie="Sorties")
    virements.rapprocher(conn)
    virements.detacher(conn, None, id, "depart")
    assert _classe(conn, op) == ("Sorties", "À classer", 1)
    assert virements.rapprocher(conn) == [] and _un(conn)["cotes"][0]["propositions"] == []
    bonne = _op(conn, "2026-03-13", -20000)
    virements.rapprocher(conn)
    assert _un(conn)["cotes"][0]["operation"]["id"] == bonne


def test_une_proposition_s_ecarte_et_se_reprend(conn, banque_):
    id = _noter(conn, banque_["c"], banque_["l"])
    op = _op(conn, "2026-03-10", -20000, "CB MAGASIN EXEMPLE", categorie="Sorties")
    autre = _op(conn, "2026-03-11", -20000, "CB BOUTIQUE EXEMPLE", categorie="Sorties")
    proposees = lambda: [p["id"] for p in _un(conn)["cotes"][0]["propositions"]]
    virements.ecarter(conn, None, id, op)
    assert proposees() == [autre] and _un(conn)["statut"] == "attendu" and _classe(conn, op)[0] == "Sorties"
    with pytest.raises(ValueError, match="plus proposée"):
        virements.ecarter(conn, None, id, op)
    virements.reproposer(conn, None, id, op)
    assert proposees() == [op, autre]
    with pytest.raises(ValueError, match="plus proposée"):
        virements.ecarter(conn, None, id + 1, op)


def test_un_achat_paypal_n_est_pas_un_virement(conn, banque_):
    _noter(conn, banque_["c"], banque_["l"])
    _op(conn, "2026-03-10", -20000, "PayPal")
    assert virements.rapprocher(conn) == [] and _un(conn)["cotes"][0]["propositions"] == []
    paypal = referentiels.enregistrer_compte(conn, None, id=None, nom="Mon PayPal", nature="courant", numero_compte="3",
                                             numero_carte=None, decouvert=0)
    virements.supprimer(conn, None, _un(conn)["id"])
    _noter(conn, banque_["c"], f"compte:{paypal}")      # là, c'est bien lui
    assert len(virements.rapprocher(conn)) == 1


def test_deux_virements_du_meme_montant_prennent_chacun_le_plus_proche(conn, banque_):
    _noter(conn, banque_["c"], banque_["l"], jour=date(2026, 3, 5))
    _noter(conn, banque_["c"], banque_["l"], jour=date(2026, 4, 2))
    op = _op(conn, "2026-04-03", -20000)
    virements.rapprocher(conn)
    mars, avril = sorted(virements.lister(conn), key=lambda v: v["date"])
    assert mars["statut"] != "retrouvé" and avril["cotes"][0]["operation"]["id"] == op


def test_pas_retrouve_quand_le_releve_est_passe(conn, banque_):
    _noter(conn, banque_["c"], banque_["l"])
    _op(conn, "2026-04-01", -100)
    assert _un(conn)["statut"] == "attendu"
    _op(conn, "2026-04-15", -100)
    assert _un(conn)["statut"] == "pas retrouvé"


def test_l_operation_supprimee_le_virement_attend_de_nouveau(conn, banque_):
    _noter(conn, banque_["c"], banque_["l"])
    op = _op(conn, "2026-03-10", -20000)
    virements.rapprocher(conn)
    conn.execute("DELETE FROM operations WHERE id = ?", (op,))
    assert _un(conn)["statut"] == "attendu"


def test_saisies_refusees(conn, banque_):
    autre = epargne.enregistrer_livret(conn, None, id=None, titulaire="Personne B", categorie="Épargne",
                                       sous_categorie="Autre", nouvelle_sous_categorie=True)
    carte = conn.execute("SELECT id FROM comptes WHERE nature = 'carte'").fetchone()[0]
    for de, vers, montant in ((banque_["c"], banque_["c"], 100), (banque_["c"], banque_["l"], 0),
                              (banque_["l"], f"livret:{autre}", 100), (f"compte:{carte}", banque_["c"], 100),
                              ("compte:999", banque_["c"], 100), ("n'importe", banque_["c"], 100)):
        with pytest.raises(ValueError):
            _noter(conn, de, vers, montant)
    with pytest.raises(ValueError):
        virements.ajouter(conn, None, de=banque_["c"], vers=banque_["l"], montant=100, date="demain")
    id = _noter(conn, banque_["c"], banque_["l"])
    op = _op(conn, "2026-03-10", 20000)                 # une entrée, pour un départ
    with pytest.raises(ValueError):
        virements.relier(conn, None, id, "depart", op)
    virements.supprimer(conn, None, id)
    assert virements.lister(conn) == []


def test_la_surveillance_montre_ceux_qui_manquent(conn, banque_):
    _op(conn, "2026-03-01", -100)
    _noter(conn, banque_["c"], banque_["l"])
    assert [v["statut"] for v in surveillance.calculer(conn)["virements"]] == ["attendu"]
    _op(conn, "2026-03-10", -20000)
    assert surveillance.calculer(conn)["virements"] == []
