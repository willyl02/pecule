"""Les projets d'épargne (lot 10). Données inventées."""
from datetime import date

import pytest

from pecule import epargne, projets, referentiels

CAT = "Épargne & placements"
AUJOURDHUI = date(2026, 12, 18)


@pytest.fixture
def base(conn):
    cat = referentiels.enregistrer_categorie(conn, None, id=None, nom=CAT, type="Revenu / Dépense", nature="Épargne",
                                             budget_variable=False)
    for nom in ("Livret A", "Livret B"):
        referentiels.enregistrer_sous_categorie(conn, None, id=None, categorie_id=cat, nom=nom)
    return conn


def _livret(conn, sous_categorie="Livret A", debut=0):
    l = epargne.enregistrer_livret(conn, None, id=None, titulaire="Personne A", categorie=CAT,
                                   sous_categorie=sous_categorie, nom=f"{sous_categorie} Exemple", taux=0.0)
    epargne.regler_soldes(conn, None, l, 2026, solde_debut=debut, solde_releve=None)
    return l


def _versements(conn, montant, sous_categorie="Livret A"):
    for m in range(1, 13):
        conn.execute("INSERT INTO operations (date, type, montant, categorie, sous_categorie, libelle)"
                     " VALUES (?, 'Dépense', ?, ?, ?, 'VIR EXEMPLE')", (f"2026-{m:02d}-05", montant, CAT, sous_categorie))


def _projet(conn, nom="Voiture", cible=800000, **reglages):
    return projets.enregistrer(conn, None, id=None, nom=nom, cible=cible, **reglages)


def _un(conn, nom):
    return next(p for p in projets.calculer(conn, AUJOURDHUI)["projets"] if p["nom"] == nom)


def test_projet_sans_livret(base):
    _projet(base, echeance="2028-06", mis_de_cote=200000)
    p = _un(base, "Voiture")
    assert (p["mis_de_cote"], p["reste"], p["progression"]) == (200000, 600000, 0.25)
    assert (p["mois_restants"], p["mensuel"]) == (18, 33334)       # arrondi au-dessus : l'échéance est tenue
    assert (p["livret"], p["rythme"], p["atteint_le"], p["statut"]) == (None, None, None, None)


def test_projets_d_un_livret_se_servent_dans_l_ordre(base):
    l = _livret(base, debut=180000)
    _versements(base, 10000)                                        # solde 300 000, rythme 10 000 par mois
    _projet(base, "Vacances", 200000, livret_id=l, echeance="2027-06")
    _projet(base, "Voiture", 400000, livret_id=l, echeance="2028-12")
    vacances, voiture = projets.calculer(base, AUJOURDHUI)["projets"]
    assert (vacances["mis_de_cote"], vacances["statut"], vacances["mensuel"]) == (200000, "atteint", None)
    assert (voiture["mis_de_cote"], voiture["reste"], voiture["rythme"]) == (100000, 300000, 10000)
    assert voiture["livret"] == "Livret A Exemple"
    # 300 000 à verser à 10 000 par mois : 30 mois après décembre 2026
    assert (voiture["atteint_le"], voiture["statut"]) == ("2029-06", "en retard")
    assert voiture["mensuel"] == 12500                              # 300 000 sur 24 mois


def test_monter_change_qui_se_sert_d_abord(base):
    l = _livret(base, debut=300000)
    _projet(base, "Vacances", 200000, livret_id=l)
    v = _projet(base, "Voiture", 400000, livret_id=l)
    projets.monter(base, None, v)
    voiture, vacances = projets.calculer(base, AUJOURDHUI)["projets"]
    assert (voiture["nom"], voiture["mis_de_cote"], vacances["mis_de_cote"]) == ("Voiture", 300000, 0)
    projets.monter(base, None, v)                                   # déjà premier : rien ne bouge
    assert projets.calculer(base, AUJOURDHUI)["projets"][0]["nom"] == "Voiture"


