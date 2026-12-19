"""Prévision annuelle (docs/reference/prevision.md)."""
from datetime import date

import pytest

from pecule import personnes, prevision as P

COMPTE = "Compte courant"
SEPT = date(2026, 9, 15)


@pytest.fixture
def qui(conn):
    conn.execute("INSERT INTO comptes (nom, nature, decouvert) VALUES ('Compte courant', 'courant', 50000),"
                 " ('Carte 1111', 'carte', 0)")
    conn.execute("INSERT INTO periodicites (nom, occurrences, mois_consecutifs) VALUES ('Mensuel', 12, 1),"
                 " ('Annuel', 1, 0)")
    conn.execute("INSERT INTO categories (nom, type, budget_variable, ordre) VALUES"
                 " ('Salaires', 'Revenu', 1, 1), ('Prestations', 'Revenu', 1, 2), ('Divers revenus', 'Revenu', 0, 3),"
                 " ('Logement', 'Dépense', 0, 4), ('Alimentation', 'Dépense', 1, 5), ('Loisirs', 'Dépense', 1, 6)")
    return personnes.enregistrer(conn, id=None, nom="Personne A", logins=[], ce_pc=True)


def _op(conn, jour, genre, montant, categorie, *, compte=COMPTE, budget=1, reglement=None):
    conn.execute("INSERT INTO operations (date, type, categorie, libelle, montant, compte, budget, date_reglement)"
                 " VALUES (?, ?, ?, 'X', ?, ?, ?, ?)", (jour, genre, categorie, montant, compte, budget, reglement))


def _ligne(r, poste, categorie=""):
    return next(x for x in r["lignes"] if (x["poste"], x["categorie"]) == (poste, categorie))


def test_postes_dans_l_ordre(conn, qui):
    assert [(p.poste, p.categorie, p.libelle) for p in P.postes(conn)] == [
        ("revenu", "Salaires", "Salaires"), ("revenu", "Prestations", "Prestations"),
        ("autres_revenus", "", "Autres revenus"), ("charges", "", "Charges cochées Prévision"),
        ("budget", "Alimentation", "Alimentation"), ("budget", "Loisirs", "Loisirs"),
        ("debits_differes", "", "Débits différés en attente")]


def test_exemple_mois_futur_en_simulation(conn, qui):
    conn.execute(f"INSERT INTO rapprochements (compte, solde_depart) VALUES ('{COMPTE}', 100000)")
    conn.execute("INSERT INTO charges (libelle, montant, periodicite, jour) VALUES ('Loyer Exemple', 130000,"
                 " 'Mensuel', 5)")
    for poste, categorie, valeur in (("revenu", "Salaires", 260000), ("revenu", "Prestations", 10000),
                                     ("autres_revenus", "", 5000), ("budget", "Alimentation", 80000),
                                     ("budget", "Loisirs", 30000), ("debits_differes", "", 40000)):
        P.regler_poste(conn, qui, 2026, poste, categorie, valeur)
    r = P.calculer(conn, 2026, SEPT)
    t, nov = r["totaux"], 10
    assert (t["revenus"][nov], t["budgets"][nov], t["sorties"][nov], t["solde"][nov]) == (275000, 110000, 240000, 35000)
    assert _ligne(r, "charges")["valeurs"][nov] == 130000
    assert (t["solde_cumule"][nov - 1], t["solde_cumule"][nov]) == (170000, 205000)
    assert t["marge"][nov] == 35000 and t["decouvert"] == [-50000] * 12


def test_auto_reel_avant_simulation_ensuite(conn, qui):
    P.regler_mode(conn, qui, 2026, 10, "Réel")
    P.regler_mode(conn, qui, 2026, 3, "Simulation")
    m = P.calculer(conn, 2026, SEPT)["mois"]
    assert [(x["statut"], x["mode"], x["mode_applique"]) for x in (m[1], m[2], m[7], m[8], m[9], m[10])] == [
        ("Réalisé", "Auto", "Réel"), ("Réalisé", "Simulation", "Simulation"), ("Réalisé", "Auto", "Réel"),
        ("En cours", "Auto", "Simulation"), ("À venir", "Réel", "Réel"), ("À venir", "Auto", "Simulation")]


