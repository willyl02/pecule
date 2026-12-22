"""Paiements en plusieurs fois (docs/reference/recurrent.md § 3)."""
from datetime import date

import pytest

from pecule import echelonnes, personnes


def _plan(total=24000, n=4, premiere="2026-02-10"):
    return {"marchand": "Magasin Exemple", "montant_total": total, "echeances": n, "premiere_echeance": premiere}


def test_exemple_240_en_4_fois():
    e = echelonnes.etat(_plan(), date(2026, 3, 15))
    assert (e["montant_echeance"], e["derniere"], e["payees"], e["reste"], e["statut"], e["prochaine"]) == (
        6000, "2026-05-10", 2, 12000, "En cours", "2026-04-10")
    assert e["avancement"] == 0.5


def test_a_venir_puis_solde():
    avant = echelonnes.etat(_plan(), date(2026, 2, 5))
    assert (avant["payees"], avant["statut"], avant["reste"], avant["prochaine"]) == (0, "À venir", 24000, "2026-02-10")
    assert echelonnes.etat(_plan(), date(2026, 2, 10))["payees"] == 1
    apres = echelonnes.etat(_plan(), date(2026, 5, 10))
    assert (apres["payees"], apres["statut"], apres["reste"], apres["prochaine"]) == (4, "Soldé", 0, None)
    assert echelonnes.etat(_plan(), date(2030, 1, 1))["payees"] == 4


def test_reste_a_payer_garde_les_centimes():
    plan = _plan(total=10000, n=3, premiere="2026-01-10")
    assert echelonnes.etat(plan, date(2026, 1, 1))["montant_echeance"] == 3333
    assert echelonnes.etat(plan, date(2026, 2, 10))["reste"] == 3333      # 33,34 puis deux fois 33,33
    assert echelonnes.etat(plan, date(2026, 3, 10))["reste"] == 0


def test_echeance_du_31_en_fevrier():
    plan = _plan(total=30000, n=3, premiere="2026-01-31")
    e = echelonnes.etat(plan, date(2026, 2, 15))
    assert (e["prochaine"], e["derniere"]) == ("2026-02-28", "2026-03-31")


def test_apercu():
    assert echelonnes.apercu(10000, 3, date(2026, 11, 20)) == {"montant_echeance": 3333, "premiere": 3334, "derniere": "2027-01-20"}


@pytest.fixture
def qui(conn):
    return personnes.enregistrer(conn, id=None, nom="Personne A", logins=[], ce_pc=True)


@pytest.mark.parametrize("champs, message", [
    ({"marchand": " "}, "Indique le marchand."),
    ({"marchand": "", "montant_total": 0}, "Indique le marchand."),
    ({"montant_total": 0}, "Le montant total doit être positif."),
    ({"montant_total": 0, "echeances": 1}, "Le montant total doit être positif."),
    ({"echeances": 1}, "Le nombre d'échéances va de 2 à 24."),
    ({"echeances": 25}, "Le nombre d'échéances va de 2 à 24."),
    ({"premiere_echeance": "31/01/2026"}, "Indique la date de la 1re échéance."),
    ({"premiere_echeance": None}, "Indique la date de la 1re échéance."),
    ({"categorie": ""}, "Choisis une catégorie."),
])
def test_controles_dans_l_ordre(conn, qui, champs, message):
    base = {**_plan(), "categorie": "Équipement", "sous_categorie": "", "paye_via": "Compte courant"}
    with pytest.raises(ValueError) as e:
        echelonnes.ajouter(conn, qui, {**base, **champs})
    assert str(e.value) == message


def test_totaux(conn, qui):
    commun = {"categorie": "Équipement", "sous_categorie": "", "paye_via": "Carte 1111"}
    echelonnes.ajouter(conn, qui, {**_plan(), **commun})                                   # en cours le 15/03
    echelonnes.ajouter(conn, qui, {**_plan(total=9000, n=3, premiere="2025-06-01"), **commun})   # soldé
    echelonnes.ajouter(conn, qui, {**_plan(total=12000, n=2, premiere="2026-03-20"), **commun})  # à venir
    r = echelonnes.lister(conn, date(2026, 3, 15))
    assert [p["statut"] for p in r["plans"]] == ["En cours", "À venir", "Soldé"]
    assert r["totaux"] == {"total": 45000, "reste": 24000, "mensualites_en_cours": 6000,
                           "avancement": pytest.approx(1 - 24000 / 45000), "en_cours": 1, "prochaine": "2026-03-20"}
    assert r["plans"][0]["cree_par_nom"] == "Personne A"


def test_modifier_et_supprimer(conn, qui):
    i = echelonnes.ajouter(conn, qui, {**_plan(), "categorie": "Équipement"})
    echelonnes.modifier(conn, qui, i, {"echeances": 6})
    assert echelonnes.lister(conn, date(2026, 3, 15))["plans"][0]["montant_echeance"] == 4000
    with pytest.raises(ValueError, match="2 à 24"):
        echelonnes.modifier(conn, qui, i, {"echeances": 30})
    echelonnes.supprimer(conn, qui, i)
    assert echelonnes.lister(conn, date(2026, 3, 15))["plans"] == []