def test_dans_les_temps_au_rythme_du_livret(base):
    l = _livret(base, debut=0)
    _versements(base, 20000)                                        # solde 240 000, rythme 20 000
    _projet(base, "Travaux", 400000, livret_id=l, echeance="2027-12")
    p = _un(base, "Travaux")
    assert (p["atteint_le"], p["statut"]) == ("2027-08", "dans les temps")


def test_sans_echeance_ni_rythme(base):
    l = _livret(base, debut=50000)
    _projet(base, "Coussin", 100000, livret_id=l)
    p = _un(base, "Coussin")
    assert (p["mis_de_cote"], p["mensuel"], p["mois_restants"], p["rythme"]) == (50000, None, None, 0)
    assert (p["atteint_le"], p["statut"]) == (None, None)


def test_echeance_passee(base):
    _projet(base, "Cadeau", 30000, echeance="2026-11", mis_de_cote=10000)
    p = _un(base, "Cadeau")
    assert (p["statut"], p["mensuel"], p["mois_restants"]) == ("passé", None, -1)


def test_echeance_du_mois_en_cours(base):
    _projet(base, "Cadeau", 30000, echeance="2026-12", mis_de_cote=10000)
    p = _un(base, "Cadeau")
    assert (p["mois_restants"], p["mensuel"]) == (0, 20000)


def test_mis_de_cote_au_dela_de_la_cible(base):
    _projet(base, "Cadeau", 30000, mis_de_cote=50000)
    p = _un(base, "Cadeau")
    assert (p["mis_de_cote"], p["reste"], p["progression"], p["statut"]) == (30000, 0, 1.0, "atteint")


def test_totaux(base):
    _projet(base, "A", 100000, mis_de_cote=40000, echeance="2027-12")
    _projet(base, "B", 50000, mis_de_cote=10000)
    t = projets.calculer(base, AUJOURDHUI)["totaux"]
    assert t == {"cible": 150000, "mis_de_cote": 50000, "reste": 100000, "mensuel": 5000}


@pytest.mark.parametrize("reglages, message", [
    ({"nom": " "}, "Donne un nom"),
    ({"nom": "x" * 61}, "60 caractères"),
    ({"cible": 0}, "montant positif"),
    ({"cible": 12.5}, "montant positif"),
    ({"mis_de_cote": -1}, "positif ou nul"),
    ({"echeance": "2027-13"}, "AAAA-MM"),
    ({"echeance": "juin"}, "AAAA-MM"),
    ({"livret_id": 999}, "n'existe plus"),
])
def test_saisies_refusees(base, reglages, message):
    with pytest.raises(ValueError, match=message):
        _projet(base, **{"nom": "Voiture", "cible": 800000, **reglages})


def test_nom_unique_sans_les_majuscules(base):
    _projet(base, "Voiture")
    with pytest.raises(ValueError, match="existe déjà"):
        _projet(base, "  voiture ")


def test_modifier_et_supprimer(base):
    p = _projet(base, "Voiture", echeance="2028-06")
    projets.enregistrer(base, None, id=p, nom="Voiture électrique", cible=900000, echeance=None, mis_de_cote=100)
    assert _un(base, "Voiture électrique")["cible"] == 900000
    projets.supprimer(base, None, p)
    assert projets.calculer(base, AUJOURDHUI)["projets"] == []
    with pytest.raises(ValueError, match="n'existe plus"):
        projets.enregistrer(base, None, id=p, nom="X", cible=1)


def test_livret_supprime_detache_le_projet(base):
    l = _livret(base, debut=50000)
    _projet(base, livret_id=l, mis_de_cote=20000)
    epargne.supprimer_livret(base, None, l)
    p = _un(base, "Voiture")
    assert (p["livret_id"], p["mis_de_cote"]) == (None, 20000)


def test_liste_des_livrets_proposes(base):
    l = _livret(base)
    assert projets.calculer(base, AUJOURDHUI)["livrets"] == [{"id": l, "nom": "Livret A Exemple"}]