def test_reel_les_restes(conn, qui):
    _op(conn, "2026-03-27", "Revenu", 250000, "Salaires")
    _op(conn, "2026-03-12", "Revenu", 3000, "Divers revenus")
    _op(conn, "2026-03-08", "Dépense", 40000, "Alimentation")
    _op(conn, "2026-03-05", "Dépense", 70000, "Logement")
    _op(conn, "2026-03-03", "Dépense", 99999, "Logement", budget=0)
    r = P.calculer(conn, 2026, SEPT)
    mars = 2
    assert _ligne(r, "revenu", "Salaires")["valeurs"][mars] == 250000
    assert _ligne(r, "autres_revenus")["valeurs"][mars] == 3000
    assert _ligne(r, "charges")["valeurs"][mars] == 70000
    assert _ligne(r, "budget", "Alimentation")["valeurs"][mars] == 40000
    assert r["totaux"]["solde"][mars] == 143000


def test_saisie_par_dessus_puis_effacee_au_changement_de_mode(conn, qui):
    P.regler_poste(conn, qui, 2026, "budget", "Alimentation", 50000)
    P.saisir(conn, qui, 2026, "budget", "Alimentation", 11, 65000, aujourd_hui=SEPT)
    ligne = _ligne(P.calculer(conn, 2026, SEPT), "budget", "Alimentation")
    assert (ligne["valeurs"][10], ligne["saisies"][10], ligne["valeurs"][11], ligne["saisies"][11]) == (
        65000, True, 50000, False)
    assert ligne["reglage"] == 50000
    assert P.regler_mode(conn, qui, 2026, 11, "Réel") == 1
    assert _ligne(P.calculer(conn, 2026, SEPT), "budget", "Alimentation")["valeurs"][10] == 0
    assert P.regler_mode(conn, qui, 2026, 11, "Réel") == 0
    P.regler_mode(conn, qui, 2026, 11, "Simulation")
    assert _ligne(P.calculer(conn, 2026, SEPT), "budget", "Alimentation")["valeurs"][10] == 50000
    P.saisir(conn, qui, 2026, "budget", "Alimentation", 11, 1000, aujourd_hui=SEPT)
    P.saisir(conn, qui, 2026, "budget", "Alimentation", 11, None, aujourd_hui=SEPT)
    assert _ligne(P.calculer(conn, 2026, SEPT), "budget", "Alimentation")["valeurs"][10] == 50000


def test_saisie_refusee_en_reel(conn, qui):
    with pytest.raises(ValueError, match="Ce mois est en réel : passe-le en simulation pour saisir par-dessus."):
        P.saisir(conn, qui, 2026, "budget", "Alimentation", 2, 1000, aujourd_hui=SEPT)
    with pytest.raises(ValueError, match="Poste inconnu"):
        P.saisir(conn, qui, 2026, "budget", "Logement", 11, 1000, aujourd_hui=SEPT)


def test_reglage_refuse_pour_les_charges(conn, qui):
    with pytest.raises(ValueError, match="échéancier"):
        P.regler_poste(conn, qui, 2026, "charges", "", 1000)
    P.regler_poste(conn, qui, 2026, "budget", "Loisirs", 1000)
    P.regler_poste(conn, qui, 2026, "budget", "Loisirs", None)
    assert _ligne(P.calculer(conn, 2026, SEPT), "budget", "Loisirs")["reglage"] is None


def test_marge_de_decembre_lit_janvier(conn, qui):
    conn.execute("INSERT INTO charges (libelle, montant, periodicite, jour, premier_mois) VALUES"
                 " ('Taxe Exemple', 120000, 'Annuel', 15, 1)")
    t = P.calculer(conn, 2026, SEPT)["totaux"]
    assert (t["marge"][10], t["marge"][11]) == (0, -120000)


def test_moyenne_des_mois_reels(conn, qui):
    _op(conn, "2026-01-27", "Revenu", 200000, "Salaires")
    _op(conn, "2026-02-27", "Revenu", 210000, "Salaires")
    r = P.calculer(conn, 2026, date(2026, 4, 10))
    assert _ligne(r, "revenu", "Salaires")["moyenne"] == 136667
    assert _ligne(r, "revenu", "Salaires")["total"] == 410000
    assert _ligne(P.calculer(conn, 2027, date(2026, 4, 10)), "revenu", "Salaires")["moyenne"] is None


def test_synthese(conn, qui):
    conn.execute(f"INSERT INTO rapprochements (compte, solde_depart) VALUES ('{COMPTE}', 100000)")
    P.regler_poste(conn, qui, 2026, "budget", "Alimentation", 200000)
    s = P.calculer(conn, 2026, SEPT)["synthese"]
    assert s == {"depart": 100000, "fin_annee": -700000, "marge_min": -700000, "marge_min_mois": 12,
                 "decouvert": 50000, "reste_avant_decouvert": -650000}


def test_debits_differes_reels(conn, qui):
    _op(conn, "2026-03-28", "Dépense", 12000, "Alimentation", compte="Carte 1111", reglement="2026-04-05")
    _op(conn, "2026-03-29", "Revenu", 2000, "Alimentation", compte="Carte 1111", reglement="2026-04-05")
    _op(conn, "2026-03-10", "Dépense", 5000, "Alimentation", compte="Carte 1111", reglement="2026-03-31")
    _op(conn, "2026-04-02", "Dépense", 7000, "Alimentation", compte="Carte 1111", reglement="2026-05-05")
    d = _ligne(P.calculer(conn, 2026, SEPT), "debits_differes")["valeurs"]
    assert (d[1], d[2], d[3], d[4]) == (0, 10000, 7000, 0)


def test_prevision_annee_passee_tout_realise(conn, qui):
    conn.execute(f"INSERT INTO rapprochements (compte, solde_depart) VALUES ('{COMPTE}', 100000)")
    _op(conn, "2025-06-27", "Revenu", 250000, "Salaires")
    _op(conn, "2026-02-03", "Dépense", 1000, "Alimentation")
    r = P.calculer(conn, 2025, SEPT)
    assert {(m["statut"], m["mode_applique"]) for m in r["mois"]} == {("Réalisé", "Réel")}
    assert r["totaux"]["solde_cumule"][11] == 350000 and r["totaux"]["solde_cumule"][4] == 100000
    assert r["synthese"]["depart"] == 100000 and r["synthese"]["fin_annee"] == 350000


def test_prevision_annee_future(conn, qui):
    conn.execute(f"INSERT INTO rapprochements (compte, solde_depart) VALUES ('{COMPTE}', 100000)")
    _op(conn, "2026-02-27", "Revenu", 250000, "Salaires")
    P.regler_poste(conn, qui, 2027, "revenu", "Salaires", 10000)
    r = P.calculer(conn, 2027, SEPT)
    assert {(m["statut"], m["mode_applique"]) for m in r["mois"]} == {("À venir", "Simulation")}
    assert r["totaux"]["solde_cumule"][0] == 360000 and r["totaux"]["solde_cumule"][11] == 470000
    assert r["synthese"]["depart"] == 350000


def test_controle_ok_en_reel(conn, qui):
    _op(conn, "2026-03-27", "Revenu", 250000, "Salaires")
    _op(conn, "2026-03-05", "Dépense", 70000, "Logement")
    m = P.calculer(conn, 2026, SEPT)["mois"]
    assert all(x["controle_ok"] is True for x in m[:8]) and all(x["controle_ok"] is None for x in m[8:])


def test_mode_inconnu_refuse(conn, qui):
    with pytest.raises(ValueError, match="Mode"):
        P.regler_mode(conn, qui, 2026, 3, "Peut-être")


# --- « Et si… » (lot 10) ---------------------------------------------------------------------------------------------

def test_sans_hypothese_pas_de_prevision_et_si(conn, qui):
    assert P.calculer(conn, 2026, SEPT)["et_si"] == {"hypotheses": [], "prevision": None}


def test_et_si_decale_le_solde_cumule_a_partir_du_mois(conn, qui):
    conn.execute(f"INSERT INTO rapprochements (compte, solde_depart) VALUES ('{COMPTE}', 100000)")
    P.enregistrer_et_si(conn, qui, id=None, annee=2026, libelle="Hausse de salaire", montant=20000, du=10, au=12)
    P.enregistrer_et_si(conn, qui, id=None, annee=2026, libelle="Nouvelle voiture", montant=-150000, du=11)
    r = P.calculer(conn, 2026, SEPT)
    e, t = r["et_si"], r["totaux"]
    assert [h["libelle"] for h in e["hypotheses"]] == ["Hausse de salaire", "Nouvelle voiture"]
    assert [h["effet"] for h in e["hypotheses"]] == [60000, -150000]
    p = e["prevision"]
    assert p["delta"] == [0] * 9 + [20000, -130000, 20000]
    assert [a - b for a, b in zip(p["solde_cumule"], t["solde_cumule"])] == [0] * 9 + [20000, -110000, -90000]
    assert [a - b for a, b in zip(p["marge"], t["marge"])] == [0] * 9 + [20000, -110000, -90000]
    s = p["synthese"]
    assert (s["ecart_fin"], s["fin_annee"]) == (-90000, t["solde_cumule"][11] - 90000)
    assert s["marge_min"] == min(p["marge"]) and s["reste_avant_decouvert"] == s["marge_min"] + 50000
    # la prévision elle-même ne bouge pas
    assert r["synthese"]["fin_annee"] == t["solde_cumule"][11]


def test_et_si_ne_touche_pas_les_mois_termines(conn, qui):
    P.enregistrer_et_si(conn, qui, id=None, annee=2026, libelle="Prime", montant=50000, du=3)
    P.enregistrer_et_si(conn, qui, id=None, annee=2026, libelle="Loyer en moins", montant=10000, du=7, au=10)
    e = P.calculer(conn, 2026, SEPT)["et_si"]
    assert [h["effet"] for h in e["hypotheses"]] == [0, 20000]          # mars est passé ; septembre est en cours
    assert e["prevision"]["delta"] == [0] * 8 + [10000, 10000, 0, 0]


def test_hypothese_decochee_ne_compte_plus(conn, qui):
    h = P.enregistrer_et_si(conn, qui, id=None, annee=2026, libelle="Prime", montant=50000, du=12)
    P.enregistrer_et_si(conn, qui, id=h, annee=2026, libelle="Prime", montant=50000, du=12, actif=False)
    e = P.calculer(conn, 2026, SEPT)["et_si"]
    assert e["prevision"] is None
    assert (e["hypotheses"][0]["actif"], e["hypotheses"][0]["effet"]) == (False, 50000)


def test_et_si_par_annee_et_suppression(conn, qui):
    h = P.enregistrer_et_si(conn, qui, id=None, annee=2027, libelle="Prime", montant=50000, du=1)
    assert P.lister_et_si(conn, 2026) == []
    assert P.lister_et_si(conn, 2027)[0]["libelle"] == "Prime"
    with pytest.raises(ValueError, match="n'existe plus"):
        P.enregistrer_et_si(conn, qui, id=h, annee=2026, libelle="Prime", montant=1, du=1)
    P.supprimer_et_si(conn, qui, h)
    assert P.lister_et_si(conn, 2027) == []


@pytest.mark.parametrize("reglages, message", [
    ({"libelle": " "}, "Décris"),
    ({"libelle": "x" * 81}, "80 caractères"),
    ({"montant": 0}, "pas nul"),
    ({"montant": 1.5}, "pas nul"),
    ({"du": 0}, "de 1 à 12"),
    ({"du": 5, "au": 13}, "de 1 à 12"),
    ({"du": 5, "au": 4}, "après le premier"),
])
def test_hypotheses_refusees(conn, qui, reglages, message):
    with pytest.raises(ValueError, match=message):
        P.enregistrer_et_si(conn, qui, id=None, **{"annee": 2026, "libelle": "Prime", "montant": 100, "du": 1,
                                                    **reglages})


def _revenu(conn, rid, libelle, categorie, montant, *, variable=1):
    conn.execute("INSERT INTO revenus (id, libelle, categorie, montant, periodicite, jour, projection, variable)"
                 " VALUES (?, ?, ?, ?, 'Mensuel', 28, 1, ?)", (rid, libelle, categorie, montant, variable))


def test_revenus_irreguliers_pilotent_leur_poste(conn, qui):
    _revenu(conn, 1, "Salaire A", "Salaires", 200000)
    _revenu(conn, 2, "Salaire B", "Salaires", 150000, variable=0)
    conn.execute("INSERT INTO revenus_mois (revenu_id, annee, mois, montant) VALUES (1, 2026, 12, 410000),"
                 " (1, 2026, 10, 230000)")
    P.regler_poste(conn, qui, 2026, "revenu", "Prestations", 12000)
    P.saisir(conn, qui, 2026, "revenu", "Salaires", 11, 1000, aujourd_hui=SEPT)
    r = P.calculer(conn, 2026, SEPT)
    salaires = _ligne(r, "revenu", "Salaires")
    assert salaires["suit_revenus"] is True and salaires["reglage"] is None
    assert salaires["valeurs"][8:] == [350000, 380000, 1000, 560000]   # septembre…décembre (novembre saisi)
    assert _ligne(r, "revenu", "Prestations")["suit_revenus"] is False
    assert _ligne(r, "revenu", "Prestations")["valeurs"][11] == 12000
    with pytest.raises(ValueError, match="page Revenus"):
        P.regler_poste(conn, qui, 2026, "revenu", "Salaires", 1000)


def test_revenu_irregulier_hors_poste_s_ajoute_aux_autres_revenus(conn, qui):
    _revenu(conn, 1, "Revenu exemple", "Divers revenus", 30000)
    conn.execute("INSERT INTO revenus_mois (revenu_id, annee, mois, montant) VALUES (1, 2026, 12, 90000)")
    P.regler_poste(conn, qui, 2026, "autres_revenus", "", 5000)
    r = P.calculer(conn, 2026, SEPT)
    autres = _ligne(r, "autres_revenus")
    assert autres["valeurs"][10:] == [35000, 95000] and autres["reglage"] == 5000
    assert _ligne(r, "revenu", "Salaires")["valeurs"][11] == 0
